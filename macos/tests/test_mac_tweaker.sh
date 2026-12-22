#!/usr/bin/env bash
# Sandbox test suite for SuperTweaker macOS module
# Uses mocked uname, sw_vers, defaults, killall, brew in a temporary PATH & HOME.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TWEAKER="$REPO_ROOT/macos/mac-tweaker.sh"
UNINSTALLER="$REPO_ROOT/macos/uninstall.sh"
BOOST_SH="$REPO_ROOT/boost.sh"

PASS=0
FAIL=0

assert_eq() {
  local expected="$1"
  local actual="$2"
  local msg="$3"
  if [[ "$expected" == "$actual" ]]; then
    PASS=$((PASS + 1))
    printf '[PASS] %s\n' "$msg"
  else
    FAIL=$((FAIL + 1))
    printf '[FAIL] %s (expected: %q, actual: %q)\n' "$msg" "$expected" "$actual" >&2
  fi
}

assert_contains() {
  local haystack="$1"
  local needle="$2"
  local msg="$3"
  if printf '%s' "$haystack" | grep -Fq -- "$needle"; then
    PASS=$((PASS + 1))
    printf '[PASS] %s\n' "$msg"
  else
    FAIL=$((FAIL + 1))
    printf '[FAIL] %s (missing: %q)\n' "$msg" "$needle" >&2
  fi
}

assert_not_contains() {
  local haystack="$1"
  local needle="$2"
  local msg="$3"
  if ! printf '%s' "$haystack" | grep -Fq -- "$needle"; then
    PASS=$((PASS + 1))
    printf '[PASS] %s\n' "$msg"
  else
    FAIL=$((FAIL + 1))
    printf '[FAIL] %s (unexpectedly found: %q)\n' "$msg" "$needle" >&2
  fi
}

assert_file_exists() {
  local path="$1"
  local msg="$2"
  if [[ -e "$path" || -L "$path" ]]; then
    PASS=$((PASS + 1))
    printf '[PASS] %s\n' "$msg"
  else
    FAIL=$((FAIL + 1))
    printf '[FAIL] %s (not found: %s)\n' "$msg" "$path" >&2
  fi
}

assert_file_missing() {
  local path="$1"
  local msg="$2"
  if [[ ! -e "$path" && ! -L "$path" ]]; then
    PASS=$((PASS + 1))
    printf '[PASS] %s\n' "$msg"
  else
    FAIL=$((FAIL + 1))
    printf '[FAIL] %s (still exists: %s)\n' "$msg" "$path" >&2
  fi
}

# ---- Test 1: Syntax & Bash 3.2 Compatibility ----
bash -n "$TWEAKER" && PASS=$((PASS + 1)) && printf '[PASS] bash -n macos/mac-tweaker.sh\n'
bash -n "$UNINSTALLER" && PASS=$((PASS + 1)) && printf '[PASS] bash -n macos/uninstall.sh\n'
bash -n "$BOOST_SH" && PASS=$((PASS + 1)) && printf '[PASS] bash -n boost.sh\n'

for f in "$TWEAKER" "$UNINSTALLER" "$BOOST_SH"; do
  if grep -En '(declare[[:space:]]+-[a-zA-Z]*[An]|mapfile|readarray|\$\{[^}]+(,,|\^\^)\}|\|\&|\&>>)' "$f"; then
    FAIL=$((FAIL + 1))
    printf '[FAIL] Bash 4+ syntax detected in %s\n' "$f" >&2
  else
    PASS=$((PASS + 1))
    printf '[PASS] Zero bash 4+ syntax in %s\n' "$(basename "$f")"
  fi
done

# ---- Build Isolated Sandbox ----
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

MOCK_BIN="$TMP_ROOT/mock-bin"
MOCK_HOME="$TMP_ROOT/home"
MOCK_STATE="$TMP_ROOT/mock-state"
mkdir -p "$MOCK_BIN" "$MOCK_HOME" "$MOCK_STATE"

DEFAULTS_DB="$MOCK_STATE/defaults.tsv"
KILLALL_LOG="$MOCK_STATE/killall.log"
BREW_LOG="$MOCK_STATE/brew.log"
UNAME_ARCH_FILE="$MOCK_STATE/uname_arch"
printf 'arm64\n' > "$UNAME_ARCH_FILE"
: > "$DEFAULTS_DB"
: > "$KILLALL_LOG"
: > "$BREW_LOG"

cat > "$MOCK_BIN/uname" <<'EOF'
#!/usr/bin/env bash
case "${1:--s}" in
  -s) printf 'Darwin\n' ;;
  -m) cat "$MOCK_UNAME_ARCH_FILE" ;;
  *)  printf 'Darwin\n' ;;
esac
EOF

cat > "$MOCK_BIN/sw_vers" <<'EOF'
#!/usr/bin/env bash
case "${1:-}" in
  -productName)    printf 'macOS\n' ;;
  -productVersion) printf '15.2\n' ;;
  *)               printf 'ProductName:\tmacOS\nProductVersion:\t15.2\n' ;;
esac
EOF

cat > "$MOCK_BIN/killall" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_KILLALL_LOG"
exit 0
EOF

cat > "$MOCK_BIN/brew" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_BREW_LOG"
if [[ "${1:-}" == "list" && "${2:-}" == "--formula" ]]; then
  printf 'git\n'
  exit 0
fi
exit 0
EOF

cat > "$MOCK_BIN/defaults" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
DB="$MOCK_DEFAULTS_DB"
cmd="${1:-}"
domain="${2:-}"
key="${3:-}"
case "$cmd" in
  read)
    line="$(awk -F'\t' -v d="$domain" -v k="$key" '$1==d && $2==k {print $4; found=1; exit} END {if(!found) exit 1}' "$DB")" || exit 1
    printf '%s\n' "$line"
    ;;
  read-type)
    t="$(awk -F'\t' -v d="$domain" -v k="$key" '$1==d && $2==k {print $3; found=1; exit} END {if(!found) exit 1}' "$DB")" || exit 1
    printf 'Type is %s\n' "$t"
    ;;
  write)
    flag="${4:-}"
    val="${5:-}"
    dtype="${flag#-}"
    tmp="$(mktemp)"
    awk -F'\t' -v d="$domain" -v k="$key" '!($1==d && $2==k)' "$DB" > "$tmp"
    printf '%s\t%s\t%s\t%s\n' "$domain" "$key" "$dtype" "$val" >> "$tmp"
    mv "$tmp" "$DB"
    ;;
  delete)
    tmp="$(mktemp)"
    awk -F'\t' -v d="$domain" -v k="$key" '!($1==d && $2==k)' "$DB" > "$tmp"
    mv "$tmp" "$DB"
    ;;
  *)
    exit 1
    ;;
esac
EOF

chmod +x "$MOCK_BIN/uname" "$MOCK_BIN/sw_vers" "$MOCK_BIN/killall" "$MOCK_BIN/brew" "$MOCK_BIN/defaults"

run_mocked() {
  HOME="$MOCK_HOME" \
  XDG_STATE_HOME="$MOCK_HOME/.local/state" \
  XDG_DATA_HOME="$MOCK_HOME/.local/share" \
  XDG_BIN_HOME="$MOCK_HOME/.local/bin" \
  MOCK_DEFAULTS_DB="$DEFAULTS_DB" \
  MOCK_KILLALL_LOG="$KILLALL_LOG" \
  MOCK_BREW_LOG="$BREW_LOG" \
  MOCK_UNAME_ARCH_FILE="$UNAME_ARCH_FILE" \
  PATH="$MOCK_BIN:/usr/bin:/bin" \
  "$@"
}

# ---- Test 2: --version and --help ----
ver_out="$(run_mocked "$TWEAKER" --version)"
assert_contains "$ver_out" "1.2.0" "--version prints 1.2.0"
help_out="$(run_mocked "$TWEAKER" --help)"
assert_contains "$help_out" "--sim-arch" "--help documents --sim-arch"
assert_contains "$help_out" "--restore" "--help documents --restore"

# ---- Test 3: arm64 & x86_64 detection ----
printf 'arm64\n' > "$UNAME_ARCH_FILE"
st_arm="$(run_mocked "$TWEAKER" --status)"
assert_contains "$st_arm" "Apple Silicon (arm64)" "Detects arm64 via uname -m"
assert_contains "$st_arm" "/opt/homebrew" "arm64 maps to /opt/homebrew"

printf 'x86_64\n' > "$UNAME_ARCH_FILE"
st_x86="$(run_mocked "$TWEAKER" --status)"
assert_contains "$st_x86" "Intel (x86_64)" "Detects x86_64 via uname -m"
assert_contains "$st_x86" "/usr/local" "x86_64 maps to /usr/local"

st_sim_arm="$(run_mocked "$TWEAKER" --sim-arch arm64 --status)"
assert_contains "$st_sim_arm" "Apple Silicon (arm64)" "--sim-arch arm64 overrides arch"
assert_contains "$st_sim_arm" "/opt/homebrew" "--sim-arch arm64 maps to /opt/homebrew"

st_sim_x86="$(run_mocked "$TWEAKER" --sim-arch x86_64 --status)"
assert_contains "$st_sim_x86" "Intel (x86_64)" "--sim-arch x86_64 overrides arch"
assert_contains "$st_sim_x86" "/usr/local" "--sim-arch x86_64 maps to /usr/local"

# ---- Test 4: --dry-run presets safe/dev/full make zero mutations ----
printf 'arm64\n' > "$UNAME_ARCH_FILE"
mkdir -p "$MOCK_HOME/Library/Developer/Xcode/DerivedData/TestApp"
printf 'keep' > "$MOCK_HOME/Library/Developer/Xcode/DerivedData/TestApp/file.tmp"

for p in safe dev full; do
  dr_out="$(run_mocked "$TWEAKER" --dry-run --preset "$p" --non-interactive)"
  assert_contains "$dr_out" "DRY-RUN" "--dry-run --preset $p runs in dry-run mode"
done

assert_eq "0" "$(wc -l < "$DEFAULTS_DB" | tr -d ' ')" "Dry-run writes zero defaults"
assert_eq "0" "$(wc -l < "$KILLALL_LOG" | tr -d ' ')" "Dry-run calls zero killall"
assert_file_missing "$MOCK_HOME/.local/state/supertweaker/macos-baseline.tsv" "Dry-run creates no baseline file"
assert_file_exists "$MOCK_HOME/Library/Developer/Xcode/DerivedData/TestApp/file.tmp" "Dry-run deletes no cleanup files"
assert_not_contains "$(cat "$BREW_LOG")" "install" "Dry-run runs no brew install"
assert_not_contains "$(cat "$BREW_LOG")" "cleanup" "Dry-run runs no brew cleanup"

# ---- Test 5: Live apply + baseline + status + restore ----
: > "$BREW_LOG"
: > "$KILLALL_LOG"
# Seed two pre-existing defaults
printf 'com.apple.dock\tautohide-delay\tfloat\t0.5\n' > "$DEFAULTS_DB"
printf 'NSGlobalDomain\tKeyRepeat\tint\t6\n' >> "$DEFAULTS_DB"
mkdir -p "$MOCK_HOME/Library/Logs/DiagnosticReports"
printf 'crash' > "$MOCK_HOME/Library/Logs/DiagnosticReports/app.ips"

apply_out="$(run_mocked "$TWEAKER" --preset full --non-interactive)"
assert_contains "$apply_out" "SuperTweaker macOS completed." "Live --preset full completes"
assert_file_exists "$MOCK_HOME/.local/state/supertweaker/macos-baseline.tsv" "Baseline TSV created"
assert_file_exists "$MOCK_HOME/Desktop/Screenshots" "Screenshots directory created"
assert_file_missing "$MOCK_HOME/Library/Developer/Xcode/DerivedData/TestApp" "Xcode DerivedData cleared in full preset"
assert_file_missing "$MOCK_HOME/Library/Logs/DiagnosticReports/app.ips" "DiagnosticReports cleared in full preset"

assert_eq "0" "$(run_mocked defaults read com.apple.dock autohide-delay)" "Dock autohide-delay set to 0"
assert_eq "2" "$(run_mocked defaults read NSGlobalDomain KeyRepeat)" "KeyRepeat set to 2"
assert_eq "true" "$(run_mocked defaults read NSGlobalDomain AppleShowAllExtensions)" "AppleShowAllExtensions set to true"
assert_eq "png" "$(run_mocked defaults read com.apple.screencapture type)" "Screenshots type set to png"
assert_eq "none" "$(run_mocked defaults read com.apple.CrashReporter DialogType)" "CrashReporter DialogType set to none"

brew_calls="$(cat "$BREW_LOG")"
assert_contains "$brew_calls" "install ripgrep fd fzf htop jq wget" "brew install installs missing CLI tools (skipping git)"
assert_contains "$brew_calls" "cleanup --prune=all" "brew cleanup runs in full preset"

killall_calls="$(cat "$KILLALL_LOG")"
assert_contains "$killall_calls" "Dock" "killall Dock called"
assert_contains "$killall_calls" "Finder" "killall Finder called"
assert_contains "$killall_calls" "SystemUIServer" "killall SystemUIServer called"

st_after="$(run_mocked "$TWEAKER" --status)"
assert_contains "$st_after" "saved keys" "--status shows saved baseline keys"
assert_contains "$st_after" "Screenshots type:               png" "--status shows applied screenshot type"

# Restore and verify rollback
: > "$KILLALL_LOG"
restore_out="$(run_mocked "$TWEAKER" --restore)"
assert_contains "$restore_out" "Restore complete" "--restore completes"
assert_eq "0.5" "$(run_mocked defaults read com.apple.dock autohide-delay)" "Dock autohide-delay restored to 0.5"
assert_eq "6" "$(run_mocked defaults read NSGlobalDomain KeyRepeat)" "KeyRepeat restored to 6"
if run_mocked defaults read com.apple.CrashReporter DialogType >/dev/null 2>&1; then
  FAIL=$((FAIL + 1))
  printf '[FAIL] Previously-unset key DialogType should have been deleted on restore\n' >&2
else
  PASS=$((PASS + 1))
  printf '[PASS] Previously-unset key DialogType deleted on restore\n'
fi
assert_contains "$(cat "$KILLALL_LOG")" "Dock" "--restore restarts Dock"
assert_contains "$(cat "$KILLALL_LOG")" "Finder" "--restore restarts Finder"

# ---- Test 6: boost.sh dispatch on mocked Darwin ----
boost_out="$(run_mocked "$BOOST_SH" --version)"
assert_contains "$boost_out" "SuperTweaker macOS v1.2.0" "boost.sh dispatches Darwin to macos/mac-tweaker.sh"

# ---- Test 7: macos/uninstall.sh ----
mkdir -p "$MOCK_HOME/.local/bin" "$MOCK_HOME/.local/share/supertweaker"
ln -s "$BOOST_SH" "$MOCK_HOME/.local/bin/supertweaker"
printf 'installed' > "$MOCK_HOME/.local/share/supertweaker/marker"
uninst_out="$(run_mocked "$UNINSTALLER" --restore --non-interactive)"
assert_contains "$uninst_out" "uninstall complete" "uninstall.sh completes cleanly"
assert_file_missing "$MOCK_HOME/.local/bin/supertweaker" "uninstall.sh removes ~/.local/bin/supertweaker"
assert_file_missing "$MOCK_HOME/.local/share/supertweaker" "uninstall.sh removes ~/.local/share/supertweaker"

printf '\n=== Summary: %d passed, %d failed ===\n' "$PASS" "$FAIL"
[[ "$FAIL" -eq 0 ]]
