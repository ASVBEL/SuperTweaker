package main

import (
	"bufio"
	"os"
	"os/exec"
	"runtime"
	"strings"
)

type SysInfo struct {
	OS          string            `json:"os"`
	GOOS        string            `json:"goos"`
	Arch        string            `json:"arch"`
	Hostname    string            `json:"hostname"`
	CPUs        int               `json:"cpus"`
	GoVersion   string            `json:"go_version"`
	Details     map[string]string `json:"details"`
	TweakCounts map[string]int    `json:"tweak_counts"`
	AdminHint   string            `json:"admin_hint"`
}

func CollectSysInfo(catalog *Catalogs) SysInfo {
	host, _ := os.Hostname()
	info := SysInfo{
		OS:        detectOS(),
		GOOS:      runtime.GOOS,
		Arch:      runtime.GOARCH,
		Hostname:  host,
		CPUs:      runtime.NumCPU(),
		GoVersion: runtime.Version(),
		Details:   map[string]string{},
		TweakCounts: map[string]int{
			"windows": len(catalog.ByOS["windows"]),
			"linux":   len(catalog.ByOS["linux"]),
			"macos":   len(catalog.ByOS["macos"]),
		},
	}
	if runtime.GOOS == "linux" {
		if raw, err := os.ReadFile("/etc/os-release"); err == nil {
			sc := bufio.NewScanner(strings.NewReader(string(raw)))
			for sc.Scan() {
				line := sc.Text()
				if strings.HasPrefix(line, "PRETTY_NAME=") {
					info.Details["os_release"] = strings.Trim(strings.TrimPrefix(line, "PRETTY_NAME="), `"`)
				}
			}
		}
		if raw, err := os.ReadFile("/proc/meminfo"); err == nil {
			sc := bufio.NewScanner(strings.NewReader(string(raw)))
			for sc.Scan() {
				if strings.HasPrefix(sc.Text(), "MemTotal:") {
					info.Details["memory"] = strings.TrimSpace(strings.TrimPrefix(sc.Text(), "MemTotal:"))
					break
				}
			}
		}
		if out, err := exec.Command("uname", "-r").Output(); err == nil {
			info.Details["kernel"] = strings.TrimSpace(string(out))
		}
	}
	if runtime.GOOS == "darwin" {
		if out, err := exec.Command("sw_vers", "-productVersion").Output(); err == nil {
			info.Details["macos"] = strings.TrimSpace(string(out))
		}
	}
	if runtime.GOOS == "windows" {
		info.Details["windows"] = os.Getenv("OS")
	}
	if os.Geteuid() == 0 {
		info.AdminHint = "running as root/admin"
	} else {
		info.AdminHint = "running as a normal user; admin tweaks may prompt or fail without elevation"
	}
	return info
}
