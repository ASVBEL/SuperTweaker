package main

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestCatalogCountsAndSchema(t *testing.T) {
	c, err := LoadCatalogs()
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]int{"windows": 116, "linux": 113, "macos": 116}
	seen := map[string]bool{}
	total := 0
	kwrite := 0
	dropins := 0
	experimental := 0
	oneShot := 0
	actions := 0
	for _, osName := range []string{"windows", "linux", "macos"} {
		tweaks := c.ByOS[osName]
		if len(tweaks) != want[osName] {
			t.Fatalf("%s has %d tweaks, want %d", osName, len(tweaks), want[osName])
		}
		restarts := map[string]int{}
		subs := map[string]int{}
		cats := map[string]int{}
		for _, tw := range tweaks {
			total++
			subs[tw.Subcategory]++
			cats[tw.Category]++
			if tw.RequiresRestart.Needed {
				restarts[tw.RequiresRestart.Target]++
			}
			if seen[tw.ID] {
				t.Fatalf("duplicate id %s", tw.ID)
			}
			seen[tw.ID] = true
			if tw.Title.EN == "" || tw.Title.RU == "" || tw.Description.EN == "" || tw.Description.RU == "" {
				t.Fatalf("%s missing RU/EN metadata", tw.ID)
			}
			if tw.Risk != "safe" && tw.Risk != "advanced" && tw.Risk != "expert" && tw.Risk != "experimental" {
				t.Fatalf("%s bad risk %s", tw.ID, tw.Risk)
			}
			if tw.Risk == "experimental" {
				experimental++
			}
			if tw.Apply.Command == "" || tw.Restore.Command == "" {
				t.Fatalf("%s missing apply/restore", tw.ID)
			}
			if tw.OneShot {
				oneShot++
				if tw.Check.Command != "" || tw.StatusExpected != "" {
					t.Fatalf("%s one-shot should have null status", tw.ID)
				}
				if tw.ControlType != "action" {
					t.Fatalf("%s one-shot control_type %s", tw.ID, tw.ControlType)
				}
			} else if tw.Check.Command == "" {
				t.Fatalf("%s missing status", tw.ID)
			}
			if tw.ControlType == "action" {
				actions++
			}
			if tw.Category == "" || tw.Subcategory == "" {
				t.Fatalf("%s missing mapped category", tw.ID)
			}
			if _, ok := c.Subcategories[tw.Subcategory]; !ok {
				t.Fatalf("%s subcategory %s missing from unified category map", tw.ID, tw.Subcategory)
			}
			if strings.Contains(tw.Apply.Command, "kwriteconfig5") || strings.Contains(tw.Apply.Command, "kwriteconfig6") {
				kwrite++
			}
			if strings.Contains(tw.Apply.Command, "99-supertweaker") {
				dropins++
			}
		}
		if len(subs) < 8 {
			t.Fatalf("%s has only %d granular categories", osName, len(subs))
		}
		if osName == "windows" && cats["tools"] != 0 {
			t.Fatalf("windows tools category should be empty, got %d", cats["tools"])
		}
		if osName == "linux" && (cats["gaming"] != 0 || cats["security-update"] != 0) {
			t.Fatalf("linux empty categories gaming=%d security=%d", cats["gaming"], cats["security-update"])
		}
		if osName == "macos" && (cats["gaming"] != 0 || cats["security-update"] != 0) {
			t.Fatalf("macos empty categories gaming=%d security=%d", cats["gaming"], cats["security-update"])
		}
		if osName == "windows" && restarts["explorer"] == 0 {
			t.Fatal("windows catalog missing explorer restart targets")
		}
		if osName == "linux" && restarts["logoff"] == 0 {
			t.Fatal("linux catalog missing logoff restart targets")
		}
		if osName == "macos" && (restarts["dock"] == 0 || restarts["finder"] == 0 || restarts["systemuiserver"] == 0) {
			t.Fatal("macos catalog missing dock/finder/systemuiserver restart targets")
		}
	}
	if total != 345 {
		t.Fatalf("total tweaks %d, want 345", total)
	}
	if oneShot != 9 {
		t.Fatalf("one-shot actions %d, want 9", oneShot)
	}
	if actions != 11 {
		t.Fatalf("action tweaks %d, want 11", actions)
	}
	if kwrite == 0 {
		t.Fatal("linux catalog missing kwriteconfig5/6 commands")
	}
	if dropins == 0 {
		t.Fatal("linux catalog missing 99-supertweaker drop-ins")
	}
	if experimental != 2 {
		t.Fatalf("experimental tweaks %d, want 2", experimental)
	}
	if c.SchemaVersion != "2.0" {
		t.Fatalf("schema_version %s", c.SchemaVersion)
	}
	bing := c.ByID["win_uwp_remove_bing_news"]
	clip := c.ByID["win_uwp_remove_clipchamp"]
	fast := c.ByID["win_power_disable_fast_startup"]
	if bing.Risk != "advanced" || clip.Risk != "advanced" {
		t.Fatalf("UWP removals should be advanced: %s %s", bing.Risk, clip.Risk)
	}
	if fast.RequiresRestart.Target != "reboot" {
		t.Fatalf("fast startup restart %+v", fast.RequiresRestart)
	}
}

func TestRestartSpecBooleanAndTarget(t *testing.T) {
	var a, b, c RestartSpec
	if err := json.Unmarshal([]byte(`true`), &a); err != nil || !a.Needed || a.Target != "reboot" {
		t.Fatalf("bool true: %+v %v", a, err)
	}
	if err := json.Unmarshal([]byte(`false`), &b); err != nil || b.Needed {
		t.Fatalf("bool false: %+v %v", b, err)
	}
	if err := json.Unmarshal([]byte(`"dock"`), &c); err != nil || !c.Needed || c.Target != "dock" {
		t.Fatalf("target dock: %+v %v", c, err)
	}
	if err := json.Unmarshal([]byte(`"none"`), &c); err != nil || c.Needed {
		t.Fatalf("none: %+v %v", c, err)
	}
	if err := json.Unmarshal([]byte(`"logoff"`), &c); err != nil || !c.Needed || c.Target != "logoff" {
		t.Fatalf("logoff: %+v %v", c, err)
	}
	for _, target := range []string{"explorer", "finder", "logoff", "reboot", "systemuiserver", "dock"} {
		var spec RestartSpec
		raw, _ := json.Marshal(target)
		if err := json.Unmarshal(raw, &spec); err != nil || !spec.Needed || spec.Target != target {
			t.Fatalf("target %s: %+v %v", target, spec, err)
		}
	}
}

func TestCategoryMappingPresetsAndConflicts(t *testing.T) {
	c, err := LoadCatalogs()
	if err != nil {
		t.Fatal(err)
	}
	tw, ok := c.ByID["win_explorer_show_file_ext"]
	if !ok {
		t.Fatal("missing windows explorer tweak")
	}
	if tw.Category != "ui-explorer" || tw.Subcategory != "explorer" {
		t.Fatalf("mapped category %+v", tw)
	}
	if tw.RequiresRestart.Target != "explorer" {
		t.Fatalf("restart %+v", tw.RequiresRestart)
	}
	if len(c.ExclusiveGroups) != 3 {
		t.Fatalf("exclusive groups %d", len(c.ExclusiveGroups))
	}
	png := c.ByID["mac_shot_format_png"]
	if len(png.ConflictsWith) == 0 || png.ConflictsWith[0] != "mac_shot_format_jpg" {
		t.Fatalf("png conflicts %+v", png.ConflictsWith)
	}
	wantPresets := map[string]map[string]int{
		"safe":    {"windows": 18, "linux": 15, "macos": 16},
		"gaming":  {"windows": 18, "linux": 14, "macos": 12},
		"dev":     {"windows": 14, "linux": 16, "macos": 20},
		"privacy": {"windows": 20, "linux": 14, "macos": 15},
		"minimal": {"windows": 20, "linux": 14, "macos": 15},
	}
	for preset, byOS := range wantPresets {
		for osName, n := range byOS {
			ids := c.PresetIDs(osName, preset)
			if len(ids) != n {
				t.Fatalf("preset %s/%s has %d ids, want %d", preset, osName, len(ids), n)
			}
		}
	}
	if got := c.PresetIDs("linux", "developer"); len(got) != 16 {
		t.Fatalf("developer alias %d", len(got))
	}
	macExpert := c.Filter("macos", "", "experimental", "", "", "", nil)
	if len(macExpert) != 2 {
		t.Fatalf("experimental filter got %d", len(macExpert))
	}
	if linuxExp := c.Filter("linux", "", "experimental", "", "", "", nil); len(linuxExp) != 0 {
		t.Fatalf("linux experimental should be 0, got %d", len(linuxExp))
	}
}

func testServer(t *testing.T) (*httptest.Server, *Store) {
	t.Helper()
	dir := t.TempDir()
	t.Setenv("SUPERTWEAKER_MOCK", "1")
	t.Setenv("SUPERTWEAKER_STATE", dir)
	catalog, err := LoadCatalogs()
	if err != nil {
		t.Fatal(err)
	}
	store, err := NewStore(dir)
	if err != nil {
		t.Fatal(err)
	}
	engine := NewEngine(catalog, store)
	engine.Mock = true
	srv := &Server{Catalog: catalog, Engine: engine, Store: store, Preview: "linux"}
	return httptest.NewServer(srv.routes()), store
}

func TestSearchFilterDryRunBackupAPI(t *testing.T) {
	ts, store := testServer(t)
	defer ts.Close()

	res, err := http.Get(ts.URL + "/api/tweaks?os=linux&q=swappiness")
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if csp := res.Header.Get("Content-Security-Policy"); !strings.Contains(csp, "script-src 'self'") {
		t.Fatalf("missing CSP: %s", csp)
	}
	var payload struct {
		Count  int `json:"count"`
		Tweaks []struct {
			ID string `json:"id"`
		} `json:"tweaks"`
	}
	if err := json.NewDecoder(res.Body).Decode(&payload); err != nil {
		t.Fatal(err)
	}
	if payload.Count < 1 {
		t.Fatal("search for swappiness returned no tweaks")
	}

	res, err = http.Get(ts.URL + "/api/tweaks?os=windows&q=HideFileExt")
	if err != nil {
		t.Fatal(err)
	}
	if err := json.NewDecoder(res.Body).Decode(&payload); err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	if payload.Count < 1 {
		t.Fatal("search for HideFileExt returned no tweaks")
	}

	res, err = http.Get(ts.URL + "/api/meta")
	if err != nil {
		t.Fatal(err)
	}
	var meta struct {
		Counts          map[string]int   `json:"counts"`
		ExclusiveGroups []ExclusiveGroup `json:"exclusive_groups"`
	}
	if err := json.NewDecoder(res.Body).Decode(&meta); err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	if meta.Counts["total"] != 345 {
		t.Fatalf("meta total %d", meta.Counts["total"])
	}
	if len(meta.ExclusiveGroups) != 3 {
		t.Fatalf("meta exclusive groups %d", len(meta.ExclusiveGroups))
	}

	res, err = http.Get(ts.URL + "/api/presets?os=linux")
	if err != nil {
		t.Fatal(err)
	}
	var presets struct {
		Presets []struct {
			ID  string   `json:"id"`
			IDs []string `json:"ids"`
		} `json:"presets"`
	}
	if err := json.NewDecoder(res.Body).Decode(&presets); err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	foundDev := false
	for _, p := range presets.Presets {
		if p.ID == "dev" {
			foundDev = true
			if len(p.IDs) != 16 {
				t.Fatalf("dev preset linux ids %d", len(p.IDs))
			}
		}
	}
	if !foundDev {
		t.Fatal("presets API missing dev")
	}

	body := bytes.NewBufferString(`{"ids":["linux_sysctl_swappiness_10"],"dry_run":true,"os":"linux"}`)
	res, err = http.Post(ts.URL+"/api/apply", "application/json", body)
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := io.ReadAll(res.Body)
	res.Body.Close()
	if !strings.Contains(string(raw), "dry-run") && !strings.Contains(string(raw), `"dry_run":true`) {
		t.Fatalf("dry-run response missing marker: %s", raw)
	}
	ledger, _ := store.Load()
	if len(ledger.Entries) != 0 {
		t.Fatal("dry-run wrote ledger entries")
	}

	body = bytes.NewBufferString(`{"ids":["linux_dev_git_default_branch_main"],"dry_run":false,"os":"linux"}`)
	res, err = http.Post(ts.URL+"/api/apply", "application/json", body)
	if err != nil {
		t.Fatal(err)
	}
	raw, _ = io.ReadAll(res.Body)
	res.Body.Close()
	if !strings.Contains(string(raw), `"snapshot"`) {
		t.Fatalf("apply missing atomic snapshot: %s", raw)
	}
	if !strings.Contains(string(raw), `"previousValue"`) || !strings.Contains(string(raw), `"existed"`) {
		t.Fatalf("atomic snapshot missing previousValue/existed: %s", raw)
	}
	ledger, _ = store.Load()
	if len(ledger.Entries) != 1 {
		t.Fatalf("expected ledger entry, got %d", len(ledger.Entries))
	}
	snaps, _ := store.ListSnapshots()
	if len(snaps) < 2 {
		t.Fatal("apply did not create a pre-apply snapshot")
	}

	body = bytes.NewBufferString(`{"ids":["linux_clean_user_thumbnails"],"dry_run":false,"os":"linux"}`)
	res, err = http.Post(ts.URL+"/api/apply", "application/json", body)
	if err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	res, err = http.Get(ts.URL + "/api/tweaks?os=linux&q=linux_clean_user_thumbnails")
	if err != nil {
		t.Fatal(err)
	}
	var oneShotPayload struct {
		Tweaks []struct {
			ID      string `json:"id"`
			Applied bool   `json:"applied"`
			OneShot bool   `json:"one_shot"`
		} `json:"tweaks"`
	}
	if err := json.NewDecoder(res.Body).Decode(&oneShotPayload); err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	for _, tw := range oneShotPayload.Tweaks {
		if tw.ID == "linux_clean_user_thumbnails" && (tw.Applied || !tw.OneShot) {
			t.Fatalf("one-shot marked applied: %+v", tw)
		}
	}

	res, err = http.Post(ts.URL+"/api/restore", "application/json", bytes.NewBufferString(`{"ids":["linux_dev_git_default_branch_main"]}`))
	if err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	ledger, _ = store.Load()
	if len(ledger.Entries) != 0 {
		t.Fatal("restore did not clear ledger")
	}

	res, err = http.Post(ts.URL+"/api/snapshots/delete", "application/json", bytes.NewBufferString(`{"id":"baseline"}`))
	if err != nil {
		t.Fatal(err)
	}
	if res.StatusCode == 200 {
		t.Fatal("protected baseline snapshot was deleted")
	}
	res.Body.Close()

	res, err = http.Get(ts.URL + "/")
	if err != nil {
		t.Fatal(err)
	}
	html, _ := io.ReadAll(res.Body)
	res.Body.Close()
	for _, needle := range []string{"SuperTweaker", "searchInput", "applyBar", "sidebar", `data-os="linux"`, "helperBadge", "mac-traffic-lights", "win-controls"} {
		if !strings.Contains(string(html), needle) {
			t.Fatalf("UI missing %s", needle)
		}
	}
	if strings.Contains(string(html), "style=") {
		t.Fatal("index.html still uses inline styles blocked by CSP")
	}
	res, err = http.Get(ts.URL + "/app.css")
	if err != nil {
		t.Fatal(err)
	}
	css, _ := io.ReadAll(res.Body)
	res.Body.Close()
	for _, needle := range []string{"--bg-mica", `data-os="macos"`, `data-os="linux"`, "Cantarell", "-apple-system", "#30D158", "#78AEED", "blur(20px)"} {
		if !strings.Contains(string(css), needle) {
			t.Fatalf("CSS missing %s", needle)
		}
	}
	res, err = http.Get(ts.URL + "/app.js")
	if err != nil {
		t.Fatal(err)
	}
	js, _ := io.ReadAll(res.Body)
	res.Body.Close()
	for _, needle := range []string{"function escapeHtml(", "restartExplorer", "restartDock", "restartFinder", "restartLogoff", "restartSystemUIServer", "requires_restart", "experimental", "oneshotTag", "copyDryRun", "exclusiveGroups", "data-os", "helperBadge", "restartTargets", "if (other.applied) state.pending.set(otherId, false)"} {
		if !strings.Contains(string(js), needle) {
			t.Fatalf("UI missing %s", needle)
		}
	}
	if strings.Contains(string(js), "style=") {
		t.Fatal("UI still uses inline styles blocked by CSP")
	}
}

func TestCrossCompile(t *testing.T) {
	if testing.Short() {
		t.Skip("short")
	}
	targets := [][2]string{
		{"windows", "amd64"}, {"windows", "arm64"},
		{"linux", "amd64"}, {"linux", "arm64"},
		{"darwin", "arm64"}, {"darwin", "amd64"},
	}
	dir := t.TempDir()
	for _, tgt := range targets {
		out := filepath.Join(dir, "st-"+tgt[0]+"-"+tgt[1])
		cmd := exec.Command("go", "build", "-o", out, ".")
		cmd.Env = append(os.Environ(), "CGO_ENABLED=0", "GOOS="+tgt[0], "GOARCH="+tgt[1])
		cmd.Dir = "."
		if outb, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("cross compile %s/%s: %v\n%s", tgt[0], tgt[1], err, outb)
		}
	}
}
