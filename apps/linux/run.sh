#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${EUID}" -eq 0 ]]; then
  echo "SuperTweaker must not run as root." >&2
  exit 1
fi
exec python3 ./supertweaker.py "$@"
