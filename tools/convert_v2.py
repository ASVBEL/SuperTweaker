#!/usr/bin/env python3
"""Convert SuperTweaker v2 catalogs into the v3 schema."""
from __future__ import annotations

import json
from pathlib import Path

from catalog_lib import RESTART_MAP, tweak

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "archive" / "v2" / "desktop" / "catalogs"
# During generation before archive move, fall back to desktop/catalogs
if not V2.exists():
    V2 = ROOT / "desktop" / "catalogs"

ONESHOT_CHECK = {
    "win_storage_clear_user_temp": 'powershell -NoProfile -Command "(Get-ChildItem -Path $env:TEMP -Force -ErrorAction SilentlyContinue | Measure-Object).Count"',
    "win_storage_dism_component_cleanup": "Dism.exe /online /Cleanup-Image /AnalyzeComponentStore",
    "linux_clean_apt_cache": "du -sh /var/cache/apt/archives",
    "linux_clean_user_thumbnails": 'du -sh "$HOME/.cache/thumbnails"',
    "linux_clean_journal_vacuum_size": "journalctl --disk-usage",
    "mac_clean_homebrew_cleanup": "brew --cache",
    "mac_clean_user_caches_logs": 'du -sh "$HOME/Library/Logs"',
    "mac_net_flush_dns_cache": "dscacheutil -statistics",
    "mac_spot_rebuild_index": "mdutil -s /",
}


def convert_one(raw: dict) -> dict:
    restart = raw.get("requires_restart", "none")
    if isinstance(restart, bool):
        restart = "reboot" if restart else "none"
    restart = RESTART_MAP.get(restart, "session" if restart else "none")
    check = raw.get("status") or ONESHOT_CHECK.get(raw["id"]) or f"echo check:{raw['id']}"
    apply = raw["apply"]
    undo = raw.get("restore") or ""
    reversible = bool(raw.get("reversible", True))
    if not reversible:
        undo = ""
    tags = [raw.get("category", "general")]
    if raw.get("ui_category"):
        tags.append(raw["ui_category"])
    item = tweak(
        id=raw["id"],
        category=raw.get("category", "general"),
        title_ru=raw["name"]["ru"],
        title_en=raw["name"]["en"],
        desc_ru=raw["description"]["ru"],
        desc_en=raw["description"]["en"],
        risk=raw.get("risk", "safe"),
        reversible=reversible,
        requires_restart=restart,
        check=check,
        apply=apply,
        undo=undo,
        tags=tags,
        requires_admin=bool(raw.get("requires_admin", False)),
        check_applied=raw.get("status_expected"),
        control=raw.get("control_type", "toggle"),
    )
    if raw.get("applies_to"):
        item["applies_to"] = raw["applies_to"]
    return item


def convert_os(name: str) -> list[dict]:
    data = json.loads((V2 / f"{name}.json").read_text(encoding="utf-8"))
    return [convert_one(item) for item in data]
