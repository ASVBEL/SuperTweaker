#!/usr/bin/env python3
"""Helpers for building SuperTweaker v3 data-driven catalogs."""
from __future__ import annotations

from typing import Any


RESTART_MAP = {
    "none": "none",
    "explorer": "explorer",
    "finder": "finder",
    "session": "session",
    "reboot": "reboot",
    "logoff": "session",
    "dock": "session",
    "systemuiserver": "session",
    True: "reboot",
    False: "none",
}


def loc(ru: str, en: str) -> dict[str, str]:
    return {"ru": ru, "en": en}


def tweak(
    *,
    id: str,
    category: str,
    title_ru: str,
    title_en: str,
    desc_ru: str,
    desc_en: str,
    risk: str,
    reversible: bool,
    requires_restart: str,
    check: str,
    apply: str,
    undo: str = "",
    tags: list[str] | None = None,
    source: str | None = None,
    requires_admin: bool = True,
    check_applied: str | None = None,
    control: str = "toggle",
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": id,
        "category": category,
        "title": loc(title_ru, title_en),
        "description": loc(desc_ru, desc_en),
        "risk": risk,
        "reversible": reversible,
        "requires_restart": RESTART_MAP.get(requires_restart, requires_restart),
        "requires_admin": requires_admin,
        "check": check,
        "apply": apply,
        "undo": undo if reversible else (undo or ""),
        "tags": tags or [category],
        "control": control if reversible else "action",
    }
    if check_applied:
        item["check_applied"] = check_applied
    if source:
        item["source"] = source
    return item


def win_reg(
    id: str,
    category: str,
    title_ru: str,
    title_en: str,
    path: str,
    name: str,
    on: str | int,
    off: str | int,
    *,
    typ: str = "REG_DWORD",
    risk: str = "safe",
    restart: str = "none",
    admin: bool = True,
    tags: list[str] | None = None,
    source: str | None = None,
    desc_ru: str | None = None,
    desc_en: str | None = None,
    hive_user: bool = False,
) -> dict[str, Any]:
    apply = f'reg add "{path}" /v "{name}" /t {typ} /d {on} /f'
    undo = f'reg add "{path}" /v "{name}" /t {typ} /d {off} /f'
    check = f'reg query "{path}" /v "{name}"'
    applied = hex(on) if isinstance(on, int) and typ == "REG_DWORD" else str(on)
    if isinstance(on, int) and typ == "REG_DWORD":
        applied = f"0x{on:x}"
    return tweak(
        id=id,
        category=category,
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=desc_ru or f"Записывает {name}={on} в {path}.",
        desc_en=desc_en or f"Sets {name}={on} under {path}.",
        risk=risk,
        reversible=True,
        requires_restart=restart,
        check=check,
        apply=apply,
        undo=undo,
        tags=tags or [category, "registry"],
        source=source,
        requires_admin=admin if not hive_user else False,
        check_applied=applied,
    )


def win_svc(
    id: str,
    service: str,
    title_ru: str,
    title_en: str,
    *,
    risk: str = "moderate",
    tags: list[str] | None = None,
    desc_ru: str | None = None,
    desc_en: str | None = None,
) -> dict[str, Any]:
    return tweak(
        id=id,
        category="services",
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=desc_ru or f"Останавливает службу {service} и ставит тип запуска Disabled.",
        desc_en=desc_en or f"Stops the {service} service and sets its startup type to Disabled.",
        risk=risk,
        reversible=True,
        requires_restart="reboot",
        check=f'sc qc "{service}"',
        apply=f'sc stop "{service}" & sc config "{service}" start= disabled',
        undo=f'sc config "{service}" start= demand & sc start "{service}"',
        tags=tags or ["services", service.lower()],
        requires_admin=True,
        check_applied="DISABLED",
    )


def win_task(id: str, task: str, title_ru: str, title_en: str, *, risk: str = "moderate") -> dict[str, Any]:
    return tweak(
        id=id,
        category="scheduled_tasks",
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=f"Отключает задачу планировщика {task}.",
        desc_en=f"Disables the scheduled task {task}.",
        risk=risk,
        reversible=True,
        requires_restart="none",
        check=f'schtasks /Query /TN "{task}" /FO LIST /V',
        apply=f'schtasks /Change /TN "{task}" /Disable',
        undo=f'schtasks /Change /TN "{task}" /Enable',
        tags=["scheduled_tasks", "telemetry"],
        requires_admin=True,
        check_applied="Disabled",
    )


def win_uwp(id: str, package: str, title_ru: str, title_en: str, *, risk: str = "moderate") -> dict[str, Any]:
    apply = (
        "powershell -NoProfile -Command \""
        f"Get-AppxPackage -AllUsers -Name '{package}' | Remove-AppxPackage -AllUsers; "
        f"Get-AppxProvisionedPackage -Online | Where-Object {{ $_.DisplayName -eq '{package}' }} | "
        "Remove-AppxProvisionedPackage -Online\""
    )
    undo = (
        "powershell -NoProfile -Command \""
        f"Get-AppxPackage -AllUsers -Name '{package}' | ForEach-Object {{ Add-AppxPackage -DisableDevelopmentMode -Register ($_.InstallLocation + '\\AppxManifest.xml') }}\""
    )
    check = f"powershell -NoProfile -Command \"Get-AppxPackage -AllUsers -Name '{package}' | Select-Object -ExpandProperty Name\""
    return tweak(
        id=id,
        category="uwp",
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=f"Удаляет {package} для всех пользователей и снимает provisioned-пакет, чтобы приложение не вернулось у новых учётных записей.",
        desc_en=f"Removes {package} for all users and deprovisions it so the app does not return for new accounts.",
        risk=risk,
        reversible=True,
        requires_restart="none",
        check=check,
        apply=apply,
        undo=undo,
        tags=["uwp", "debloat", package.lower()],
        source="inspired-by-makutweaker",
        requires_admin=True,
        check_applied="",
    )


def linux_sysctl(
    id: str,
    key: str,
    value: str | int,
    default: str | int,
    title_ru: str,
    title_en: str,
    desc_ru: str,
    desc_en: str,
    *,
    category: str = "sysctl",
    risk: str = "moderate",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    conf = f"/etc/sysctl.d/99-supertweaker-{id}.conf"
    return tweak(
        id=id,
        category=category,
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=desc_ru,
        desc_en=desc_en,
        risk=risk,
        reversible=True,
        requires_restart="none",
        check=f"sysctl -n {key}",
        apply=f"printf '%s\\n' '{key} = {value}' > {conf} && sysctl -w {key}={value}",
        undo=f"rm -f {conf} && sysctl -w {key}={default}",
        tags=tags or [category, "sysctl", key],
        requires_admin=True,
        check_applied=str(value),
    )


def linux_svc(id: str, unit: str, title_ru: str, title_en: str, *, risk: str = "moderate", disable: bool = True) -> dict[str, Any]:
    if disable:
        apply = f"systemctl disable --now {unit}"
        undo = f"systemctl enable --now {unit}"
        applied = "disabled"
    else:
        apply = f"systemctl enable --now {unit}"
        undo = f"systemctl disable --now {unit}"
        applied = "enabled"
    return tweak(
        id=id,
        category="systemd",
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=f"{'Отключает' if disable else 'Включает'} systemd-юнит {unit}.",
        desc_en=f"{'Disables' if disable else 'Enables'} the systemd unit {unit}.",
        risk=risk,
        reversible=True,
        requires_restart="none",
        check=f"systemctl is-enabled {unit}",
        apply=apply,
        undo=undo,
        tags=["systemd", unit],
        requires_admin=True,
        check_applied=applied,
    )


def linux_gsettings(
    id: str,
    schema: str,
    key: str,
    value: str,
    default: str,
    title_ru: str,
    title_en: str,
    desc_ru: str,
    desc_en: str,
    *,
    category: str = "gnome",
    risk: str = "safe",
) -> dict[str, Any]:
    return tweak(
        id=id,
        category=category,
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=desc_ru,
        desc_en=desc_en,
        risk=risk,
        reversible=True,
        requires_restart="none",
        check=f"gsettings get {schema} {key}",
        apply=f"gsettings set {schema} {key} {value}",
        undo=f"gsettings set {schema} {key} {default}",
        tags=[category, "gsettings", schema],
        requires_admin=False,
        check_applied=value.strip("'\""),
    )


def mac_defaults(
    id: str,
    domain: str,
    key: str,
    typ: str,
    value: str,
    default: str,
    title_ru: str,
    title_en: str,
    desc_ru: str,
    desc_en: str,
    *,
    category: str,
    risk: str = "safe",
    restart: str = "none",
    admin: bool = False,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    flag = {"bool": "-bool", "int": "-int", "float": "-float", "string": "-string"}[typ]
    current_user_prefix = "" if admin else ""
    write = f"defaults write {domain} {key} {flag} {value}"
    undo = f"defaults write {domain} {key} {flag} {default}"
    if restart == "finder":
        write += " && killall Finder"
        undo += " && killall Finder"
    elif restart == "session":
        write += " && killall Dock"
        undo += " && killall Dock"
    return tweak(
        id=id,
        category=category,
        title_ru=title_ru,
        title_en=title_en,
        desc_ru=desc_ru,
        desc_en=desc_en,
        risk=risk,
        reversible=True,
        requires_restart=restart,
        check=f"defaults read {domain} {key}",
        apply=write,
        undo=undo,
        tags=tags or [category, "defaults", domain],
        requires_admin=admin,
        check_applied=str(value).lower() if typ == "bool" else str(value),
    )
