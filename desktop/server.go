package main

import (
	"encoding/json"
	"io/fs"
	"net/http"
	"strings"
)

type Server struct {
	Catalog *Catalogs
	Engine  *Engine
	Store   *Store
	Preview string
}

func (s *Server) routes() http.Handler {
	mux := http.NewServeMux()
	web, err := fs.Sub(webFS, "web")
	if err != nil {
		panic(err)
	}
	mux.Handle("/", http.FileServer(http.FS(web)))
	mux.HandleFunc("/api/meta", s.handleMeta)
	mux.HandleFunc("/api/sysinfo", s.handleSysinfo)
	mux.HandleFunc("/api/tweaks", s.handleTweaks)
	mux.HandleFunc("/api/presets", s.handlePresets)
	mux.HandleFunc("/api/apply", s.handleApply)
	mux.HandleFunc("/api/restore", s.handleRestore)
	mux.HandleFunc("/api/ledger", s.handleLedger)
	mux.HandleFunc("/api/status", s.handleStatus)
	mux.HandleFunc("/api/snapshots", s.handleSnapshots)
	mux.HandleFunc("/api/snapshots/restore", s.handleSnapshotRestore)
	mux.HandleFunc("/api/snapshots/delete", s.handleSnapshotDelete)
	mux.HandleFunc("/api/export", s.handleExport)
	mux.HandleFunc("/api/import", s.handleImport)
	mux.HandleFunc("/api/restart", s.handleRestart)
	mux.HandleFunc("/api/rollback", s.handleRollback)
	return withSecurityHeaders(mux)
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func (s *Server) selectedOS(r *http.Request) string {
	osName := r.URL.Query().Get("os")
	if osName == "" {
		osName = s.Preview
	}
	if osName == "" {
		osName = s.Engine.HostOS
	}
	switch osName {
	case "windows", "linux", "macos":
		return osName
	default:
		return s.Engine.HostOS
	}
}

func (s *Server) handleMeta(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, 200, map[string]any{
		"name":           "SuperTweaker",
		"version":        "2.0.0",
		"host_os":        s.Engine.HostOS,
		"preview":        s.selectedOS(r),
		"counts":         map[string]int{"windows": len(s.Catalog.ByOS["windows"]), "linux": len(s.Catalog.ByOS["linux"]), "macos": len(s.Catalog.ByOS["macos"]), "total": len(s.Catalog.ByID)},
		"mock":           s.Engine.Mock,
		"categories":     specCategories,
		"subcategories":  s.Catalog.Subcategories,
		"schema_version":     s.Catalog.SchemaVersion,
		"sidebar_categories": s.Catalog.SidebarCategories,
		"exclusive_groups":   s.Catalog.ExclusiveGroups,
	})
}

func (s *Server) handleSysinfo(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, 200, CollectSysInfo(s.Catalog))
}

func (s *Server) handleTweaks(w http.ResponseWriter, r *http.Request) {
	osName := s.selectedOS(r)
	appliedIDs, _ := s.Store.AppliedIDs()
	if r.URL.Query().Get("refresh") == "1" {
		appliedIDs = s.Engine.StatusMap(osName)
	}
	list := annotateCompatibility(osName, s.Engine.HostOS, s.Engine.Mock, s.Catalog.Filter(
		osName,
		r.URL.Query().Get("q"),
		r.URL.Query().Get("risk"),
		r.URL.Query().Get("category"),
		r.URL.Query().Get("subcategory"),
		r.URL.Query().Get("applied"),
		appliedIDs,
	))
	type item struct {
		Tweak
		Applied bool `json:"applied"`
	}
	out := make([]item, 0, len(list))
	for _, tw := range list {
		applied := appliedIDs[tw.ID] && tw.Reversible && !tw.OneShot
		out = append(out, item{Tweak: tw, Applied: applied})
	}
	writeJSON(w, 200, map[string]any{"os": osName, "count": len(out), "tweaks": out})
}

func (s *Server) handlePresets(w http.ResponseWriter, r *http.Request) {
	osName := s.selectedOS(r)
	type presetOut struct {
		ID          string    `json:"id"`
		Title       Localized `json:"title"`
		Description Localized `json:"description"`
		IDs         []string  `json:"ids"`
	}
	var out []presetOut
	for _, name := range []string{"safe", "gaming", "dev", "privacy", "minimal"} {
		if mapped, ok := s.Catalog.MapPresets[name]; ok {
			out = append(out, presetOut{ID: name, Title: mapped.Name, Description: mapped.Description, IDs: s.Catalog.PresetIDs(osName, name)})
			continue
		}
		p := s.Catalog.Presets[name]
		out = append(out, presetOut{ID: name, Title: p.Title, Description: p.Description, IDs: s.Catalog.PresetIDs(osName, name)})
	}
	writeJSON(w, 200, map[string]any{"os": osName, "presets": out})
}

type idsRequest struct {
	IDs        []string `json:"ids"`
	DryRun     bool     `json:"dry_run"`
	Preset     string   `json:"preset"`
	OS         string   `json:"os"`
	AutoBackup bool     `json:"auto_backup"`
	Reason     string   `json:"reason"`
}

func (s *Server) handleApply(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req idsRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	osName := req.OS
	if osName == "" {
		osName = s.selectedOS(r)
	}
	ids := req.IDs
	if req.Preset != "" {
		ids = s.Catalog.PresetIDs(osName, req.Preset)
	}
	if len(ids) == 0 {
		writeJSON(w, 400, map[string]string{"error": "no tweaks selected"})
		return
	}
	var snap Snapshot
	if !req.DryRun {
		prior := s.capturePrior(ids)
		created, err := s.Store.CreateSnapshotWithPrior("Auto-backup before apply", "Авто-бэкап перед применением", req.Reason, prior)
		if err != nil {
			writeJSON(w, 500, map[string]string{"error": "atomic backup failed: " + err.Error()})
			return
		}
		snap = created
	}
	reports := s.Engine.ApplyIDs(ids, req.DryRun, osName)
	applied := make([]string, 0, len(reports))
	failed := false
	var restartTweaks []Tweak
	for _, rep := range reports {
		if rep.OK && !rep.DryRun {
			applied = append(applied, rep.ID)
			if tw, ok := s.Catalog.ByID[rep.ID]; ok {
				restartTweaks = append(restartTweaks, tw)
			}
		}
		if !rep.OK {
			failed = true
		}
	}
	writeJSON(w, 200, map[string]any{
		"reports":         reports,
		"snapshot":        snap,
		"applied_ids":     applied,
		"partial_failure": failed && len(applied) > 0,
		"restart_targets": collectRestartTargets(restartTweaks),
	})
}

func (s *Server) capturePrior(ids []string) []PriorState {
	prior := make([]PriorState, 0, len(ids))
	for _, id := range ids {
		tw, ok := s.Catalog.ByID[id]
		if !ok {
			continue
		}
		applied := s.Engine.Check(tw)
		out := ""
		existed := applied
		if tw.Check.Command != "" && !s.Engine.Mock {
			res := s.Engine.Run(tw.Check, false)
			out = strings.TrimSpace(res.Stdout + "\n" + res.Stderr)
			existed = res.ExitCode == 0 && !res.Skipped
		}
		prev := out
		if prev == "" {
			if applied {
				prev = "applied"
			} else {
				prev = "default"
			}
		}
		prior = append(prior, PriorState{ID: id, Applied: applied, PreviousValue: prev, CheckOutput: out, Existed: existed})
	}
	return prior
}

func (s *Server) handleRestore(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req idsRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	writeJSON(w, 200, map[string]any{"reports": s.Engine.RestoreIDs(req.IDs, req.DryRun)})
}

func (s *Server) handleLedger(w http.ResponseWriter, r *http.Request) {
	ledger, err := s.Store.Load()
	if err != nil {
		writeJSON(w, 500, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, 200, ledger)
}

func (s *Server) handleStatus(w http.ResponseWriter, r *http.Request) {
	osName := s.selectedOS(r)
	writeJSON(w, 200, map[string]any{"os": osName, "applied": s.Engine.StatusMap(osName)})
}

func (s *Server) handleSnapshots(w http.ResponseWriter, r *http.Request) {
	if r.Method == http.MethodPost {
		snap, err := s.Store.CreateSnapshot("Manual snapshot", "Ручной снимок", "manual")
		if err != nil {
			writeJSON(w, 500, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, 200, snap)
		return
	}
	snaps, err := s.Store.ListSnapshots()
	if err != nil {
		writeJSON(w, 500, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, 200, map[string]any{"snapshots": snaps})
}

func (s *Server) handleSnapshotRestore(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req struct {
		ID     string `json:"id"`
		DryRun bool   `json:"dry_run"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	snap, ok, err := s.Store.GetSnapshot(req.ID)
	if err != nil || !ok {
		writeJSON(w, 404, map[string]string{"error": "snapshot not found"})
		return
	}
	want := map[string]bool{}
	for _, id := range snap.TweakIDs {
		want[id] = true
	}
	applied, _ := s.Store.AppliedIDs()
	var restoreIDs, applyIDs []string
	for id := range applied {
		if !want[id] {
			if tw, ok := s.Catalog.ByID[id]; ok && !tw.Reversible {
				continue
			}
			restoreIDs = append(restoreIDs, id)
		}
	}
	for id := range want {
		if !applied[id] {
			applyIDs = append(applyIDs, id)
		}
	}
	reports := s.Engine.RestoreIDs(restoreIDs, req.DryRun)
	reports = append(reports, s.Engine.ApplyIDs(applyIDs, req.DryRun, "")...)
	writeJSON(w, 200, map[string]any{"snapshot": snap, "reports": reports})
}

func (s *Server) handleSnapshotDelete(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req struct {
		ID string `json:"id"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	if err := s.Store.DeleteSnapshot(req.ID); err != nil {
		writeJSON(w, 400, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, 200, map[string]any{"ok": true})
}

func (s *Server) handleExport(w http.ResponseWriter, r *http.Request) {
	ids, _ := s.Store.AppliedIDs()
	list := make([]string, 0, len(ids))
	for id := range ids {
		list = append(list, id)
	}
	writeJSON(w, 200, map[string]any{
		"app":           "SuperTweaker",
		"version":       "2.0.0",
		"os":            s.Engine.HostOS,
		"appliedTweaks": list,
	})
}

func (s *Server) handleImport(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req struct {
		AppliedTweaks []string `json:"appliedTweaks"`
		DryRun        bool     `json:"dry_run"`
		OS            string   `json:"os"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	writeJSON(w, 200, map[string]any{"reports": s.Engine.ApplyIDs(req.AppliedTweaks, req.DryRun, req.OS)})
}

func (s *Server) handleRestart(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req struct {
		Targets []string `json:"targets"`
		Confirm bool     `json:"confirm"`
		DryRun  bool     `json:"dry_run"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	seen := map[string]bool{}
	var reports []ApplyReport
	for _, target := range req.Targets {
		if target == "" || target == "none" || seen[target] {
			continue
		}
		seen[target] = true
		if needsConfirmRestart(target) && !req.Confirm {
			reports = append(reports, ApplyReport{ID: target, Message: "confirmation required"})
			continue
		}
		cmd, ok := restartCommand(target)
		if !ok {
			reports = append(reports, ApplyReport{ID: target, Message: "unknown restart target"})
			continue
		}
		if !req.DryRun && !s.Engine.Mock && !restartAllowedOnHost(target, s.Engine.HostOS) {
			reports = append(reports, ApplyReport{ID: target, Message: "restart target is not available on this host"})
			continue
		}
		if needsConfirmRestart(target) {
			reports = append(reports, ApplyReport{ID: target, OK: true, DryRun: req.DryRun, Message: "confirmed; restart the session or machine from the OS"})
			continue
		}
		res := s.Engine.Run(cmd, req.DryRun || s.Engine.Mock)
		okRun := res.ExitCode == 0 && res.Error == "" && !res.Skipped
		reports = append(reports, ApplyReport{ID: target, OK: okRun || req.DryRun || s.Engine.Mock, DryRun: req.DryRun, Apply: res, Message: "restarted"})
	}
	writeJSON(w, 200, map[string]any{"reports": reports, "targets": req.Targets})
}

func (s *Server) handleRollback(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "POST required"})
		return
	}
	var req struct {
		IDs    []string `json:"ids"`
		DryRun bool     `json:"dry_run"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "invalid JSON"})
		return
	}
	writeJSON(w, 200, map[string]any{"reports": s.Engine.RestoreIDs(req.IDs, req.DryRun)})
}

func sanitizeAddr(addr string) string {
	if addr == "" {
		return "127.0.0.1:17890"
	}
	if strings.HasPrefix(addr, ":") {
		return "127.0.0.1" + addr
	}
	return addr
}
