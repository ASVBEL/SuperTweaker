#!/usr/bin/env bash
# Launch the SuperTweaker v2.0 desktop UI without changing the classic CLI scripts.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$ROOT/desktop/supertweaker"
if [[ -x "$BIN" ]]; then
  exec "$BIN" "$@"
fi
if command -v go >/dev/null 2>&1; then
  cd "$ROOT/desktop"
  exec go run . "$@"
fi
echo "Build the desktop app first: (cd desktop && go build -o supertweaker .)" >&2
exit 1
