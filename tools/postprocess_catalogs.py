#!/usr/bin/env python3
"""Apply Cloudy audit fixes and schema aliases to generated v3 catalogs."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"

REDLINE_IDS = {
    "win_uac_disable",
    "win_smartscreen_disable",
    "win_vbs_disable",
    "win_hvci_disable",
    "win_pagefile_disable",
    "win_wu_disable_fully",
    "win_svc_disable_waasmedic",
    "win_svc_disable_usosvc",
    "win_svc_disable_wuauserv",
    "win_edge_remove",
    "win_mmcss_system_responsiveness_0",
    "win_privacy_disable_telemetry_max",
    "mac_gatekeeper_enable",  # undo would disable Gatekeeper
    "linux_security_kernel_lockdown_integrity",
}

EXPERIMENTAL_IDS = {
    "win_gpu_tdr_delay",
    "win_gpu_tdr_ddi_delay",
    "win_dwm_overlay_test_mode",
    "win_bcd_hide_boot_logo",
    "win_bcd_hide_boot_animation",
    "win_bcd_legacy_boot_menu",
    "win_bcd_advanced_options",
    "mac_sec_disable_quarantine_dialog",
    "linux_threadirqs",
}

CRITICAL_UWP = {
    "Microsoft.WindowsStore",
    "Microsoft.DesktopAppInstaller",
    "Microsoft.SecHealthUI",
    "Microsoft.WindowsTerminal",
    "Microsoft.AAD.BrokerPlugin",
    "Microsoft.AccountsControl",
}


def load(name: str) -> list[dict]:
    return json.loads((CATALOG / f"{name}.json").read_text(encoding="utf-8"))


def save(name: str, items: list[dict]) -> None:
    (CATALOG / f"{name}.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def alias_fields(item: dict) -> dict:
    risk = item.get("risk") or "safe"
    if risk == "moderate":
        item["risk"] = "advanced"
    elif risk == "dangerous":
        item["risk"] = "experimental"
        item["manual_only"] = True
    item["name"] = item["title"]
    item["restore"] = item.get("undo") or ""
    item["status"] = item.get("check") or ""
    item["status_expected"] = item.get("check_applied")
    item["control_type"] = item.get("control") or ("action" if not item.get("reversible") else "toggle")
    if item["control_type"] == "info":
        item["control"] = "info"
    item.setdefault("conflicts_with", [])
    item.setdefault("presets", [])
    item.setdefault("applies_to", [])
    return item


def rewrite_uwp(item: dict) -> dict:
    apply = item.get("apply") or ""
    if "Remove-AppxPackage" not in apply:
        return item
    name = None
    for token in ("-Name '", '-Name "', "-Name "):
        if token in apply:
            rest = apply.split(token, 1)[1]
            quote = token[-1] if token[-1] in "'\"" else " "
            name = rest.split(quote, 1)[0] if quote != " " else rest.split()[0]
            break
    if not name:
        # Wildcard forms such as *Microsoft.BingNews*
        if "*" in apply:
            chunk = apply.split("*", 2)
            if len(chunk) >= 2:
                name = chunk[1].strip("*")
    if not name:
        return item
    for denied in CRITICAL_UWP:
        if denied.lower() in name.lower() or denied.lower() in item["id"].lower():
            item["_drop"] = True
            return item
    item["apply"] = (
        "powershell -NoProfile -Command \""
        f"Get-AppxPackage -AllUsers -Name '{name}' | Remove-AppxPackage -AllUsers; "
        "Get-AppxProvisionedPackage -Online | "
        f"Where-Object {{ $_.DisplayName -eq '{name}' }} | "
        "Remove-AppxProvisionedPackage -Online\""
    )
    item["reversible"] = False
    item["undo"] = ""
    item["restore"] = ""
    item["risk"] = "advanced" if item.get("risk") in {None, "safe", "moderate"} else item.get("risk")
    if item["risk"] not in {"advanced", "experimental"}:
        item["risk"] = "advanced"
    item["control"] = "action"
    item["control_type"] = "action"
    item["requires_admin"] = True
    return item


def fix_windows(items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        tid = item["id"]
        if tid in REDLINE_IDS:
            continue
        if "SystemResponsiveness" in (item.get("apply") or "") and "/d 0" in (item.get("apply") or ""):
            continue
        if tid == "win_gaming_gpu_priority_high":
            item["undo"] = (
                'reg add "HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile\\Tasks\\Games" '
                '/v "GPU Priority" /t REG_DWORD /d 8 /f'
            )
            item["description"]["ru"] = (
                "Ставит GPU Priority=8 для MMCSS Games. Значение 8 — документированный default; "
                "откат восстанавливает baseline, а не число 2."
            )
            item["description"]["en"] = (
                "Sets MMCSS Games GPU Priority to 8. 8 is the documented default; "
                "undo restores the baseline instead of writing 2."
            )
        if tid == "win_privacy_telemetry_security_only":
            item["apply"] = item["apply"].replace("/d 0", "/d 1")
            item["check_applied"] = "0x1"
            item["description"]["ru"] = (
                "Ставит AllowTelemetry=1 (Required). Значение 0 поддерживается только на Enterprise/Education/LTSC."
            )
            item["description"]["en"] = (
                "Sets AllowTelemetry=1 (Required). Value 0 is only supported on Enterprise/Education/LTSC."
            )
        if "AllowTelemetry" in (item.get("apply") or "") and "/d 0" in (item.get("apply") or ""):
            continue
        if tid == "win_perf_disable_ntfs_last_access":
            item["apply"] = "fsutil behavior set disablelastaccess 1"
            item["undo"] = "supertweaker-baseline-restore"
            item["check"] = "fsutil behavior query disablelastaccess"
            item["description"]["ru"] += " Откат в движке берёт исходное значение 0..3 из baseline, а не жёстко пишет 2."
            item["description"]["en"] += " Engine undo restores the original 0..3 value from baseline instead of hardcoding 2."
        if tid == "win_perf_disable_8dot3_names":
            item["apply"] = "fsutil behavior set disable8dot3 1"
            item["undo"] = "supertweaker-baseline-restore"
            item["check"] = "fsutil behavior query disable8dot3"
            item["description"]["ru"] = (item["description"].get("ru") or "") + " Откат восстанавливает исходное значение 0..3 из baseline."
            item["description"]["en"] = (item["description"].get("en") or "") + " Undo restores the original 0..3 value from baseline."
        if tid == "win_power_usb_selective_suspend_off":
            item["apply"] = (
                "powercfg /setacvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0 && "
                "powercfg /setdcvalueindex SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0 && "
                "powercfg /setactive SCHEME_CURRENT"
            )
            item["undo"] = "supertweaker-baseline-restore"
            item["description"]["ru"] += " Движок сохраняет AC и DC индексы активной схемы и GUID схемы в baseline и восстанавливает их при откате."
            item["description"]["en"] += " The engine stores AC and DC indexes of the active scheme and the scheme GUID in baseline and restores them on undo."
        if tid == "win_power_pci_aspm_off":
            item["apply"] = (
                "powercfg /setacvalueindex SCHEME_CURRENT 501a4d13-42af-4429-9fd1-a8218c268e20 ee12f906-d277-404b-b6da-e5fa1a576df5 0 && "
                "powercfg /setdcvalueindex SCHEME_CURRENT 501a4d13-42af-4429-9fd1-a8218c268e20 ee12f906-d277-404b-b6da-e5fa1a576df5 0 && "
                "powercfg /setactive SCHEME_CURRENT"
            )
            item["undo"] = "supertweaker-baseline-restore"
            item["description"]["ru"] += " Движок сохраняет AC и DC индексы активной схемы и GUID схемы в baseline и восстанавливает их при откате."
            item["description"]["en"] += " The engine stores AC and DC indexes of the active scheme and the scheme GUID in baseline and restores them on undo."
        if tid == "win_gaming_system_responsiveness_10":
            item["apply"] = (
                r'reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile" '
                r'/v SystemResponsiveness /t REG_DWORD /d 10 /f'
            )
            item["description"]["ru"] = (
                "SystemResponsiveness=10. Значения ниже 10 по документации MMCSS приводятся к 20, поэтому 0 не используется."
            )
            item["description"]["en"] = (
                "SystemResponsiveness=10. MMCSS clamps values below 10 to 20, so 0 is not used."
            )
        if tid in EXPERIMENTAL_IDS or tid.startswith("win_bcd_"):
            item["risk"] = "experimental"
            item["manual_only"] = True
        if tid.startswith("win_uwp_remove_") or "Remove-AppxPackage" in (item.get("apply") or ""):
            item = rewrite_uwp(item)
            if item.get("_drop"):
                continue
        out.append(alias_fields(item))

    extras = [
        {
            "id": "win_terminal_default",
            "category": "developer",
            "ui_category": "tools",
            "title": {"ru": "Windows Terminal как консоль по умолчанию", "en": "Windows Terminal as the default console"},
            "description": {
                "ru": "DelegationConsole={2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}, DelegationTerminal={E12CFF52-A866-4C77-9A90-F570A7AA2C6B}. GUID различаются; общий {B23D10C0-...} относится к legacy Console Host.",
                "en": "DelegationConsole={2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}, DelegationTerminal={E12CFF52-A866-4C77-9A90-F570A7AA2C6B}. The GUIDs differ; {B23D10C0-...} is the legacy Console Host.",
            },
            "risk": "safe",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": False,
            "check": r'reg query "HKCU\Console\%%Startup" /v DelegationConsole',
            "apply": (
                r'reg add "HKCU\Console\%%Startup" /v DelegationConsole /t REG_SZ /d "{2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}" /f & '
                r'reg add "HKCU\Console\%%Startup" /v DelegationTerminal /t REG_SZ /d "{E12CFF52-A866-4C77-9A90-F570A7AA2C6B}" /f'
            ),
            "undo": r'reg delete "HKCU\Console\%%Startup" /v DelegationConsole /f & reg delete "HKCU\Console\%%Startup" /v DelegationTerminal /f',
            "tags": ["developer", "terminal"],
        },
        {
            "id": "win_mm_disable_paging_executive",
            "category": "performance",
            "ui_category": "system",
            "title": {"ru": "Не выгружать код ядра в файл подкачки", "en": "Keep kernel code out of the page file"},
            "description": {
                "ru": "DisablePagingExecutive=1. Имеет смысл при достаточном объёме RAM.",
                "en": "DisablePagingExecutive=1. Useful when RAM is plentiful.",
            },
            "risk": "advanced",
            "reversible": True,
            "requires_restart": "reboot",
            "requires_admin": True,
            "check": r'reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v DisablePagingExecutive',
            "apply": r'reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v DisablePagingExecutive /t REG_DWORD /d 1 /f',
            "undo": r'reg add "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v DisablePagingExecutive /t REG_DWORD /d 0 /f',
            "tags": ["video", "audio", "memory"],
        },
        {
            "id": "win_qos_dscp_obs",
            "category": "network",
            "ui_category": "network",
            "title": {"ru": "QoS DSCP 46 для obs64.exe", "en": "QoS DSCP 46 for obs64.exe"},
            "description": {
                "ru": "Создаёт политику SuperTweaker-OBS. Имеет смысл, только если сеть учитывает DSCP.",
                "en": "Creates the SuperTweaker-OBS policy. Useful only if the network honors DSCP.",
            },
            "risk": "advanced",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": True,
            "check": 'powershell -NoProfile -Command "Get-NetQosPolicy -Name SuperTweaker-OBS -ErrorAction SilentlyContinue | Format-List"',
            "apply": 'powershell -NoProfile -Command "New-NetQosPolicy -Name SuperTweaker-OBS -AppPathNameMatchCondition obs64.exe -DSCPAction 46 -NetworkProfile All"',
            "undo": 'powershell -NoProfile -Command "Remove-NetQosPolicy -Name SuperTweaker-OBS -Confirm:$false"',
            "tags": ["streaming", "qos"],
        },
        {
            "id": "win_sounds_scheme_none",
            "category": "audio",
            "ui_category": "gaming",
            "title": {"ru": "Звуковая схема «Без звука»", "en": "Sound scheme: No Sounds"},
            "description": {
                "ru": "Ставит HKCU\\AppEvents\\Schemes по умолчанию в .None.",
                "en": "Sets the default HKCU\\AppEvents\\Schemes value to .None.",
            },
            "risk": "safe",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": False,
            "check": r'reg query "HKCU\AppEvents\Schemes" /ve',
            "apply": r'reg add "HKCU\AppEvents\Schemes" /ve /t REG_SZ /d ".None" /f',
            "undo": r'reg add "HKCU\AppEvents\Schemes" /ve /t REG_SZ /d ".Default" /f',
            "tags": ["audio", "streaming"],
        },
        {
            "id": "win_audiodg_priority_note",
            "category": "audio",
            "ui_category": "gaming",
            "title": {"ru": "Не менять приоритет audiodg.exe автоматически", "en": "Do not change audiodg.exe priority automatically"},
            "description": {
                "ru": "Информационная карточка: ручная смена приоритета audiodg.exe не гарантирует выигрыш и может дать щелчки.",
                "en": "Info card: manually changing audiodg.exe priority is not guaranteed to help and can cause clicks.",
            },
            "risk": "safe",
            "reversible": False,
            "requires_restart": "none",
            "requires_admin": False,
            "check": 'tasklist /FI "IMAGENAME eq audiodg.exe"',
            "apply": 'tasklist /FI "IMAGENAME eq audiodg.exe"',
            "undo": "",
            "tags": ["audio", "info"],
            "control": "info",
            "control_type": "info",
        },
        {
            "id": "win_audio_enhancements_exclusive",
            "category": "audio",
            "ui_category": "gaming",
            "title": {"ru": "Открыть классические свойства звука", "en": "Open classic sound properties"},
            "description": {
                "ru": "Открывает mmsys.cpl, чтобы вручную проверить улучшения звука и монопольный режим. Реестр MMDevices напрямую не пишется.",
                "en": "Opens mmsys.cpl so enhancements and exclusive mode can be reviewed. MMDevices registry is not written directly.",
            },
            "risk": "safe",
            "reversible": False,
            "requires_restart": "none",
            "requires_admin": False,
            "check": "cmd /c echo mmsys",
            "apply": "control mmsys.cpl",
            "undo": "",
            "tags": ["audio", "info"],
            "control": "info",
            "control_type": "info",
        },
        {
            "id": "win_hosts_telemetry_block",
            "category": "privacy",
            "ui_category": "privacy",
            "title": {"ru": "Блок телеметрии в hosts (только маркер SuperTweaker)", "en": "Telemetry block in hosts (SuperTweaker markers only)"},
            "description": {
                "ru": "Добавляет только блок между маркерами SuperTweaker v3. Пользовательские строки, включая microsoft.com, не удаляются.",
                "en": "Adds only the SuperTweaker v3 marker block. User lines, including microsoft.com entries, are never deleted.",
            },
            "risk": "advanced",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": True,
            "check": r'findstr /C:"SuperTweaker v3 START" %SystemRoot%\System32\drivers\etc\hosts',
            "apply": "supertweaker-hosts-apply",
            "undo": "supertweaker-hosts-undo",
            "tags": ["privacy", "hosts"],
        },
    ]
    existing = {i["id"] for i in out}
    applies = {i["apply"] for i in out}
    for extra in extras:
        extra = alias_fields(extra)
        if extra["id"] not in existing and extra["apply"] not in applies:
            out.append(extra)
    return out


def fix_linux(items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        tid = item["id"]
        if tid in REDLINE_IDS:
            continue
        if tid == "linux_sysctl_max_map_count_gaming2":
            item["undo"] = "rm -f /etc/sysctl.d/99-supertweaker-linux_sysctl_max_map_count_gaming2.conf && sysctl --system"
        if tid in {"linux_sysctl_max_map_count_gaming", "linux_sysctl_max_map_count_gaming2"}:
            item["apply"] = item["apply"].replace("1048576", "2147483642").replace("2147483642", "2147483642")
            if "2147483642" not in item["apply"]:
                item["apply"] = (
                    "printf '%s\\n' 'vm.max_map_count = 2147483642' > /etc/sysctl.d/99-supertweaker-max-map-count.conf "
                    "&& sysctl -w vm.max_map_count=2147483642"
                )
            item["check_applied"] = "2147483642"
            item["description"]["en"] = "Sets vm.max_map_count to 2147483642, the SteamOS/Fedora recommended value for Proton."
            item["description"]["ru"] = "Ставит vm.max_map_count=2147483642 — значение, рекомендуемое SteamOS/Fedora для Proton."
        if tid == "linux_io_scheduler_none_all_nvme":
            item["apply"] = (
                "for d in /sys/block/nvme*n*/queue/scheduler; do "
                "[ -e \"$d\" ] && echo none > \"$d\"; done"
            )
            item["undo"] = "supertweaker-baseline-restore"
            item["description"]["en"] = "Sets the I/O scheduler to none for every NVMe namespace, including nvme0n10 and similar names."
            item["description"]["ru"] = "Ставит планировщик none для всех NVMe namespace, включая nvme0n10 и похожие имена."
        if tid == "linux_fs_io_scheduler_none_nvme":
            item["apply"] = (
                "printf '%s\\n' 'ACTION==\"add|change\", KERNEL==\"nvme[0-9]*n[0-9]*\", ATTR{queue/scheduler}=\"none\"' "
                "> /etc/udev/rules.d/99-supertweaker-iosched.rules && udevadm control --reload && udevadm trigger"
            )
            item["undo"] = "rm -f /etc/udev/rules.d/99-supertweaker-iosched.rules && udevadm control --reload"
            item["description"]["en"] = "udev rule KERNEL==\"nvme[0-9]*n[0-9]*\" matches nvme0n10 and similar names."
            item["description"]["ru"] = "Правило udev KERNEL==\"nvme[0-9]*n[0-9]*\" покрывает nvme0n10 и похожие имена."
        if tid == "linux_gaming_split_lock_off":
            item["id"] = "linux_split_lock_mitigate_off"
            item["apply"] = (
                "printf '%s\\n' 'kernel.split_lock_mitigate = 0' > /etc/sysctl.d/99-supertweaker-splitlock.conf "
                "&& sysctl -w kernel.split_lock_mitigate=0"
            )
            item["undo"] = "rm -f /etc/sysctl.d/99-supertweaker-splitlock.conf && sysctl -w kernel.split_lock_mitigate=1"
            item["check"] = "sysctl -n kernel.split_lock_mitigate"
            item["risk"] = "advanced"
            item["manual_only"] = True
        if tid == "linux_mount_noatime_root_hint":
            item["control"] = "info"
            item["control_type"] = "info"
            item["apply"] = "findmnt -no OPTIONS /"
            item["undo"] = ""
            item["reversible"] = False
            item["description"]["ru"] = "Только показывает текущие опции монтирования /. SuperTweaker не правит /etc/fstab автоматически."
            item["description"]["en"] = "Only shows current / mount options. SuperTweaker does not edit /etc/fstab automatically."
        if tid in EXPERIMENTAL_IDS:
            item["risk"] = "experimental"
            item["manual_only"] = True
        out.append(alias_fields(item))

    extras = [
        {
            "id": "linux_ntsync_access",
            "category": "gaming",
            "ui_category": "gaming",
            "title": {"ru": "Доступ пользователя к /dev/ntsync", "en": "User access to /dev/ntsync"},
            "description": {
                "ru": "udev-правило KERNEL==\"ntsync\", MODE=\"0666\". Если устройства нет, твик N/A.",
                "en": "udev rule KERNEL==\"ntsync\", MODE=\"0666\". If the device is missing, the tweak is N/A.",
            },
            "risk": "safe",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": True,
            "check": "ls -l /dev/ntsync",
            "apply": "printf '%s\\n' 'KERNEL==\"ntsync\", MODE=\"0666\"' > /etc/udev/rules.d/99-supertweaker-ntsync.rules && udevadm control --reload && udevadm trigger",
            "undo": "rm -f /etc/udev/rules.d/99-supertweaker-ntsync.rules && udevadm control --reload",
            "tags": ["gaming", "ntsync"],
        },
        {
            "id": "linux_rtc_hpet_audio",
            "category": "audio",
            "ui_category": "gaming",
            "title": {"ru": "Доступ группы audio к rtc0 и hpet", "en": "audio group access to rtc0 and hpet"},
            "description": {
                "ru": "Нужно старым конфигурациям JACK.",
                "en": "Needed by older JACK setups.",
            },
            "risk": "advanced",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": True,
            "check": "ls -l /dev/rtc0 /dev/hpet",
            "apply": "printf '%s\\n' 'KERNEL==\"rtc0\", GROUP=\"audio\", MODE=\"0660\"' 'KERNEL==\"hpet\", GROUP=\"audio\", MODE=\"0660\"' > /etc/udev/rules.d/99-supertweaker-audio-rtc.rules && udevadm control --reload && udevadm trigger",
            "undo": "rm -f /etc/udev/rules.d/99-supertweaker-audio-rtc.rules && udevadm control --reload",
            "tags": ["audio", "jack"],
        },
        {
            "id": "linux_pipewire_virtual_sink",
            "category": "audio",
            "ui_category": "gaming",
            "title": {"ru": "Виртуальный sink PipeWire для OBS", "en": "PipeWire virtual sink for OBS"},
            "description": {
                "ru": "Drop-in создаёт null sink SuperTweaker-Stream для захвата звука рабочего стола.",
                "en": "Drop-in creates a SuperTweaker-Stream null sink for desktop audio capture.",
            },
            "risk": "safe",
            "reversible": True,
            "requires_restart": "session",
            "requires_admin": False,
            "check": "pactl list short sinks",
            "apply": "mkdir -p \"$HOME/.config/pipewire/pipewire.conf.d\" && printf '%s\\n' 'context.objects = [ { factory = adapter args = { factory.name = support.null-audio-sink node.name = SuperTweaker-Stream media.class = Audio/Sink object.linger = true audio.position = [ FL FR ] } } ]' > \"$HOME/.config/pipewire/pipewire.conf.d/99-supertweaker-stream.conf\"",
            "undo": "rm -f \"$HOME/.config/pipewire/pipewire.conf.d/99-supertweaker-stream.conf\"",
            "tags": ["streaming", "pipewire"],
        },
        {
            "id": "linux_hosts_telemetry_block",
            "category": "privacy",
            "ui_category": "privacy",
            "title": {"ru": "Блок телеметрии в /etc/hosts (маркеры SuperTweaker)", "en": "Telemetry block in /etc/hosts (SuperTweaker markers)"},
            "description": {
                "ru": "Меняет только блок между маркерами. Чужие строки не удаляются.",
                "en": "Edits only the marker block. Foreign lines are never deleted.",
            },
            "risk": "advanced",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": True,
            "check": "grep -n 'SuperTweaker v3 START' /etc/hosts || true",
            "apply": "supertweaker-hosts-apply",
            "undo": "supertweaker-hosts-undo",
            "tags": ["privacy", "hosts"],
        },
    ]
    existing = {i["id"] for i in out}
    applies = {i["apply"] for i in out}
    for extra in extras:
        extra = alias_fields(extra)
        if extra["id"] not in existing and extra["apply"] not in applies:
            out.append(extra)
    return out


def fix_macos(items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        tid = item["id"]
        if tid in REDLINE_IDS:
            continue
        if tid == "mac_sec_disable_crash_reporter_dialog":
            item["undo"] = "defaults delete com.apple.CrashReporter DialogType"
            item["description"]["en"] += " Undo deletes the key if it did not exist in baseline; known values are none/basic/developer."
            item["description"]["ru"] += " Откат удаляет ключ, если его не было в baseline; известные значения — none/basic/developer."
        if tid == "mac_sysctl_maxfiles_65536" or tid == "mac_sysctl_maxfilesperproc_32768":
            item["description"]["en"] += " This sysctl lasts until reboot. Persistent setup uses mac_maxfiles_launchdaemon, not /etc/launchd.conf."
            item["description"]["ru"] += " Этот sysctl действует до перезагрузки. Постоянная настройка — mac_maxfiles_launchdaemon, не /etc/launchd.conf."
        if "launchd.conf" in (item.get("apply") or "") or "launchctl limit" in (item.get("apply") or ""):
            continue
        if tid in EXPERIMENTAL_IDS:
            item["risk"] = "experimental"
            item["manual_only"] = True
        if tid == "mac_sec_disable_quarantine_dialog":
            item["risk"] = "experimental"
            item["manual_only"] = True
        out.append(alias_fields(item))

    extras = [
        {
            "id": "mac_hosts_telemetry_block",
            "category": "privacy",
            "ui_category": "privacy",
            "title": {"ru": "Блок телеметрии в /etc/hosts (маркеры SuperTweaker)", "en": "Telemetry block in /etc/hosts (SuperTweaker markers)"},
            "description": {
                "ru": "Меняет только блок между маркерами. Чужие строки не удаляются.",
                "en": "Edits only the marker block. Foreign lines are never deleted.",
            },
            "risk": "advanced",
            "reversible": True,
            "requires_restart": "none",
            "requires_admin": True,
            "check": "grep -n 'SuperTweaker v3 START' /etc/hosts || true",
            "apply": "supertweaker-hosts-apply",
            "undo": "supertweaker-hosts-undo",
            "tags": ["privacy", "hosts"],
        }
    ]
    existing = {i["id"] for i in out}
    applies = {i["apply"] for i in out}
    for extra in extras:
        extra = alias_fields(extra)
        if extra["id"] not in existing and extra["apply"] not in applies:
            out.append(extra)
    return out


def attach_presets(catalogs: dict[str, list[dict]], presets: dict) -> None:
    extra_map = {
        "windows": {
            "video": ["win_mm_disable_paging_executive", "win_storage_long_paths_enable", "win_perf_disable_ntfs_last_access"],
            "gaming": ["win_gaming_system_responsiveness_10", "win_power_usb_selective_suspend_off", "win_net_disable_network_throttling"],
            "streaming": ["win_qos_dscp_obs", "win_wu_disable_delivery_optimization_p2p", "win_gaming_system_responsiveness_10"],
            "audio": ["win_mmcss_pro_audio_priority", "win_sounds_scheme_none", "win_gaming_system_responsiveness_10"],
            "dev": ["win_terminal_default", "win_dev_developer_mode", "win_ui_verbose_status_messages"],
            "privacy": ["win_privacy_telemetry_security_only", "win_hosts_telemetry_block"],
            "battery": ["win_power_cpu_throttle_80"],
        },
        "linux": {
            "video": ["linux_sysctl_swappiness_10", "linux_fs_io_scheduler_none_nvme", "linux_sysctl_dirty_ratio_10"],
            "gaming": ["linux_sysctl_max_map_count_gaming", "linux_ntsync_access", "linux_net_tcp_bbr"],
            "streaming": ["linux_net_tcp_bbr", "linux_pipewire_virtual_sink", "linux_sysctl_rmem_max_16m"],
            "audio": ["linux_audio_realtime_limits", "linux_rtc_hpet_audio", "linux_pipewire_quantum_256"],
            "dev": ["linux_sysctl_inotify_max_watches", "linux_dev_limits_nofile_65536"],
            "privacy": ["linux_hosts_telemetry_block", "linux_clean_coredump_storage_none"],
            "battery": ["linux_power_cpu_governor_powersave"],
        },
        "macos": {
            "video": ["mac_cursor_shake_magnify_off", "mac_pmset_sleep_0_ac", "mac_finder_disable_dsstore_usb"],
            "gaming": ["mac_mouse_linear", "mac_stage_manager_off", "mac_windowserver_reduce_motion"],
            "streaming": ["mac_privacy_disable_handoff", "mac_pmset_sleep_0_ac"],
            "audio": ["mac_pmset_audio_ac", "mac_app_nap_logic_off", "mac_audio_disable_ui_sounds"],
            "dev": ["mac_maxfiles_launchdaemon", "mac_finder_show_hidden_files", "mac_finder_show_path_bar"],
            "privacy": ["mac_hosts_telemetry_block", "mac_privacy_disable_handoff"],
            "battery": ["mac_pmset_battery_save"],
        },
    }
    by_os = {os_name: {t["id"]: t for t in items} for os_name, items in catalogs.items()}
    for os_name, preset_map in extra_map.items():
        for preset_id, ids in preset_map.items():
            current = presets[preset_id]["tweaks"][os_name]
            for tid in ids:
                tweak = by_os[os_name].get(tid)
                if not tweak:
                    continue
                if tweak.get("risk") == "experimental" or tweak.get("manual_only"):
                    continue
                if tid not in current:
                    current.append(tid)
                if preset_id not in tweak["presets"]:
                    tweak["presets"].append(preset_id)
    # Drop experimental / missing ids from presets
    for preset in presets.values():
        for os_name, ids in preset["tweaks"].items():
            valid = []
            catalog = by_os[os_name]
            for tid in ids:
                tweak = catalog.get(tid)
                if not tweak:
                    continue
                if tweak.get("risk") == "experimental" or tweak.get("control_type") == "info":
                    continue
                valid.append(tid)
                if preset["id"] not in tweak.setdefault("presets", []):
                    tweak["presets"].append(preset["id"])
            preset["tweaks"][os_name] = valid


def main() -> None:
    catalogs = {
        "windows": fix_windows(load("windows")),
        "linux": fix_linux(load("linux")),
        "macos": fix_macos(load("macos")),
    }
    presets = json.loads((CATALOG / "presets.json").read_text(encoding="utf-8"))
    attach_presets(catalogs, presets)
    for name, items in catalogs.items():
        save(name, items)
        print(f"{name}: {len(items)}")
    (CATALOG / "presets.json").write_text(json.dumps(presets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
