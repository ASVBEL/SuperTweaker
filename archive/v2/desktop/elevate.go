package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
)

func processIsAdmin() bool {
	if runtime.GOOS == "windows" {
		cmd := exec.Command("net", "session")
		return cmd.Run() == nil
	}
	return os.Geteuid() == 0
}

func (e *Engine) runMaybeElevated(tw Tweak, cmd Command, dryRun bool) ExecResult {
	if dryRun || e.Mock || !tw.RequiresAdmin || processIsAdmin() {
		return e.Run(cmd, dryRun)
	}
	return e.RunElevated([]Command{cmd}, dryRun)[0]
}

func (e *Engine) RunElevated(cmds []Command, dryRun bool) []ExecResult {
	out := make([]ExecResult, len(cmds))
	if len(cmds) == 0 {
		return out
	}
	if dryRun || e.Mock || processIsAdmin() {
		for i, cmd := range cmds {
			out[i] = e.Run(cmd, dryRun)
		}
		return out
	}
	script, resultsPath, err := writeElevatedScript(cmds)
	if err != nil {
		for i, cmd := range cmds {
			out[i] = ExecResult{Command: cmd.Command, Shell: cmd.Shell, ExitCode: 1, Error: err.Error()}
		}
		return out
	}
	defer os.Remove(script)
	defer os.Remove(resultsPath)
	res := e.invokeElevated(script)
	codes := readElevatedResults(resultsPath, len(cmds), res)
	for i, cmd := range cmds {
		item := res
		item.Command = cmd.Command
		item.Shell = cmd.Shell
		item.ExitCode = codes[i]
		if codes[i] != 0 && item.Error == "" {
			item.Error = "elevated command failed"
		}
		out[i] = item
	}
	return out
}

func writeElevatedScript(cmds []Command) (string, string, error) {
	dir := os.TempDir()
	resultsPath := filepath.Join(dir, "supertweaker-elevate.results")
	if runtime.GOOS == "windows" {
		path := filepath.Join(dir, "supertweaker-elevate.cmd")
		var b strings.Builder
		b.WriteString("@echo off\r\n")
		b.WriteString("setlocal EnableDelayedExpansion\r\n")
		b.WriteString("type nul > " + quoteWindows(resultsPath) + "\r\n")
		for _, cmd := range cmds {
			if cmd.Shell == "powershell" {
				b.WriteString("powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command ")
				b.WriteString(quoteWindows(cmd.Command))
				b.WriteString("\r\n")
			} else {
				b.WriteString(cmd.Command)
				b.WriteString("\r\n")
			}
			b.WriteString("echo !ERRORLEVEL!>> " + quoteWindows(resultsPath) + "\r\n")
		}
		b.WriteString("exit /b 0\r\n")
		return path, resultsPath, os.WriteFile(path, []byte(b.String()), 0o700)
	}
	path := filepath.Join(dir, "supertweaker-elevate.sh")
	var b strings.Builder
	b.WriteString("#!/bin/bash\n")
	b.WriteString(": > " + quoteUnix(resultsPath) + "\n")
	for _, cmd := range cmds {
		b.WriteString("{ ")
		b.WriteString(cmd.Command)
		b.WriteString("; echo $? >> " + quoteUnix(resultsPath) + "; }\n")
	}
	b.WriteString("exit 0\n")
	return path, resultsPath, os.WriteFile(path, []byte(b.String()), 0o700)
}

func readElevatedResults(path string, n int, fallback ExecResult) []int {
	codes := make([]int, n)
	raw, err := os.ReadFile(path)
	if err != nil {
		for i := range codes {
			codes[i] = fallback.ExitCode
			if fallback.Error != "" && codes[i] == 0 {
				codes[i] = 1
			}
		}
		return codes
	}
	lines := strings.Split(strings.ReplaceAll(string(raw), "\r\n", "\n"), "\n")
	idx := 0
	for _, line := range lines {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		if idx >= n {
			break
		}
		code := 1
		fmt.Sscanf(line, "%d", &code)
		codes[idx] = code
		idx++
	}
	for ; idx < n; idx++ {
		codes[idx] = 1
	}
	return codes
}

func quoteWindows(s string) string {
	return `"` + strings.ReplaceAll(s, `"`, `\"`) + `"`
}

func (e *Engine) invokeElevated(script string) ExecResult {
	switch runtime.GOOS {
	case "windows":
		ps := fmt.Sprintf(`Start-Process -FilePath '%s' -Verb RunAs -Wait`, strings.ReplaceAll(script, `'`, `''`))
		return e.Run(Command{Shell: "powershell", Command: ps}, false)
	case "darwin":
		osa := fmt.Sprintf(`do shell script "bash %s" with administrator privileges`, strings.ReplaceAll(script, `"`, `\"`))
		return e.Run(Command{Shell: "bash", Command: "osascript -e " + quoteUnix(osa)}, false)
	default:
		if lookPath("pkexec") {
			return e.Run(Command{Shell: "bash", Command: "pkexec bash " + quoteUnix(script)}, false)
		}
		if lookPath("sudo") {
			return e.Run(Command{Shell: "bash", Command: "sudo -n bash " + quoteUnix(script)}, false)
		}
		return ExecResult{ExitCode: 1, Error: "no elevation helper available (pkexec/sudo)", Command: script, Shell: "bash"}
	}
}

func quoteUnix(s string) string {
	return "'" + strings.ReplaceAll(s, `'`, `'"'"'`) + "'"
}
