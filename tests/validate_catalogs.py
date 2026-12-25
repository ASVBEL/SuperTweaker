#!/usr/bin/env python3
"""Validate SuperTweaker v3 catalogs against schema, counts, and audit rules."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"

REQUIRED = [
    "id",
    "category",
    "title",
    "description",
    "risk",
    "reversible",
    "requires_restart",
    "check",
    "apply",
    "undo",
    "tags",
]
RISKS = {"safe", "advanced", "experimental"}
PRESET_IDS = {"quick", "video", "gaming", "streaming", "audio", "dev", "privacy", "battery", "clean"}
REDLINE_SNIPPETS = [
    "EnableLUA",
    "SmartScreenEnabled",
    "EnableVirtualizationBasedSecurity",
    "AutomaticManagedPagefile",
    "UsoClient.exe",
    "spctl --master-disable",
    "csrutil disable",
    "setenforce 0",
    "kernel.split_lock_detect",
    "/etc/launchd.conf",
    "SystemResponsiveness\" /t REG_DWORD /d 0",
    "SystemResponsiveness /t REG_DWORD /d 0",
    "AllowTelemetry\" /t REG_DWORD /d 0",
    "AllowTelemetry /t REG_DWORD /d 0",
]
CRITICAL_UWP = [
    "Microsoft.WindowsStore",
    "Microsoft.DesktopAppInstaller",
    "Microsoft.SecHealthUI",
    "Microsoft.WindowsTerminal",
    "Microsoft.AAD.BrokerPlugin",
    "Microsoft.AccountsControl",
    "Microsoft.VCLibs",
    "Microsoft.UI.Xaml",
]


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def load(name: str):
    return json.loads((CATALOG / name).read_text(encoding="utf-8"))


def main() -> int:
    errors: list[str] = []
    catalogs = {os_name: load(f"{os_name}.json") for os_name in ("windows", "linux", "macos")}
    presets = load("presets.json")

    if set(presets) < PRESET_IDS:
        fail(errors, f"missing presets: {sorted(PRESET_IDS - set(presets))}")

    for os_name, items in catalogs.items():
        if len(items) < 305:
            fail(errors, f"{os_name}: {len(items)} tweaks, need >= 305")
        ids = [t["id"] for t in items]
        if len(ids) != len(set(ids)):
            fail(errors, f"{os_name}: duplicate ids")
        applies = [t["apply"] for t in items]
        if len(applies) != len(set(applies)):
            fail(errors, f"{os_name}: duplicate apply commands")
        by_id = {t["id"]: t for t in items}
        for item in items:
            for field in REQUIRED:
                if field not in item:
                    fail(errors, f"{item.get('id')}: missing {field}")
            if item.get("risk") not in RISKS:
                fail(errors, f"{item['id']}: bad risk {item.get('risk')}")
            for lang in ("ru", "en"):
                if not item.get("title", {}).get(lang) or not item.get("description", {}).get(lang):
                    fail(errors, f"{item['id']}: missing {lang} title/description")
            if item.get("reversible") and not item.get("undo") and item.get("control") != "info":
                fail(errors, f"{item['id']}: reversible without undo")
            blob = " ".join(
                str(item.get(k, "")) for k in ("id", "apply", "undo", "check", "restore")
            )
            for snippet in REDLINE_SNIPPETS:
                if snippet in blob:
                    fail(errors, f"{item['id']}: red-line snippet {snippet}")
            if item["id"].startswith("win_uwp_remove_"):
                if "Remove-AppxProvisionedPackage" not in item["apply"]:
                    fail(errors, f"{item['id']}: missing Remove-AppxProvisionedPackage")
                if item.get("reversible"):
                    fail(errors, f"{item['id']}: UWP removal must be irreversible")
                if item.get("risk") == "safe":
                    fail(errors, f"{item['id']}: UWP removal cannot be safe")
                for denied in CRITICAL_UWP:
                    if denied.lower() in item["apply"].lower():
                        fail(errors, f"{item['id']}: deny-listed package {denied}")

        if os_name == "windows":
            gpu = by_id.get("win_gaming_gpu_priority_high")
            if not gpu or "/d 8" not in gpu["apply"]:
                fail(errors, "GPU Priority apply must use 8")
            if gpu and "/d 2" in gpu.get("undo", ""):
                fail(errors, "GPU Priority undo must not restore 2")
            tel = by_id.get("win_privacy_telemetry_security_only")
            if not tel or "/d 1" not in tel["apply"]:
                fail(errors, "AllowTelemetry must apply 1 on Home/Pro")
            for tid in ("win_perf_disable_ntfs_last_access", "win_perf_disable_8dot3_names"):
                tweak = by_id.get(tid)
                if not tweak or tweak.get("undo") != "supertweaker-baseline-restore":
                    fail(errors, f"{tid}: undo must restore baseline, not hardcode 2")
            for tid in ("win_power_usb_selective_suspend_off", "win_power_pci_aspm_off"):
                tweak = by_id.get(tid)
                if not tweak or "setdcvalueindex" not in tweak["apply"]:
                    fail(errors, f"{tid}: must set AC and DC")
                if tweak and tweak.get("undo") != "supertweaker-baseline-restore":
                    fail(errors, f"{tid}: undo must restore AC/DC baseline")
            sr = by_id.get("win_gaming_system_responsiveness_10")
            if not sr or "/d 10" not in sr["apply"]:
                fail(errors, "SystemResponsiveness must be 10")
            term = by_id.get("win_terminal_default")
            if not term or "{2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}" not in term["apply"]:
                fail(errors, "DelegationConsole GUID missing")
            if not term or "{E12CFF52-A866-4C77-9A90-F570A7AA2C6B}" not in term["apply"]:
                fail(errors, "DelegationTerminal GUID missing")
            for tid in ("win_gpu_tdr_delay", "win_gpu_tdr_ddi_delay"):
                tweak = by_id.get(tid)
                if not tweak or tweak.get("risk") != "experimental":
                    fail(errors, f"{tid}: must be experimental")

        if os_name == "linux":
            nvme = by_id.get("linux_fs_io_scheduler_none_nvme")
            if not nvme or 'nvme[0-9]*n[0-9]*' not in nvme["apply"]:
                fail(errors, "NVMe udev regex must match nvme0n10+")
            mapped = by_id.get("linux_sysctl_max_map_count_gaming")
            if not mapped or "2147483642" not in mapped["apply"]:
                fail(errors, "vm.max_map_count must be 2147483642")
            split = by_id.get("linux_split_lock_mitigate_off")
            if not split or "kernel.split_lock_mitigate" not in split["apply"]:
                fail(errors, "split lock tweak must use kernel.split_lock_mitigate")

        if os_name == "macos":
            daemon = by_id.get("mac_maxfiles_launchdaemon")
            if not daemon or "LaunchDaemons" not in daemon["apply"] or "kern.maxfiles" not in daemon["apply"]:
                fail(errors, "macOS maxfiles must use LaunchDaemon + kern.maxfiles")
            if any("launchd.conf" in t.get("apply", "") for t in items):
                fail(errors, "macOS catalog must not use /etc/launchd.conf")

        for preset_id, preset in presets.items():
            for tid in preset.get("tweaks", {}).get(os_name, []):
                tweak = by_id.get(tid)
                if not tweak:
                    fail(errors, f"preset {preset_id}/{os_name}: missing {tid}")
                    continue
                if tweak.get("risk") == "experimental":
                    fail(errors, f"preset {preset_id}/{os_name}: experimental {tid}")

    if errors:
        print("FAIL")
        for err in errors:
            print(" -", err)
        return 1
    print(
        "OK",
        {name: len(items) for name, items in catalogs.items()},
        "total",
        sum(len(v) for v in catalogs.values()),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
