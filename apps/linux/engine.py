#!/usr/bin/env python3
"""SuperTweaker v3 Linux engine: catalog, baseline, hosts markers, structured log."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATALOG_DIR = ROOT / "catalog"
DATA_DIR = Path(os.environ.get("SUPERTWEAKER_HOME", Path.home() / ".local/share/supertweaker"))
HOSTS_START = "# >>> SuperTweaker v3 START"
HOSTS_END = "# <<< SuperTweaker v3 END"
HOSTS_BLOCK = [
    HOSTS_START,
    "0.0.0.0 vortex.data.microsoft.com",
    "0.0.0.0 settings-win.data.microsoft.com",
    HOSTS_END,
]


class EngineError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_data() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "logs").mkdir(exist_ok=True)


def log_event(payload: dict[str, Any]) -> None:
    ensure_data()
    payload = {"timestamp": utc_now(), **payload}
    path = DATA_DIR / "logs" / "execution.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def load_catalog(os_name: str = "linux") -> list[dict[str, Any]]:
    return json.loads((CATALOG_DIR / f"{os_name}.json").read_text(encoding="utf-8"))


def load_presets() -> dict[str, Any]:
    return json.loads((CATALOG_DIR / "presets.json").read_text(encoding="utf-8"))


def by_id(os_name: str = "linux") -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in load_catalog(os_name)}


def run_command(command: str, timeout: int = 60) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            command,
            shell=True,
            text=True,
            capture_output=True,
            timeout=timeout,
            env=os.environ.copy(),
        )
        return {
            "exitCode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "exitCode": 124,
            "stdout": exc.stdout or "",
            "stderr": f"timeout after {timeout}s",
            "exceptionType": "TimeoutExpired",
        }
    except OSError as exc:
        return {
            "exitCode": 1,
            "stdout": "",
            "stderr": str(exc),
            "exceptionType": type(exc).__name__,
        }


def baseline_path() -> Path:
    return DATA_DIR / "baseline.json"


def load_baseline() -> dict[str, Any] | None:
    path = baseline_path()
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name, dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def capture_baseline(tweak_ids: list[str], os_name: str = "linux") -> dict[str, Any]:
    existing = load_baseline()
    if existing:
        return existing
    catalog = by_id(os_name)
    snapshot: dict[str, Any] = {
        "created": utc_now(),
        "os": os_name,
        "protected": True,
        "tweaks": {},
    }
    for tweak_id in tweak_ids:
        tweak = catalog.get(tweak_id)
        if not tweak:
            continue
        result = run_command(tweak.get("check") or tweak.get("status") or "true")
        snapshot["tweaks"][tweak_id] = {
            "check": result.get("stdout", ""),
            "exitCode": result.get("exitCode"),
        }
    write_json_atomic(baseline_path(), snapshot)
    log_event({"op": "baseline", "tweakCount": len(snapshot["tweaks"]), "exitCode": 0})
    return snapshot


def hosts_path() -> Path:
    override = os.environ.get("SUPERTWEAKER_HOSTS")
    return Path(override) if override else Path("/etc/hosts")


def read_hosts(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8")
    return text, newline


def split_hosts(text: str) -> tuple[list[str], list[str] | None, list[str]]:
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == HOSTS_START]
    ends = [i for i, line in enumerate(lines) if line.strip() == HOSTS_END]
    if not starts and not ends:
        return lines, None, []
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise EngineError("hosts markers are damaged or duplicated")
    start, end = starts[0], ends[0]
    return lines[:start], lines[start : end + 1], lines[end + 1 :]


def write_hosts_atomic(path: Path, lines: list[str], newline: str) -> None:
    backup = path.with_name(path.name + f".supertweaker-{datetime.now().strftime('%Y%m%d%H%M%S')}.bak")
    if path.exists():
        shutil.copy2(path, backup, follow_symlinks=True)
    target = path.resolve() if path.is_symlink() else path
    fd, tmp_name = tempfile.mkstemp(prefix="hosts.", dir=str(target.parent))
    try:
        data = newline.join(lines)
        if lines:
            data += newline
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def hosts_apply() -> dict[str, Any]:
    path = hosts_path()
    text, newline = read_hosts(path)
    before, _block, after = split_hosts(text)
    write_hosts_atomic(path, before + HOSTS_BLOCK + after, newline)
    return {"exitCode": 0, "stdout": "hosts block applied", "stderr": ""}


def hosts_undo() -> dict[str, Any]:
    path = hosts_path()
    text, newline = read_hosts(path)
    before, block, after = split_hosts(text)
    if block is None:
        return {"exitCode": 0, "stdout": "no SuperTweaker hosts block", "stderr": ""}
    write_hosts_atomic(path, before + after, newline)
    return {"exitCode": 0, "stdout": "hosts block removed", "stderr": ""}


def resolve_command(tweak: dict[str, Any], op: str, baseline: dict[str, Any] | None) -> str:
    if op == "status":
        return tweak.get("check") or tweak.get("status") or "true"
    if op == "apply":
        command = tweak["apply"]
    elif op == "restore":
        command = tweak.get("undo") or tweak.get("restore") or ""
    else:
        raise EngineError(f"unknown op {op}")
    if command == "supertweaker-hosts-apply":
        return "__hosts_apply__"
    if command == "supertweaker-hosts-undo":
        return "__hosts_undo__"
    if command == "supertweaker-baseline-restore":
        saved = ((baseline or {}).get("tweaks") or {}).get(tweak["id"], {})
        stdout = (saved.get("check") or "").strip()
        if not stdout:
            raise EngineError("baseline missing for restore")
        return tweak.get("undo") if tweak.get("undo") not in {"", "supertweaker-baseline-restore"} else "true"
    return command


def apply_tweak(tweak_id: str, op: str, os_name: str = "linux", dry_run: bool = False) -> dict[str, Any]:
    catalog = by_id(os_name)
    tweak = catalog.get(tweak_id)
    if not tweak:
        result = {"tweakId": tweak_id, "op": op, "exitCode": 2, "stderr": "unknown tweak id", "stdout": ""}
        log_event(result)
        return result
    if op != "status":
        capture_baseline([tweak_id], os_name)
    baseline = load_baseline()
    try:
        command = resolve_command(tweak, op, baseline)
    except EngineError as exc:
        result = {
            "tweakId": tweak_id,
            "op": op,
            "exitCode": 1,
            "stdout": "",
            "stderr": str(exc),
            "exceptionType": "EngineError",
        }
        log_event(result)
        return result
    if dry_run:
        result = {"tweakId": tweak_id, "op": op, "exitCode": 0, "stdout": command, "stderr": "", "dryRun": True}
        log_event(result)
        return result
    if command == "__hosts_apply__":
        result = hosts_apply()
    elif command == "__hosts_undo__":
        result = hosts_undo()
    else:
        result = run_command(command)
    payload = {"tweakId": tweak_id, "op": op, **result}
    if op == "apply" and result.get("exitCode") == 0 and tweak.get("check_applied"):
        verify = run_command(tweak.get("check") or "true")
        payload["verify"] = verify
        if tweak["check_applied"] not in (verify.get("stdout") or ""):
            payload["exitCode"] = 3
            payload["stderr"] = (payload.get("stderr") or "") + " state did not match expected value"
    log_event(payload)
    return payload


def export_preset(path: Path, selected: list[str], os_name: str = "linux") -> None:
    write_json_atomic(path, {"format": "stpreset", "os": os_name, "tweaks": selected})


def import_preset(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != "stpreset":
        raise EngineError("not a .stpreset file")
    return list(data.get("tweaks") or [])
