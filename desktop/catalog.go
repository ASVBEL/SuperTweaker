package main

import (
	"embed"
	"encoding/json"
	"fmt"
	"strings"
)

//go:embed catalogs/*.json
var catalogFS embed.FS

type Localized struct {
	EN string `json:"en"`
	RU string `json:"ru"`
}

type Command struct {
	Shell   string `json:"shell"`
	Command string `json:"command"`
}

func (c *Command) UnmarshalJSON(b []byte) error {
	b = bytesTrim(b)
	if len(b) == 0 || string(b) == "null" {
		*c = Command{}
		return nil
	}
	if b[0] == '"' {
		var s string
		if err := json.Unmarshal(b, &s); err != nil {
			return err
		}
		c.Command = s
		return nil
	}
	type alias Command
	var raw alias
	if err := json.Unmarshal(b, &raw); err != nil {
		return err
	}
	*c = Command(raw)
	return nil
}

type Operation struct {
	Kind    string `json:"kind"`
	Target  string `json:"target"`
	Before  string `json:"before,omitempty"`
	After   string `json:"after,omitempty"`
	Apply   string `json:"apply,omitempty"`
	Restore string `json:"restore,omitempty"`
}

// RestartSpec accepts both a boolean and a targeted service name
// ("explorer", "dock", "finder", "session", "reboot", "systemuiserver").
type RestartSpec struct {
	Needed bool   `json:"needed"`
	Target string `json:"target,omitempty"`
}

func (r RestartSpec) MarshalJSON() ([]byte, error) {
	if r.Target != "" {
		return json.Marshal(r.Target)
	}
	return json.Marshal(r.Needed)
}

func (r *RestartSpec) UnmarshalJSON(b []byte) error {
	b = bytesTrim(b)
	if len(b) == 0 || string(b) == "null" {
		*r = RestartSpec{}
		return nil
	}
	if b[0] == '"' {
		var s string
		if err := json.Unmarshal(b, &s); err != nil {
			return err
		}
		*r = normalizeRestart(s)
		return nil
	}
	var flag bool
	if err := json.Unmarshal(b, &flag); err != nil {
		return err
	}
	if flag {
		*r = RestartSpec{Needed: true, Target: "reboot"}
	} else {
		*r = RestartSpec{}
	}
	return nil
}

func normalizeRestart(s string) RestartSpec {
	s = strings.ToLower(strings.TrimSpace(s))
	switch s {
	case "", "false", "none", "no", "0":
		return RestartSpec{}
	case "true", "yes", "1":
		return RestartSpec{Needed: true, Target: "reboot"}
	case "logoff", "logout":
		return RestartSpec{Needed: true, Target: "logoff"}
	case "session":
		return RestartSpec{Needed: true, Target: "session"}
	default:
		return RestartSpec{Needed: true, Target: s}
	}
}

func bytesTrim(b []byte) []byte {
	return []byte(strings.TrimSpace(string(b)))
}

type Tweak struct {
	ID              string      `json:"id"`
	Category        string      `json:"category"`
	Subcategory     string      `json:"subcategory"`
	Risk            string      `json:"risk"`
	RequiresAdmin   bool        `json:"requires_admin"`
	RequiresReboot  bool        `json:"requires_reboot"`
	RequiresRestart RestartSpec `json:"requires_restart"`
	Reversible      bool        `json:"reversible"`
	AppliesTo       []string    `json:"applies_to,omitempty"`
	Title           Localized   `json:"title"`
	Name            Localized   `json:"name"`
	Description     Localized   `json:"description"`
	Details         Localized   `json:"details"`
	Apply           Command     `json:"apply"`
	Restore         Command     `json:"restore"`
	Check           Command     `json:"check"`
	StatusExpected  string      `json:"status_expected,omitempty"`
	ControlType     string      `json:"control_type"`
	Tags            []string    `json:"tags"`
	Operations      []Operation `json:"operations"`
	Compatible      bool        `json:"compatible"`
	NAReason        string      `json:"na_reason,omitempty"`
	OneShot         bool        `json:"one_shot"`
	Presets         []string    `json:"presets,omitempty"`
	ConflictsWith   []string    `json:"conflicts_with,omitempty"`
}

type rawTweak struct {
	ID              string          `json:"id"`
	Category        string          `json:"category"`
	Name            Localized       `json:"name"`
	Title           Localized       `json:"title"`
	Description     Localized       `json:"description"`
	Details         Localized       `json:"details"`
	Risk            string          `json:"risk"`
	RequiresAdmin   bool            `json:"requires_admin"`
	RequiresReboot  bool            `json:"requires_reboot"`
	RequiresRestart json.RawMessage `json:"requires_restart"`
	Reversible      *bool           `json:"reversible"`
	AppliesTo       []string        `json:"applies_to"`
	Apply           Command         `json:"apply"`
	Restore         Command         `json:"restore"`
	Check           Command         `json:"check"`
	Status          Command         `json:"status"`
	StatusExpected  *string         `json:"status_expected"`
	ControlType     string          `json:"controlType"`
	ControlTypeAlt  string          `json:"control_type"`
	Tags            []string        `json:"tags"`
	Operations      []Operation     `json:"operations"`
	UICategory      string          `json:"ui_category"`
	Presets         []string        `json:"presets"`
	ConflictsWith   []string        `json:"conflicts_with"`
}

type CatalogFile struct {
	OS      string     `json:"os"`
	Version string     `json:"version"`
	Tweaks  []rawTweak `json:"tweaks"`
}

type UICategoryMeta struct {
	RU   string `json:"ru"`
	EN   string `json:"en"`
	Icon string `json:"icon"`
}

type UnifiedPreset struct {
	Name        Localized      `json:"name"`
	Description Localized      `json:"description"`
	Counts      map[string]int `json:"counts"`
}

type UnifiedCatalog struct {
	SchemaVersion           string                    `json:"schema_version"`
	Categories              map[string]Localized      `json:"categories"`
	UICategories            map[string]UICategoryMeta `json:"ui_categories"`
	CategoryMap             map[string]string         `json:"category_map"`
	MutuallyExclusiveGroups []ExclusiveGroup          `json:"mutually_exclusive_groups"`
	Presets                 map[string]UnifiedPreset  `json:"presets"`
	Counts                  map[string]any            `json:"counts"`
}

type Preset struct {
	Title       Localized `json:"title"`
	Description Localized `json:"description"`
	RiskMax     string    `json:"risk_max,omitempty"`
	Categories  []string  `json:"categories,omitempty"`
}

type SidebarCategory struct {
	ID   string    `json:"id"`
	Icon string    `json:"icon"`
	Name Localized `json:"name"`
}

type ExclusiveGroup struct {
	ID       string   `json:"id"`
	OS       string   `json:"os"`
	TweakIDs []string `json:"tweak_ids"`
}

type MapPreset struct {
	ID          string              `json:"id"`
	Risk        string              `json:"risk"`
	Name        Localized           `json:"name"`
	Description Localized           `json:"description"`
	Tweaks      map[string][]string `json:"tweaks"`
}

type CategoryMapFile struct {
	SchemaVersion           string               `json:"schema_version"`
	SidebarCategories       []SidebarCategory    `json:"sidebar_categories"`
	CategoryMap             map[string]string    `json:"category_map"`
	MutuallyExclusiveGroups []ExclusiveGroup     `json:"mutually_exclusive_groups"`
	Presets                 map[string]MapPreset `json:"presets"`
}

type Catalogs struct {
	ByOS              map[string][]Tweak
	ByID              map[string]Tweak
	Presets           map[string]Preset
	MapPresets        map[string]MapPreset
	Subcategories     map[string]Localized
	SidebarCategories []SidebarCategory
	ExclusiveGroups   []ExclusiveGroup
	SchemaVersion     string
}

var specCategories = []string{
	"system", "privacy", "ui-explorer", "network", "gaming",
	"services", "power", "cleanup", "security-update", "tools",
}

var sidebarCategoryMap = map[string]string{
	"explorer":            "ui-explorer",
	"context_menu":        "ui-explorer",
	"taskbar":             "ui-explorer",
	"start_menu":          "ui-explorer",
	"ui_appearance":       "ui-explorer",
	"input_mouse_kb":      "system",
	"gnome_ui":            "ui-explorer",
	"kde_ui":              "ui-explorer",
	"audio_media":         "system",
	"finder":              "ui-explorer",
	"dock":                "ui-explorer",
	"animations_ui":       "ui-explorer",
	"screenshots":         "tools",
	"trackpad_keyboard":   "system",
	"spotlight":           "privacy",
	"privacy_telemetry":   "privacy",
	"privacy_security":    "privacy",
	"windows_update":      "security-update",
	"performance":         "system",
	"sysctl_kernel":       "system",
	"filesystem_io":       "system",
	"power":               "power",
	"network":             "network",
	"gaming":              "gaming",
	"systemd_services":    "services",
	"cleanup_storage":     "cleanup",
	"cleanup_maintenance": "cleanup",
	"bloatware_uwp":       "services",
	"dev_terminal":        "tools",
	"safari_apps":         "tools",
	"system":              "system",
	"privacy":             "privacy",
	"ui-explorer":         "ui-explorer",
	"services":            "services",
	"cleanup":             "cleanup",
	"security-update":     "security-update",
	"tools":               "tools",
}

func mapSidebarCategory(raw rawTweak) (sidebar, sub string) {
	sub = raw.Category
	sidebar = sidebarCategoryMap[raw.Category]
	if sidebar == "" {
		sidebar = raw.Category
	}
	return sidebar, sub
}

func applyCatalogOverrides(tw *Tweak) {
	switch tw.ID {
	case "win_uwp_remove_bing_news", "win_uwp_remove_clipchamp":
		tw.Risk = "advanced"
	case "win_power_disable_fast_startup":
		tw.RequiresRestart = RestartSpec{Needed: true, Target: "reboot"}
		tw.RequiresReboot = true
	}
}

func normalizeRisk(risk string) string {
	switch strings.ToLower(strings.TrimSpace(risk)) {
	case "expert", "experimental":
		return strings.ToLower(strings.TrimSpace(risk))
	case "advanced":
		return "advanced"
	default:
		return "safe"
	}
}

func inferShell(osName string, cmd string) string {
	lower := strings.ToLower(strings.TrimSpace(cmd))
	if osName == "windows" {
		if strings.HasPrefix(lower, "powershell") || strings.HasPrefix(lower, "pwsh") {
			return "powershell"
		}
		return "cmd"
	}
	return "bash"
}

func adaptTweak(osName string, raw rawTweak) (Tweak, error) {
	tw := Tweak{
		ID:             raw.ID,
		RequiresAdmin:  raw.RequiresAdmin,
		RequiresReboot: raw.RequiresReboot,
		AppliesTo:      raw.AppliesTo,
		Description:    raw.Description,
		Details:        raw.Details,
		Apply:          raw.Apply,
		Restore:        raw.Restore,
		Check:          raw.Check,
		ControlType:    raw.ControlType,
		Tags:           raw.Tags,
		Operations:     raw.Operations,
		Compatible:     true,
		Reversible:     true,
		Presets:        raw.Presets,
		ConflictsWith:  raw.ConflictsWith,
	}
	if tw.ControlType == "" {
		tw.ControlType = raw.ControlTypeAlt
	}
	if raw.StatusExpected != nil {
		tw.StatusExpected = *raw.StatusExpected
	}
	if raw.Name.EN != "" || raw.Name.RU != "" {
		tw.Name = raw.Name
		tw.Title = raw.Name
	} else {
		tw.Title = raw.Title
		tw.Name = raw.Title
	}
	if tw.Check.Command == "" {
		tw.Check = raw.Status
	}
	if raw.Reversible != nil {
		tw.Reversible = *raw.Reversible
	}
	tw.Risk = normalizeRisk(raw.Risk)
	tw.Category, tw.Subcategory = mapSidebarCategory(raw)
	if raw.UICategory != "" {
		tw.Category = raw.UICategory
		tw.Subcategory = raw.Category
	}
	if len(raw.RequiresRestart) > 0 {
		if err := tw.RequiresRestart.UnmarshalJSON(raw.RequiresRestart); err != nil {
			return tw, fmt.Errorf("%s requires_restart: %w", raw.ID, err)
		}
	} else if raw.RequiresReboot {
		tw.RequiresRestart = RestartSpec{Needed: true, Target: "reboot"}
	}
	if tw.Apply.Shell == "" {
		tw.Apply.Shell = inferShell(osName, tw.Apply.Command)
	}
	if tw.Restore.Shell == "" {
		tw.Restore.Shell = inferShell(osName, tw.Restore.Command)
	}
	if tw.Check.Shell == "" {
		tw.Check.Shell = inferShell(osName, tw.Check.Command)
	}
	normalizeTweak(&tw)
	applyCatalogOverrides(&tw)
	return tw, nil
}

func normalizeTweak(tw *Tweak) {
	if tw.ControlType == "" {
		if !tw.Reversible {
			tw.ControlType = "action"
		} else {
			tw.ControlType = "toggle"
		}
	}
	if !tw.Reversible {
		tw.ControlType = "action"
		tw.OneShot = tw.Check.Command == "" || strings.Contains(strings.ToLower(tw.Restore.Command), "one-shot")
	}
	if !tw.RequiresRestart.Needed && tw.RequiresReboot {
		tw.RequiresRestart = RestartSpec{Needed: true, Target: "reboot"}
	}
	if tw.RequiresRestart.Needed && tw.RequiresRestart.Target == "reboot" {
		tw.RequiresReboot = true
	}
	if tw.Details.EN == "" {
		tw.Details = tw.Description
	}
	if tw.Title.EN == "" && tw.Name.EN != "" {
		tw.Title = tw.Name
	}
	if len(tw.Operations) == 0 {
		kind := "command"
		switch {
		case strings.Contains(tw.Apply.Command, "reg "):
			kind = "registry"
		case strings.Contains(tw.Apply.Command, "defaults "):
			kind = "defaults"
		case strings.Contains(tw.Apply.Command, "sysctl") || strings.Contains(tw.Apply.Command, "99-supertweaker"):
			kind = "sysctl"
		case strings.Contains(tw.Apply.Command, "systemctl") || strings.Contains(tw.Apply.Command, "sc "):
			kind = "service"
		case strings.Contains(tw.Apply.Command, "gsettings") || strings.Contains(tw.Apply.Command, "kwriteconfig"):
			kind = "file"
		}
		tw.Operations = []Operation{{
			Kind:    kind,
			Target:  tw.ID,
			Before:  "OS default / previous",
			After:   tw.StatusExpected,
			Apply:   tw.Apply.Command,
			Restore: tw.Restore.Command,
		}}
		if tw.Operations[0].After == "" {
			tw.Operations[0].After = "SuperTweaker applied value"
		}
	}
	if len(tw.Tags) == 0 {
		tw.Tags = []string{tw.Category, tw.Subcategory, tw.Risk, tw.Title.EN}
	}
	tw.Compatible = true
}

func parseCatalogBytes(osName string, raw []byte) ([]Tweak, error) {
	raw = bytesTrim(raw)
	var items []rawTweak
	if len(raw) > 0 && raw[0] == '[' {
		if err := json.Unmarshal(raw, &items); err != nil {
			return nil, err
		}
	} else {
		var file CatalogFile
		if err := json.Unmarshal(raw, &file); err != nil {
			return nil, err
		}
		items = file.Tweaks
	}
	out := make([]Tweak, 0, len(items))
	for _, item := range items {
		tw, err := adaptTweak(osName, item)
		if err != nil {
			return nil, err
		}
		out = append(out, tw)
	}
	return out, nil
}

func LoadCatalogs() (*Catalogs, error) {
	c := &Catalogs{
		ByOS:          map[string][]Tweak{},
		ByID:          map[string]Tweak{},
		MapPresets:    map[string]MapPreset{},
		Subcategories: map[string]Localized{},
		SchemaVersion: "2.0",
	}
	if raw, err := catalogFS.ReadFile("catalogs/category-and-presets-map.json"); err != nil {
		return nil, err
	} else {
		var mapped CategoryMapFile
		if err := json.Unmarshal(raw, &mapped); err != nil {
			return nil, fmt.Errorf("category map: %w", err)
		}
		if mapped.SchemaVersion != "" {
			c.SchemaVersion = mapped.SchemaVersion
		}
		c.SidebarCategories = mapped.SidebarCategories
		c.ExclusiveGroups = mapped.MutuallyExclusiveGroups
		c.MapPresets = mapped.Presets
		for src, dst := range mapped.CategoryMap {
			sidebarCategoryMap[src] = dst
		}
	}
	if raw, err := catalogFS.ReadFile("catalogs/tweaks-catalog.json"); err == nil {
		var unified UnifiedCatalog
		if err := json.Unmarshal(raw, &unified); err != nil {
			return nil, fmt.Errorf("unified catalog: %w", err)
		}
		if unified.SchemaVersion != "" {
			c.SchemaVersion = unified.SchemaVersion
		}
		c.Subcategories = unified.Categories
		if len(unified.UICategories) > 0 {
			c.SidebarCategories = nil
			for _, id := range specCategories {
				if meta, ok := unified.UICategories[id]; ok {
					c.SidebarCategories = append(c.SidebarCategories, SidebarCategory{
						ID:   id,
						Icon: meta.Icon,
						Name: Localized{EN: meta.EN, RU: meta.RU},
					})
				}
			}
		}
		for src, dst := range unified.CategoryMap {
			sidebarCategoryMap[src] = dst
		}
		if len(unified.MutuallyExclusiveGroups) > 0 {
			c.ExclusiveGroups = unified.MutuallyExclusiveGroups
		}
		for id, preset := range unified.Presets {
			c.MapPresets[id] = MapPreset{
				ID:          id,
				Name:        preset.Name,
				Description: preset.Description,
				Tweaks:      map[string][]string{},
			}
		}
	}
	for _, osName := range []string{"windows", "linux", "macos"} {
		raw, err := catalogFS.ReadFile("catalogs/" + osName + ".json")
		if err != nil {
			return nil, err
		}
		tweaks, err := parseCatalogBytes(osName, raw)
		if err != nil {
			return nil, fmt.Errorf("%s catalog: %w", osName, err)
		}
		for _, tw := range tweaks {
			if _, exists := c.ByID[tw.ID]; exists {
				return nil, fmt.Errorf("duplicate tweak id %s", tw.ID)
			}
			c.ByID[tw.ID] = tw
		}
		c.ByOS[osName] = tweaks
	}
	raw, err := catalogFS.ReadFile("catalogs/presets.json")
	if err != nil {
		return nil, err
	}
	if err := json.Unmarshal(raw, &c.Presets); err != nil {
		return nil, err
	}
	return c, nil
}

func riskRank(risk string) int {
	switch risk {
	case "safe":
		return 1
	case "advanced":
		return 2
	case "expert", "experimental":
		return 3
	default:
		return 1
	}
}

func (c *Catalogs) Filter(osName, query, risk, category, subcategory, applied string, appliedIDs map[string]bool) []Tweak {
	src := c.ByOS[osName]
	q := strings.ToLower(strings.TrimSpace(query))
	out := make([]Tweak, 0, len(src))
	for _, tw := range src {
		if risk != "" {
			if risk == "expert" {
				if tw.Risk != "expert" && tw.Risk != "experimental" {
					continue
				}
			} else if tw.Risk != risk {
				continue
			}
		}
		if category != "" && tw.Category != category {
			continue
		}
		if subcategory != "" && tw.Subcategory != subcategory {
			continue
		}
		if applied == "applied" && !appliedIDs[tw.ID] {
			continue
		}
		if applied == "not_applied" && appliedIDs[tw.ID] {
			continue
		}
		if applied == "reboot" && !tw.RequiresRestart.Needed {
			continue
		}
		if q != "" {
			sub := c.Subcategories[tw.Subcategory]
			parts := []string{
				tw.ID, tw.Category, tw.Subcategory, tw.Risk,
				tw.Title.EN, tw.Title.RU, tw.Name.EN, tw.Name.RU,
				tw.Description.EN, tw.Description.RU,
				tw.Details.EN, tw.Details.RU,
				tw.Apply.Command, tw.Restore.Command, tw.Check.Command,
				tw.RequiresRestart.Target, tw.StatusExpected,
				sub.EN, sub.RU,
			}
			parts = append(parts, tw.Tags...)
			parts = append(parts, tw.AppliesTo...)
			for _, op := range tw.Operations {
				parts = append(parts, op.Kind, op.Target, op.Before, op.After, op.Apply, op.Restore)
			}
			blob := strings.ToLower(strings.Join(parts, " "))
			if !strings.Contains(blob, q) {
				continue
			}
		}
		out = append(out, tw)
	}
	return out
}

func (c *Catalogs) PresetIDs(osName, presetName string) []string {
	if presetName == "developer" {
		presetName = "dev"
	}
	var tagged []string
	for _, tw := range c.ByOS[osName] {
		for _, p := range tw.Presets {
			if p == presetName || (presetName == "dev" && p == "developer") {
				tagged = append(tagged, tw.ID)
				break
			}
		}
	}
	if len(tagged) > 0 {
		return tagged
	}
	if mapped, ok := c.MapPresets[presetName]; ok && len(mapped.Tweaks[osName]) > 0 {
		ids := mapped.Tweaks[osName]
		out := make([]string, 0, len(ids))
		for _, id := range ids {
			if _, exists := c.ByID[id]; exists {
				out = append(out, id)
			}
		}
		return out
	}
	preset, ok := c.Presets[presetName]
	if !ok {
		return nil
	}
	max := riskRank(preset.RiskMax)
	if preset.RiskMax == "" {
		max = 1
	}
	catOK := map[string]bool{}
	for _, cat := range preset.Categories {
		catOK[cat] = true
	}
	var ids []string
	for _, tw := range c.ByOS[osName] {
		if riskRank(tw.Risk) > max {
			continue
		}
		if len(catOK) > 0 && !catOK[tw.Category] {
			continue
		}
		if tw.Category == "cleanup" && presetName != "minimal" {
			continue
		}
		ids = append(ids, tw.ID)
	}
	return ids
}
