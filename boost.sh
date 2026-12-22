#!/usr/bin/env bash
# SuperTweaker unified launcher for Linux (Ubuntu, Debian, Linux Mint, Arch Linux) and macOS (Apple Silicon & Intel)
set -euo pipefail

SELF="${BASH_SOURCE[0]}"
if command -v readlink >/dev/null 2>&1; then
  RESOLVED="$(readlink -f "$SELF" 2>/dev/null || true)"
  [[ -n "$RESOLVED" ]] && SELF="$RESOLVED"
fi
ROOT_DIR="$(cd "$(dirname "$SELF")" && pwd)"
LINUX_SCRIPT="$ROOT_DIR/linux/linux-boost.sh"
MACOS_SCRIPT="$ROOT_DIR/macos/mac-tweaker.sh"

run_script() {
  local target="$1"
  shift
  if [[ ! -f "$target" || ! -r "$target" ]]; then
    echo "[FAIL] Cannot find readable $target" >&2
    exit 1
  fi
  if [[ -x "$target" ]]; then
    exec "$target" "$@"
  else
    exec bash "$target" "$@"
  fi
}

if [[ "$(uname -s)" == "Darwin" ]]; then
  run_script "$MACOS_SCRIPT" "$@"
fi

# If arguments were passed on Linux, forward directly to linux/linux-boost.sh
if [[ $# -gt 0 ]]; then
  run_script "$LINUX_SCRIPT" "$@"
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
  1|"") run_script "$LINUX_SCRIPT" ;;
  2)    run_script "$LINUX_SCRIPT" --distro ubuntu ;;
  3)    run_script "$LINUX_SCRIPT" --distro debian ;;
  4)    run_script "$LINUX_SCRIPT" --distro mint ;;
  5)    run_script "$LINUX_SCRIPT" --distro arch ;;
  q|Q)  exit 0 ;;
  *)    echo "[FAIL] Invalid choice: $choice" >&2; exit 2 ;;
esac
