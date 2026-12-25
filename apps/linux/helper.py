#!/usr/bin/env python3
"""Elevated helper. Accepts only catalog tweak ids and apply/restore/status."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import apply_tweak, by_id  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(json.dumps({"exitCode": 2, "stderr": "usage: helper.py <tweak-id> <apply|restore|status>"}))
        return 2
    tweak_id, op = argv[1], argv[2]
    if op not in {"apply", "restore", "status"}:
        print(json.dumps({"exitCode": 2, "stderr": "invalid op"}))
        return 2
    if tweak_id not in by_id("linux"):
        print(json.dumps({"exitCode": 2, "stderr": "tweak id not in allowlist"}))
        return 2
    result = apply_tweak(tweak_id, op, "linux")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("exitCode") == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
