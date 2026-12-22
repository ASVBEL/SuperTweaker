#!/usr/bin/env bash
# SuperTweaker for macOS (Apple Silicon arm64 & Intel x86_64)
# Safe, reversible, preset-driven system tweaker, cleaner, and dev setup toolkit.
# Strictly compatible with stock macOS /bin/bash 3.2+ (macOS 12 Monterey through macOS 15 Sequoia+).
# Repository: https://github.com/TeamOfCats/SuperTweaker

set -euo pipefail

VERSION="1.2.0"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/supertweaker"
BASELINE_FILE="$STATE_DIR/macos-baseline.tsv"
LOG_FILE="$STATE_DIR/macos-tweaker.log"

# Runtime flags
DRY_RUN=0
NON_INTERACTIVE=0
ACTION="apply"
PRESET=""
SIM_ARCH=""

# Detected environment
DETECTED_OS=""
DETECTED_ARCH=""
ARCH_LABEL=""
MACOS_PRODUCT=""
MACOS_VERSION=""
BREW_PREFIX=""
BREW_BIN=""

# Service restart flags (only restart what actually changed)
RESTART_DOCK=0
RESTART_FINDER=0
RESTART_SYSUI=0

# Category toggles (0 = off, 1 = on)
SEL_PERF=0
SEL_FINDER=0
SEL_PRIVACY=0
SEL_CLEANUP=0
SEL_DEV=0

# CLI dev packages (via Homebrew)
DEV_PACKAGES=(git ripgrep fd fzf htop jq wget)

# ---- Helpers (bash 3.2 compatible) ----

to_lower() {
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]'
}

timestamp() {
  date "+%Y-%m-%dT%H:%M:%S%z"
}

log_line() {
  local level="$1"
  shift
  local msg="$*"
  printf '[%s] %s\n' "$level" "$msg"
  if [[ "$DRY_RUN" -eq 0 ]]; then
    mkdir -p "$STATE_DIR" 2>/dev/null || true
    printf '%s [%s] %s\n' "$(timestamp)" "$level" "$msg" >> "$LOG_FILE" 2>/dev/null || true
  fi
}

info() { log_line "INFO" "$*"; }
ok()   { log_line "OK" "$*"; }
warn() { log_line "WARN" "$*"; }
fail() { printf '[FAIL] %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<EOF
SuperTweaker for macOS v${VERSION}
Safe, reversible system tweaker for Apple Silicon (arm64) & Intel (x86_64).

Usage:
  mac-tweaker.sh [OPTIONS]

Options:
  --dry-run                  Preview all changes without modifying system settings or files
  --preset <safe|dev|full>   Select a preset:
                               safe - Performance & UI speed + Finder & Screenshots + Privacy
                               dev  - safe + Homebrew CLI dev tools (git, ripgrep, fd, fzf, htop, jq, wget)
                               full - dev + Safe user-level cache cleanup
  --restore                  Restore prior macOS defaults from baseline backup
  --status                   Show detected architecture, Homebrew prefix, and tweak status
  --non-interactive, --yes   Run without interactive prompts
  --sim-arch <arm64|x86_64>  Simulate Apple Silicon (arm64) or Intel (x86_64) architecture
  --version, -V              Print version and exit
  --help, -h                 Show this help message

Examples:
  ./boost.sh --dry-run --preset safe --non-interactive
  ./macos/mac-tweaker.sh --preset dev --non-interactive
  ./macos/mac-tweaker.sh --status
  ./macos/mac-tweaker.sh --restore
EOF
}

detect_environment() {
  DETECTED_OS="$(uname -s 2>/dev/null || printf 'Unknown')"

  local raw_arch=""
  if [[ -n "$SIM_ARCH" ]]; then
    raw_arch="$SIM_ARCH"
  else
    raw_arch="$(uname -m 2>/dev/null || printf 'unknown')"
  fi

  case "$(to_lower "$raw_arch")" in
    arm64|aarch64)
      DETECTED_ARCH="arm64"
      ARCH_LABEL="Apple Silicon (arm64)"
      BREW_PREFIX="/opt/homebrew"
      ;;
    x86_64|amd64|intel)
      DETECTED_ARCH="x86_64"
      ARCH_LABEL="Intel (x86_64)"
      BREW_PREFIX="/usr/local"
      ;;
    *)
      DETECTED_ARCH="$raw_arch"
      ARCH_LABEL="Unknown ($raw_arch)"
      BREW_PREFIX="/usr/local"
      ;;
  esac

  if command -v sw_vers >/dev/null 2>&1; then
    MACOS_PRODUCT="$(sw_vers -productName 2>/dev/null || printf 'macOS')"
    MACOS_VERSION="$(sw_vers -productVersion 2>/dev/null || printf 'unknown')"
  else
    MACOS_PRODUCT="$DETECTED_OS"
    MACOS_VERSION="unknown"
  fi

  if [[ -x "$BREW_PREFIX/bin/brew" ]]; then
    BREW_BIN="$BREW_PREFIX/bin/brew"
  elif command -v brew >/dev/null 2>&1; then
    BREW_BIN="$(command -v brew)"
  else
    BREW_BIN=""
  fi
}

apply_preset_selection() {
  local p
  p="$(to_lower "$1")"
  SEL_PERF=0
  SEL_FINDER=0
  SEL_PRIVACY=0
  SEL_CLEANUP=0
  SEL_DEV=0

  case "$p" in
    safe)
      SEL_PERF=1
      SEL_FINDER=1
      SEL_PRIVACY=1
      ;;
    dev|developer)
      SEL_PERF=1
      SEL_FINDER=1
      SEL_PRIVACY=1
      SEL_DEV=1
      ;;
    full)
      SEL_PERF=1
      SEL_FINDER=1
      SEL_PRIVACY=1
      SEL_DEV=1
      SEL_CLEANUP=1
      ;;
    *)
      fail "Unknown preset '$1'. Expected: safe, dev, or full."
      ;;
  esac
}

# ---- Baseline Backup & Defaults Management ----

ensure_baseline_file() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    return 0
  fi
  mkdir -p "$STATE_DIR"
  if [[ ! -f "$BASELINE_FILE" ]]; then
    printf '# SuperTweaker macOS baseline v%s created %s\n' "$VERSION" "$(timestamp)" > "$BASELINE_FILE"
    printf '# domain\tkey\texisted\ttype\tvalue\n' >> "$BASELINE_FILE"
  fi
}

baseline_has_key() {
  local domain="$1"
  local key="$2"
  [[ -f "$BASELINE_FILE" ]] || return 1
  awk -F'\t' -v d="$domain" -v k="$key" '
    !/^#/ && $1 == d && $2 == k { found=1; exit }
    END { exit(found ? 0 : 1) }
  ' "$BASELINE_FILE"
}

normalize_defaults_type() {
  local raw="$1"
  case "$(to_lower "$raw")" in
    *boolean*|bool)    printf 'bool' ;;
    *integer*|int)     printf 'int' ;;
    *float*|real)      printf 'float' ;;
    *string*)          printf 'string' ;;
    *)                 printf 'string' ;;
  esac
}

record_baseline() {
  local domain="$1"
  local key="$2"
  local fallback_type="$3"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    return 0
  fi

  ensure_baseline_file
  if baseline_has_key "$domain" "$key"; then
    return 0
  fi

  local existed=0
  local dtype="$fallback_type"
  local val=""

  if command -v defaults >/dev/null 2>&1; then
    local read_out=""
    if read_out="$(defaults read "$domain" "$key" 2>/dev/null)"; then
      existed=1
      val="$(printf '%s' "$read_out" | tr '\r\n\t' '   ')"
      local type_out=""
      if type_out="$(defaults read-type "$domain" "$key" 2>/dev/null)"; then
        dtype="$(normalize_defaults_type "$type_out")"
      fi
    fi
  fi

  printf '%s\t%s\t%s\t%s\t%s\n' "$domain" "$key" "$existed" "$dtype" "$val" >> "$BASELINE_FILE"
}

mark_restart_for_domain() {
  local domain="$1"
  case "$domain" in
    com.apple.dock)            RESTART_DOCK=1 ;;
    com.apple.finder)          RESTART_FINDER=1 ;;
    com.apple.screencapture)   RESTART_SYSUI=1 ;;
    com.apple.desktopservices) RESTART_FINDER=1 ;;
    NSGlobalDomain)            RESTART_FINDER=1 ;;
  esac
}

set_default() {
  local domain="$1"
  local key="$2"
  local dtype="$3"
  local value="$4"
  local label="$5"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    info "[DRY-RUN] defaults write ${domain} \"${key}\" -${dtype} \"${value}\" (${label})"
    return 0
  fi

  if ! command -v defaults >/dev/null 2>&1; then
    warn "defaults command not found; skipping ${domain} ${key}"
    return 0
  fi

  record_baseline "$domain" "$key" "$dtype"
  defaults write "$domain" "$key" "-${dtype}" "$value"
  mark_restart_for_domain "$domain"
  ok "Set ${domain} ${key} = ${value} (${label})"
}

restart_affected_services() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    info "[DRY-RUN] Would restart affected macOS UI services if changed (Dock/Finder/SystemUIServer)"
    return 0
  fi

  if ! command -v killall >/dev/null 2>&1; then
    return 0
  fi

  if [[ "$RESTART_DOCK" -eq 1 ]]; then
    killall Dock 2>/dev/null || true
    ok "Restarted Dock"
  fi
  if [[ "$RESTART_FINDER" -eq 1 ]]; then
    killall Finder 2>/dev/null || true
    ok "Restarted Finder"
  fi
  if [[ "$RESTART_SYSUI" -eq 1 ]]; then
    killall SystemUIServer 2>/dev/null || true
    ok "Restarted SystemUIServer"
  fi
}

# ---- Tweak Categories ----

apply_perf_tweaks() {
  info "--- Category 1: Performance & UI Speed ---"
  set_default "com.apple.dock" "autohide-delay" "float" "0" "Remove Dock auto-hide delay"
  set_default "com.apple.dock" "autohide-time-modifier" "float" "0.15" "Faster Dock show/hide animation"
  set_default "NSGlobalDomain" "NSAutomaticWindowAnimationsEnabled" "bool" "false" "Disable window open/close animations"
  set_default "NSGlobalDomain" "com.apple.springing.delay" "float" "0" "Remove Finder spring-loading delay"
  set_default "NSGlobalDomain" "KeyRepeat" "int" "2" "Fast keyboard repeat rate"
  set_default "NSGlobalDomain" "InitialKeyRepeat" "int" "15" "Short initial keyboard repeat delay"
  set_default "NSGlobalDomain" "ApplePressAndHoldEnabled" "bool" "false" "Disable press-and-hold accent popup for coding"
  set_default "NSGlobalDomain" "NSNavPanelExpandedStateForSaveMode" "bool" "true" "Expand Save dialog by default"
  set_default "NSGlobalDomain" "NSNavPanelExpandedStateForSaveMode2" "bool" "true" "Expand Save dialog v2 by default"
  set_default "NSGlobalDomain" "PMPrintingExpandedStateForPrint" "bool" "true" "Expand Print dialog by default"
  set_default "NSGlobalDomain" "PMPrintingExpandedStateForPrint2" "bool" "true" "Expand Print dialog v2 by default"
}

apply_finder_tweaks() {
  info "--- Category 2: Finder & Screenshots ---"
  local ss_dir="$HOME/Desktop/Screenshots"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    info "[DRY-RUN] mkdir -p \"${ss_dir}\""
  else
    mkdir -p "$ss_dir"
  fi

  set_default "NSGlobalDomain" "AppleShowAllExtensions" "bool" "true" "Show all filename extensions"
  set_default "com.apple.finder" "ShowPathbar" "bool" "true" "Show Finder path bar"
  set_default "com.apple.finder" "ShowStatusBar" "bool" "true" "Show Finder status bar"
  set_default "com.apple.finder" "_FXSortFoldersFirst" "bool" "true" "Keep folders on top in Finder"
  set_default "com.apple.desktopservices" "DSDontWriteNetworkStores" "bool" "true" "Avoid .DS_Store on network volumes"
  set_default "com.apple.desktopservices" "DSDontWriteUSBStores" "bool" "true" "Avoid .DS_Store on USB volumes"
  set_default "com.apple.screencapture" "type" "string" "png" "Save screenshots as PNG"
  set_default "com.apple.screencapture" "disable-shadow" "bool" "true" "Disable drop shadow on window screenshots"
  set_default "com.apple.screencapture" "location" "string" "$ss_dir" "Save screenshots to ~/Desktop/Screenshots"
}

apply_privacy_tweaks() {
  info "--- Category 3: Privacy & Telemetry ---"
  set_default "com.apple.assistant.support" "Siri Data Sharing Opt-In Status" "int" "2" "Opt out of Siri analytics sharing"
  set_default "com.apple.Siri" "StatusMenuVisible" "bool" "false" "Hide Siri from menu bar"
  set_default "com.apple.Siri" "UserHasDeclinedEnable" "bool" "true" "Disable Siri enable prompts"
  set_default "com.apple.lookup.shared" "LookupSuggestionsDisabled" "bool" "true" "Disable Look Up & Spotlight web suggestions"
  set_default "com.apple.CrashReporter" "DialogType" "string" "none" "Disable Crash Reporter popup dialog"
}

clean_dir_contents() {
  local target="$1"
  local desc="$2"

  if [[ ! -d "$target" ]]; then
    info "Skip cleanup (${desc}): ${target} not present"
    return 0
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    info "[DRY-RUN] Would clear safe user-level cache: ${target} (${desc})"
    return 0
  fi

  find "$target" -mindepth 1 -maxdepth 1 -exec rm -rf {} + 2>/dev/null || true
  ok "Cleared ${desc} (${target})"
}

apply_cleanup() {
  info "--- Category 4: Safe User-Level Cleanup ---"
  if [[ -n "$BREW_BIN" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      info "[DRY-RUN] ${BREW_BIN} cleanup --prune=all"
    else
      "$BREW_BIN" cleanup --prune=all >/dev/null 2>&1 || true
      ok "Cleaned Homebrew cache via ${BREW_BIN}"
    fi
  else
    clean_dir_contents "$HOME/Library/Caches/Homebrew" "Homebrew cache directory"
  fi

  clean_dir_contents "$HOME/Library/Developer/Xcode/DerivedData" "Xcode DerivedData"
  clean_dir_contents "$HOME/Library/Caches/com.apple.helpd" "macOS Help cache"
  clean_dir_contents "$HOME/Library/Logs/DiagnosticReports" "User DiagnosticReports logs"
}

apply_dev_tools() {
  info "--- Category 5: Dev & CLI Tools (Homebrew: ${BREW_PREFIX}) ---"

  if [[ -z "$BREW_BIN" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      info "[DRY-RUN] Homebrew not found at ${BREW_PREFIX}/bin/brew; would prompt to install Homebrew and packages: ${DEV_PACKAGES[*]}"
      return 0
    fi
    warn "Homebrew not found at ${BREW_PREFIX}/bin/brew (or PATH). Install Homebrew from https://brew.sh and re-run."
    return 0
  fi

  info "Using Homebrew: ${BREW_BIN} (prefix: ${BREW_PREFIX})"
  local installed_list=""
  installed_list="$("$BREW_BIN" list --formula 2>/dev/null || true)"

  local to_install=()
  local pkg=""
  for pkg in "${DEV_PACKAGES[@]}"; do
    if printf '%s\n' "$installed_list" | grep -qx "$pkg"; then
      info "Already installed: ${pkg}"
    else
      to_install+=("$pkg")
    fi
  done

  if [[ ${#to_install[@]} -eq 0 ]]; then
    ok "All Dev & CLI packages are already installed."
    return 0
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    info "[DRY-RUN] ${BREW_BIN} install ${to_install[*]}"
    return 0
  fi

  "$BREW_BIN" install "${to_install[@]}"
  ok "Installed via Homebrew: ${to_install[*]}"
}

# ---- Status & Restore ----

read_default_brief() {
  local domain="$1"
  local key="$2"
  if command -v defaults >/dev/null 2>&1; then
    local val=""
    if val="$(defaults read "$domain" "$key" 2>/dev/null)"; then
      printf '%s' "$val" | tr '\r\n' '  '
    else
      printf '<unset>'
    fi
  else
    printf '<unavailable>'
  fi
}

show_status() {
  printf '=== SuperTweaker for macOS v%s | Status ===\n' "$VERSION"
  printf 'OS:               %s %s (%s)\n' "$MACOS_PRODUCT" "$MACOS_VERSION" "$DETECTED_OS"
  printf 'Architecture:     %s\n' "$ARCH_LABEL"
  printf 'Homebrew prefix:  %s\n' "$BREW_PREFIX"
  if [[ -n "$BREW_BIN" ]]; then
    printf 'Homebrew binary:  %s\n' "$BREW_BIN"
  else
    printf 'Homebrew binary:  not installed\n'
  fi

  if [[ -f "$BASELINE_FILE" ]]; then
    local count
    count="$(awk '!/^#/ && NF>=3 {c++} END {print c+0}' "$BASELINE_FILE")"
    printf 'Baseline backup:  %s (%s saved keys)\n' "$BASELINE_FILE" "$count"
  else
    printf 'Baseline backup:  none yet\n'
  fi

  printf '\nKey macOS settings:\n'
  printf '  Dock autohide-delay:            %s\n' "$(read_default_brief com.apple.dock autohide-delay)"
  printf '  KeyRepeat:                      %s\n' "$(read_default_brief NSGlobalDomain KeyRepeat)"
  printf '  AppleShowAllExtensions:         %s\n' "$(read_default_brief NSGlobalDomain AppleShowAllExtensions)"
  printf '  Finder ShowPathbar:             %s\n' "$(read_default_brief com.apple.finder ShowPathbar)"
  printf '  Finder _FXSortFoldersFirst:     %s\n' "$(read_default_brief com.apple.finder _FXSortFoldersFirst)"
  printf '  Screenshots type:               %s\n' "$(read_default_brief com.apple.screencapture type)"
  printf '  Screenshots disable-shadow:     %s\n' "$(read_default_brief com.apple.screencapture disable-shadow)"
  printf '  CrashReporter DialogType:       %s\n' "$(read_default_brief com.apple.CrashReporter DialogType)"
}

restore_baseline() {
  if [[ ! -f "$BASELINE_FILE" ]]; then
    warn "No baseline file found at ${BASELINE_FILE}. Nothing to restore."
    return 0
  fi

  if ! command -v defaults >/dev/null 2>&1; then
    fail "defaults command not found; cannot restore baseline."
  fi

  info "Restoring macOS defaults from ${BASELINE_FILE}..."
  local restored=0
  local line=""
  while IFS= read -r line || [[ -n "$line" ]]; do
    case "$line" in
      ""|\#*) continue ;;
    esac

    local domain key existed dtype val
    IFS="$(printf '\t')" read -r domain key existed dtype val <<EOF
$line
EOF
    [[ -n "$domain" && -n "$key" ]] || continue

    if [[ "$existed" == "0" ]]; then
      if [[ "$DRY_RUN" -eq 1 ]]; then
        info "[DRY-RUN] defaults delete ${domain} \"${key}\""
      else
        defaults delete "$domain" "$key" 2>/dev/null || true
        mark_restart_for_domain "$domain"
        ok "Deleted ${domain} ${key} (was unset before SuperTweaker)"
      fi
    else
      local rtype="$dtype"
      [[ -n "$rtype" ]] || rtype="string"
      if [[ "$DRY_RUN" -eq 1 ]]; then
        info "[DRY-RUN] defaults write ${domain} \"${key}\" -${rtype} \"${val}\""
      else
        defaults write "$domain" "$key" "-${rtype}" "$val"
        mark_restart_for_domain "$domain"
        ok "Restored ${domain} ${key} = ${val} (-${rtype})"
      fi
    fi
    restored=$((restored + 1))
  done < "$BASELINE_FILE"

  restart_affected_services
  ok "Restore complete (${restored} keys processed)."
}

# ---- Interactive Checkbox Menu ----

box_mark() {
  if [[ "$1" -eq 1 ]]; then
    printf '[x]'
  else
    printf '[ ]'
  fi
}

interactive_menu() {
  if [[ -z "$PRESET" ]]; then
    apply_preset_selection "safe"
  fi

  while true; do
    printf '\n=== SuperTweaker for macOS v%s ===\n' "$VERSION"
    printf 'System: %s %s | Arch: %s | Homebrew: %s\n' "$MACOS_PRODUCT" "$MACOS_VERSION" "$ARCH_LABEL" "$BREW_PREFIX"
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf 'Mode:   DRY-RUN (preview only, no changes)\n'
    else
      printf 'Mode:   LIVE (reversible via --restore)\n'
    fi
    printf '\nCategories (enter number to toggle):\n'
    printf '  1. %s Performance & UI Speed (Dock, animations, key repeat, dialogs)\n' "$(box_mark "$SEL_PERF")"
    printf '  2. %s Finder & Screenshots (extensions, path/status bar, PNG, no .DS_Store)\n' "$(box_mark "$SEL_FINDER")"
    printf '  3. %s Privacy & Telemetry (Siri analytics, Look Up, CrashReporter)\n' "$(box_mark "$SEL_PRIVACY")"
    printf '  4. %s Safe User-Level Cleanup (Homebrew cache, Xcode DerivedData, logs)\n' "$(box_mark "$SEL_CLEANUP")"
    printf '  5. %s Dev & CLI Tools via Homebrew (git, ripgrep, fd, fzf, htop, jq, wget)\n' "$(box_mark "$SEL_DEV")"
    printf '\nPresets & Actions:\n'
    printf '  [s] Preset: safe   [d] Preset: dev   [f] Preset: full\n'
    printf '  [p] Toggle Dry-Run [t] Status        [r] Restore baseline\n'
    printf '  [a] Apply selected [q] Quit\n'
    printf '> '

    local choice=""
    IFS= read -r choice || exit 0
    case "$(to_lower "$choice")" in
      1) SEL_PERF=$((1 - SEL_PERF)) ;;
      2) SEL_FINDER=$((1 - SEL_FINDER)) ;;
      3) SEL_PRIVACY=$((1 - SEL_PRIVACY)) ;;
      4) SEL_CLEANUP=$((1 - SEL_CLEANUP)) ;;
      5) SEL_DEV=$((1 - SEL_DEV)) ;;
      s) apply_preset_selection "safe" ;;
      d) apply_preset_selection "dev" ;;
      f) apply_preset_selection "full" ;;
      p) DRY_RUN=$((1 - DRY_RUN)) ;;
      t) show_status ;;
      r) restore_baseline ;;
      a) break ;;
      q) exit 0 ;;
      *) printf 'Invalid option: %s\n' "$choice" ;;
    esac
  done
}

# ---- Argument Parsing ----

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --dry-run|-n)
        DRY_RUN=1
        ;;
      --preset)
        [[ $# -ge 2 ]] || fail "--preset requires an argument (safe|dev|full)"
        shift
        PRESET="$1"
        ;;
      --preset=*)
        PRESET="${1#*=}"
        ;;
      --restore)
        ACTION="restore"
        ;;
      --status)
        ACTION="status"
        ;;
      --non-interactive|--yes|-y)
        NON_INTERACTIVE=1
        ;;
      --sim-arch)
        [[ $# -ge 2 ]] || fail "--sim-arch requires an argument (arm64|x86_64)"
        shift
        SIM_ARCH="$1"
        ;;
      --sim-arch=*)
        SIM_ARCH="${1#*=}"
        ;;
      --version|-V)
        printf 'SuperTweaker macOS v%s\n' "$VERSION"
        exit 0
        ;;
      --help|-h)
        usage
        exit 0
        ;;
      *)
        fail "Unknown argument: $1 (try --help)"
        ;;
    esac
    shift
  done
}

main() {
  parse_args "$@"
  detect_environment

  if [[ "$ACTION" == "status" ]]; then
    show_status
    exit 0
  fi

  if [[ "$ACTION" == "restore" ]]; then
    restore_baseline
    exit 0
  fi

  if [[ -n "$PRESET" ]]; then
    apply_preset_selection "$PRESET"
  fi

  if [[ "$NON_INTERACTIVE" -eq 0 && -z "$PRESET" ]]; then
    interactive_menu
  elif [[ -z "$PRESET" ]]; then
    apply_preset_selection "safe"
  fi

  info "SuperTweaker for macOS v${VERSION} | ${MACOS_PRODUCT} ${MACOS_VERSION} | ${ARCH_LABEL} | Homebrew: ${BREW_PREFIX}"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    info "Running in DRY-RUN mode — no changes will be written."
  fi

  local ran_any=0
  if [[ "$SEL_PERF" -eq 1 ]]; then
    apply_perf_tweaks
    ran_any=1
  fi
  if [[ "$SEL_FINDER" -eq 1 ]]; then
    apply_finder_tweaks
    ran_any=1
  fi
  if [[ "$SEL_PRIVACY" -eq 1 ]]; then
    apply_privacy_tweaks
    ran_any=1
  fi
  if [[ "$SEL_DEV" -eq 1 ]]; then
    apply_dev_tools
    ran_any=1
  fi
  if [[ "$SEL_CLEANUP" -eq 1 ]]; then
    apply_cleanup
    ran_any=1
  fi

  if [[ "$ran_any" -eq 0 ]]; then
    info "No categories selected. Nothing to do."
    exit 0
  fi

  restart_affected_services
  ok "SuperTweaker macOS completed."
}

main "$@"
