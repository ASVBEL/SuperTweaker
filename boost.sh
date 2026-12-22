#!/usr/bin/env bash
# SuperTweaker unified launcher for Linux (Ubuntu, Debian, Linux Mint, Arch Linux)
set -euo pipefail

SELF="${BASH_SOURCE[0]}"
if command -v readlink >/dev/null 2>&1; then
  RESOLVED="$(readlink -f "$SELF" 2>/dev/null || true)"
  [[ -n "$RESOLVED" ]] && SELF="$RESOLVED"
fi
ROOT_DIR="$(cd "$(dirname "$SELF")" && pwd)"
LINUX_SCRIPT="$ROOT_DIR/linux/linux-boost.sh"

if [[ ! -f "$LINUX_SCRIPT" || ! -r "$LINUX_SCRIPT" ]]; then
  echo "[FAIL] Cannot find readable $LINUX_SCRIPT" >&2
  exit 1
fi

run_linux() {
  if [[ -x "$LINUX_SCRIPT" ]]; then
    exec "$LINUX_SCRIPT" "$@"
  else
    exec bash "$LINUX_SCRIPT" "$@"
  fi
}

if [[ "$(uname -s)" == "Darwin" ]]; then
  echo "[INFO] macOS detected. Use our companion macOS tweaker: https://github.com/ASVBEL/mac-boost"
  exit 0
fi

# If arguments were passed, forward directly to linux/linux-boost.sh
if [[ $# -gt 0 ]]; then
  run_linux "$@"
fi

echo "=== SuperTweaker | Choose your Linux distro ==="
echo "  1. Auto-detect from /etc/os-release (recommended)"
echo "  2. Ubuntu"
echo "  3. Debian"
echo "  4. Linux Mint"
echo "  5. Arch Linux"
echo "  q. Quit"
printf "> "
IFS= read -r choice || exit 0

case "$choice" in
  1|"") run_linux ;;
  2)    run_linux --distro ubuntu ;;
  3)    run_linux --distro debian ;;
  4)    run_linux --distro mint ;;
  5)    run_linux --distro arch ;;
  q|Q)  exit 0 ;;
  *)    echo "[FAIL] Invalid choice: $choice" >&2; exit 2 ;;
esac
