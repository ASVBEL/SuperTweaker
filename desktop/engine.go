package main

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"os/exec"
	"runtime"
	"strings"
	"time"
)

type ExecResult struct {
	Command  string `json:"command"`
	Shell    string `json:"shell"`
	Stdout   string `json:"stdout"`
	Stderr   string `json:"stderr"`
	ExitCode int    `json:"exit_code"`
	DryRun   bool   `json:"dry_run"`
	Skipped  bool   `json:"skipped"`
	Error    string `json:"error,omitempty"`
}

type Engine struct {
	Mock    bool
	Timeout time.Duration
	Store   *Store
	Catalog *Catalogs
	HostOS  string
}

func NewEngine(catalog *Catalogs, store *Store) *Engine {
	return &Engine{
		Mock:    os.Getenv("SUPERTWEAKER_MOCK") == "1",
		Timeout: 90 * time.Second,
		Store:   store,
		Catalog: catalog,
		HostOS:  detectOS(),
	}
}

func detectOS() string {
	switch runtime.GOOS {
	case "windows":
		return "windows"
	case "darwin":
		return "macos"
	default:
		return "linux"
	}
}

func (e *Engine) Run(cmd Command, dryRun bool) ExecResult {
	res := ExecResult{Command: cmd.Command, Shell: cmd.Shell, DryRun: dryRun}
	if dryRun {
		res.ExitCode = 0
		res.Stdout = "dry-run: command not executed"
		return res
	}
	if e.Mock {
		res.ExitCode = 0
		res.Stdout = "mock: " + cmd.Command
		return res
	}
	ctx, cancel := context.WithTimeout(context.Background(), e.Timeout)
	defer cancel()
	var c *exec.Cmd
	switch cmd.Shell {
	case "powershell":
		bin := "powershell"
		if runtime.GOOS != "windows" {
			if _, err := exec.LookPath("pwsh"); err == nil {
				bin = "pwsh"
			} else {
				res.Skipped = true
				res.ExitCode = 1
				res.Error = "PowerShell is not available on this host"
				return res
			}
		}
		c = exec.CommandContext(ctx, bin, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd.Command)
	case "cmd":
		if runtime.GOOS != "windows" {
			res.Skipped = true
			res.ExitCode = 1
			res.Error = "Windows commands can only run on a Windows host"
			return res
		}
		c = exec.CommandContext(ctx, "cmd", "/C", cmd.Command)
	default:
		c = exec.CommandContext(ctx, "bash", "-c", cmd.Command)
	}
	var stdout, stderr bytes.Buffer
	c.Stdout = &stdout
	c.Stderr = &stderr
	err := c.Run()
	res.Stdout = stdout.String()
	res.Stderr = stderr.String()
	if err != nil {
		if ee, ok := err.(*exec.ExitError); ok {
			res.ExitCode = ee.ExitCode()
		} else {
			res.ExitCode = 1
			res.Error = err.Error()
		}
	}
	return res
}

func (e *Engine) Check(tw Tweak) bool {
	if !tw.Reversible || tw.OneShot || tw.Check.Command == "" {
		return false
	}
	if e.Mock {
		ids, err := e.Store.AppliedIDs()
		if err != nil {
			return false
		}
		return ids[tw.ID]
	}
	res := e.Run(tw.Check, false)
	if res.Skipped {
		return false
	}
	if tw.StatusExpected != "" {
		blob := strings.ToLower(res.Stdout + "\n" + res.Stderr)
		return strings.Contains(blob, strings.ToLower(strings.TrimSpace(tw.StatusExpected)))
	}
	return res.ExitCode == 0
}

type ApplyReport struct {
	ID      string     `json:"id"`
	OK      bool       `json:"ok"`
	DryRun  bool       `json:"dry_run"`
	Apply   ExecResult `json:"apply"`
	Message string     `json:"message"`
}

func (e *Engine) ApplyIDs(ids []string, dryRun bool, targetOS string) []ApplyReport {
	reports := make([]ApplyReport, 0, len(ids))
	var userTweaks, adminTweaks []Tweak
	for _, id := range ids {
		tw, ok := e.Catalog.ByID[id]
		if !ok {
			reports = append(reports, ApplyReport{ID: id, Message: "unknown tweak id"})
			continue
		}
		if targetOS != "" && !strings.HasPrefix(tw.ID, osPrefix(targetOS)) {
			reports = append(reports, ApplyReport{ID: id, Message: "tweak does not belong to selected OS"})
			continue
		}
		if !dryRun && !e.Mock && osFromID(tw.ID) != e.HostOS {
			reports = append(reports, ApplyReport{ID: id, Message: "refusing to apply a tweak for a different operating system"})
			continue
		}
		if tw.RequiresAdmin {
			adminTweaks = append(adminTweaks, tw)
		} else {
			userTweaks = append(userTweaks, tw)
		}
	}
	for _, tw := range userTweaks {
		was := e.Check(tw)
		rep := e.applyOne(tw, dryRun, was, e.Run(tw.Apply, dryRun))
		reports = append(reports, rep)
	}
	if len(adminTweaks) > 0 {
		cmds := make([]Command, len(adminTweaks))
		was := make([]bool, len(adminTweaks))
		for i, tw := range adminTweaks {
			cmds[i] = tw.Apply
			was[i] = e.Check(tw)
		}
		results := e.RunElevated(cmds, dryRun)
		for i, tw := range adminTweaks {
			rep := e.applyOne(tw, dryRun, was[i], results[i])
			reports = append(reports, rep)
		}
	}
	return reports
}

func (e *Engine) applyOne(tw Tweak, dryRun bool, was bool, res ExecResult) ApplyReport {
	success := res.ExitCode == 0 && res.Error == "" && !res.Skipped
	if success && !dryRun && tw.Reversible {
		_ = e.Store.Record(LedgerEntry{
			ID:         tw.ID,
			OS:         osFromID(tw.ID),
			AppliedAt:  time.Now().UTC(),
			WasApplied: was,
			Apply:      tw.Apply.Command,
			Restore:    tw.Restore.Command,
		})
	}
	msg := "applied"
	if dryRun {
		msg = "dry-run"
	} else if !success {
		msg = "failed"
	}
	return ApplyReport{ID: tw.ID, OK: success || dryRun, DryRun: dryRun, Apply: res, Message: msg}
}

func (e *Engine) RestoreIDs(ids []string, dryRun bool) []ApplyReport {
	if len(ids) == 0 {
		ledger, err := e.Store.Load()
		if err == nil {
			for i := len(ledger.Entries) - 1; i >= 0; i-- {
				ids = append(ids, ledger.Entries[i].ID)
			}
		}
	}
	reports := make([]ApplyReport, 0, len(ids))
	for _, id := range ids {
		tw, ok := e.Catalog.ByID[id]
		if !ok {
			reports = append(reports, ApplyReport{ID: id, Message: "unknown tweak id"})
			continue
		}
		if !dryRun && !e.Mock && osFromID(tw.ID) != e.HostOS {
			reports = append(reports, ApplyReport{ID: id, Message: "refusing to restore a tweak for a different operating system"})
			continue
		}
		if !tw.Reversible {
			reports = append(reports, ApplyReport{ID: id, OK: true, DryRun: dryRun, Message: "skipped irreversible tweak"})
			continue
		}
		res := e.runMaybeElevated(tw, tw.Restore, dryRun)
		success := res.ExitCode == 0 && res.Error == "" && !res.Skipped
		if success && !dryRun {
			_ = e.Store.Remove(tw.ID)
		}
		msg := "restored"
		if dryRun {
			msg = "dry-run"
		} else if !success {
			msg = "failed"
		}
		reports = append(reports, ApplyReport{ID: id, OK: success || dryRun, DryRun: dryRun, Apply: res, Message: msg})
	}
	return reports
}

func osFromID(id string) string {
	switch {
	case strings.HasPrefix(id, "win.") || strings.HasPrefix(id, "win_"):
		return "windows"
	case strings.HasPrefix(id, "linux.") || strings.HasPrefix(id, "linux_"):
		return "linux"
	case strings.HasPrefix(id, "mac.") || strings.HasPrefix(id, "mac_"):
		return "macos"
	default:
		return ""
	}
}

func osPrefix(osName string) string {
	switch osName {
	case "windows":
		return "win_"
	case "linux":
		return "linux_"
	case "macos":
		return "mac_"
	default:
		return ""
	}
}

func (e *Engine) StatusMap(osName string) map[string]bool {
	out := map[string]bool{}
	if e.Mock {
		ids, _ := e.Store.AppliedIDs()
		for _, tw := range e.Catalog.ByOS[osName] {
			out[tw.ID] = tw.Reversible && ids[tw.ID]
		}
		return out
	}
	if osName != e.HostOS {
		ids, _ := e.Store.AppliedIDs()
		for _, tw := range e.Catalog.ByOS[osName] {
			out[tw.ID] = tw.Reversible && ids[tw.ID]
		}
		return out
	}
	for _, tw := range e.Catalog.ByOS[osName] {
		out[tw.ID] = tw.Reversible && e.Check(tw)
	}
	return out
}

func FormatCommand(cmd Command) string {
	return fmt.Sprintf("[%s] %s", cmd.Shell, cmd.Command)
}
