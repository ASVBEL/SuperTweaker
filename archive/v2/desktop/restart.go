package main

import "strings"

func restartCommand(target string) (Command, bool) {
	switch target {
	case "explorer":
		return Command{Shell: "cmd", Command: `taskkill /f /im explorer.exe & start explorer.exe`}, true
	case "dock":
		return Command{Shell: "bash", Command: "killall Dock"}, true
	case "finder":
		return Command{Shell: "bash", Command: "killall Finder"}, true
	case "systemuiserver":
		return Command{Shell: "bash", Command: "killall SystemUIServer"}, true
	case "logoff":
		return Command{Shell: "bash", Command: "echo logoff requires confirmation"}, true
	case "reboot":
		return Command{Shell: "bash", Command: "echo reboot requires confirmation"}, true
	default:
		return Command{}, false
	}
}

func collectRestartTargets(tweaks []Tweak) []string {
	seen := map[string]bool{}
	var out []string
	for _, tw := range tweaks {
		target := tw.RequiresRestart.Target
		if !tw.RequiresRestart.Needed || target == "" || target == "none" {
			continue
		}
		if seen[target] {
			continue
		}
		seen[target] = true
		out = append(out, target)
	}
	return out
}

func needsConfirmRestart(target string) bool {
	return target == "logoff" || target == "reboot"
}

func restartAllowedOnHost(target, hostOS string) bool {
	switch target {
	case "explorer":
		return hostOS == "windows"
	case "dock", "finder", "systemuiserver":
		return hostOS == "macos"
	case "logoff", "reboot":
		return true
	default:
		return strings.TrimSpace(target) != ""
	}
}
