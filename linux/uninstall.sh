#!/usr/bin/env bash
# Safe uninstaller for linux-boost (SuperTweaker) with strict path validation.
# Restores all tweaks from the baseline BEFORE removing state, so nothing is left
# modified without a way back.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAIN_SCRIPT="$SCRIPT_DIR/linux-boost.sh"

PURGE=0
DRY_RUN=0
SKIP_RESTORE=0
RESTORE_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --purge)        PURGE=1; shift ;;
    --dry-run)      DRY_RUN=1; shift ;;
    --skip-restore) SKIP_RESTORE=1; shift ;;
    --restore)      RESTORE_ONLY=1; shift ;;
    -h|--help)
      echo "Usage: uninstall.sh [--restore] [--purge] [--skip-restore] [--dry-run]"
      echo "  (no flags)      Restore all tweaks from the baseline (runs linux-boost.sh --restore)"
      echo "  --restore       Same as no flags"
      echo "  --purge         Restore first, then remove ~/.linux-boost state & baseline"
      echo "  --skip-restore  With --purge: remove state without restoring (tweaks stay applied!)"
      echo "  --dry-run       Print what would happen without changing anything"
      exit 0 ;;
    *)
      echo "[FAIL] Unknown option: $1" >&2
      exit 2 ;;
  esac
done

# Never operate on root's home when invoked through sudo.
if [[ "${EUID:-$(id -u)}" -eq 0 && -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
  echo "[FAIL] Do not run uninstall.sh with sudo; run it as your normal user." >&2
  exit 2
fi

validate_safe_target() {
  local target="$1"
  local expected_prefix="$2"
  local expected_name="$3"

  if [[ -z "${HOME:-}" || "$HOME" == "/" ]]; then
    echo "[FAIL] Invalid HOME='$HOME'" >&2
    return 1
  fi
  if [[ -z "$target" || "$target" == "/" || "$target" == "$HOME" ]]; then
    echo "[FAIL] Refusing to remove unsafe path: '$target'" >&2
    return 1
  fi
  if [[ "$target" == *".."* ]]; then
    echo "[FAIL] Refusing path containing '..': '$target'" >&2
    return 1
  fi
  case "$target" in
    "$expected_prefix"*) ;;
    *)
      echo "[FAIL] Path '$target' is outside expected prefix '$expected_prefix'" >&2
      return 1 ;;
  esac
  if [[ "$(basename "$target")" != "$expected_name" ]]; then
    echo "[FAIL] Refusing to remove '$target': folder name must be '$expected_name'" >&2
    return 1
  fi
}

run_restore() {
  if [[ ! -x "$MAIN_SCRIPT" ]]; then
    echo "[FAIL] Cannot find executable $MAIN_SCRIPT to restore tweaks." >&2
    return 1
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    "$MAIN_SCRIPT" --restore --dry-run
  else
    "$MAIN_SCRIPT" --restore
  fi
}

STATE_DIR="${LINUX_BOOST_STATE_DIR:-$HOME/.linux-boost}"

if [[ "$PURGE" -eq 0 || "$RESTORE_ONLY" -eq 1 ]]; then
  echo "[INFO] Restoring tweaks from baseline (state kept at $STATE_DIR; use --purge to remove it)."
  run_restore
  exit $?
fi

validate_safe_target "$STATE_DIR" "$HOME/" ".linux-boost" || exit 1

if [[ "$SKIP_RESTORE" -eq 0 && -d "$STATE_DIR/baseline" ]]; then
  echo "[INFO] Restoring tweaks before purge..."
  if ! run_restore; then
    echo "[FAIL] Restore failed; NOT purging $STATE_DIR (use --skip-restore to force)." >&2
    exit 1
  fi
fi

if [[ ! -e "$STATE_DIR" ]]; then
  echo "[SKIP] Not found: $STATE_DIR"
  exit 0
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] rm -rf $STATE_DIR"
else
  rm -rf -- "$STATE_DIR"
  echo "[OK] Removed: $STATE_DIR"
fi
