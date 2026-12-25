package main

import (
	"os/exec"
	"regexp"
	"strings"
)

var toolToken = regexp.MustCompile(`\b(kwriteconfig6|kwriteconfig5|gsettings|dconf|ufw|systemctl|sysctl|defaults|killall|journalctl|apt-get|brew|csrutil|powercfg)\b`)

func lookPath(name string) bool {
	_, err := exec.LookPath(name)
	return err == nil
}

func missingTools(tw Tweak) string {
	blob := tw.Apply.Command + "\n" + tw.Restore.Command + "\n" + tw.Check.Command
	needed := map[string]bool{}
	for _, match := range toolToken.FindAllString(blob, -1) {
		needed[match] = true
	}
	if needed["kwriteconfig6"] || needed["kwriteconfig5"] {
		if !lookPath("kwriteconfig6") && !lookPath("kwriteconfig5") {
			return "kwriteconfig6/5"
		}
		delete(needed, "kwriteconfig6")
		delete(needed, "kwriteconfig5")
	}
	for tool := range needed {
		if !lookPath(tool) {
			return tool
		}
	}
	return ""
}

func annotateCompatibility(osName, hostOS string, mock bool, tweaks []Tweak) []Tweak {
	out := make([]Tweak, len(tweaks))
	copy(out, tweaks)
	if mock || osName != hostOS {
		return out
	}
	for i := range out {
		if reason := missingTools(out[i]); reason != "" {
			out[i].Compatible = false
			out[i].NAReason = reason
		}
	}
	return out
}

func commandMentions(cmd, tool string) bool {
	return strings.Contains(cmd, tool)
}
