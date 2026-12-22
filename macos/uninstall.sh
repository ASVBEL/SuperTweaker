#!/usr/bin/env bash
# SuperTweaker macOS Uninstaller
# Strictly compatible with stock macOS /bin/bash 3.2+
set -euo pipefail

BIN_LINK="${XDG_BIN_HOME:-$HOME/.local/bin}/supertweaker"
SHARE_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/supertweaker"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/supertweaker"
BASELINE_FILE="$STATE_DIR/macos-baseline.tsv"

DRY_RUN=0
DO_RESTORE=0
NON_INTERACTIVE=0

usage() {
  cat <<EOF
SuperTweaker macOS Uninstaller

Usage:
  uninstall.sh [OPTIONS]

Options:
  --restore                  Restore saved macOS defaults baseline before uninstalling
  --dry-run                  Show what would be removed without making changes
  --non-interactive, --yes   Do not prompt interactively
  --help, -h                 Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --restore) DO_RESTORE=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --non-interactive|--yes|-y) NON_INTERACTIVE=1 ;;
    --help|-h) usage; exit 0 ;;
    *) printf '[FAIL] Unknown option: %s\n' "$1" >&2; exit 1 ;;
  esac
  shift
done

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TWEAKER_SCRIPT="$SCRIPT_DIR/mac-tweaker.sh"
if [[ ! -f "$TWEAKER_SCRIPT" && -f "$SHARE_DIR/macos/mac-tweaker.sh" ]]; then
  TWEAKER_SCRIPT="$SHARE_DIR/macos/mac-tweaker.sh"
fi

if [[ -f "$BASELINE_FILE" ]]; then
  if [[ "$DO_RESTORE" -eq 0 && "$NON_INTERACTIVE" -eq 0 ]]; then
    printf 'Found macOS baseline backup at %s.\n' "$BASELINE_FILE"
    printf 'Restore original macOS settings before uninstalling? [y/N]: '
    ans=""
    IFS= read -r ans || ans=""
    case "$(printf '%s' "$ans" | tr '[:upper:]' '[:lower:]')" in
      y|yes) DO_RESTORE=1 ;;
    esac
  fi

  if [[ "$DO_RESTORE" -eq 1 ]]; then
    if [[ -f "$TWEAKER_SCRIPT" ]]; then
      if [[ "$DRY_RUN" -eq 1 ]]; then
        bash "$TWEAKER_SCRIPT" --restore --dry-run
      else
        bash "$TWEAKER_SCRIPT" --restore
      fi
    else
      printf '[WARN] mac-tweaker.sh not found; cannot run --restore automatically.\n'
    fi
  fi
fi

remove_path() {
  local target="$1"
  if [[ -L "$target" || -e "$target" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf '[DRY-RUN] Would remove %s\n' "$target"
    else
      rm -rf "$target"
      printf '[OK] Removed %s\n' "$target"
    fi
  else
    printf '[INFO] Not present: %s\n' "$target"
  fi
}

remove_path "$BIN_LINK"
remove_path "$SHARE_DIR"

printf '[OK] SuperTweaker macOS uninstall complete.\n'
if [[ -f "$BASELINE_FILE" ]]; then
  printf '[INFO] Baseline backup kept at %s (delete %s manually if no longer needed).\n' "$BASELINE_FILE" "$STATE_DIR"
fi
