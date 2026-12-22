#!/usr/bin/env bash
# Automated sandbox test suite for linux-boost.sh and uninstall.sh
# Simulates Ubuntu, Debian, Linux Mint, and Arch Linux with mocked binaries.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT_DIR/linux-boost.sh"
UNINSTALL="$ROOT_DIR/uninstall.sh"

PASS=0
FAIL=0

assert_eq() {
  local expected="$1" actual="$2" msg="$3"
  if [[ "$expected" == "$actual" ]]; then
    echo "  [PASS] $msg"
    (( PASS += 1 ))
  else
    echo "  [FAIL] $msg (expected='$expected', actual='$actual')" >&2
    (( FAIL += 1 ))
  fi
}

assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if [[ "$haystack" == *"$needle"* ]]; then
    echo "  [PASS] $msg"
    (( PASS += 1 ))
  else
    echo "  [FAIL] $msg (missing '$needle')" >&2
    (( FAIL += 1 ))
  fi
}

assert_not_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if [[ "$haystack" != *"$needle"* ]]; then
    echo "  [PASS] $msg"
    (( PASS += 1 ))
  else
    echo "  [FAIL] $msg (unexpected '$needle')" >&2
    (( FAIL += 1 ))
  fi
}

setup_sandbox() {
  local distro="$1"
  SANDBOX="$(mktemp -d)"
  MOCK_BIN="$SANDBOX/bin"
  MOCK_LOG="$SANDBOX/commands.log"
  MOCK_HOME="$SANDBOX/home"
  MOCK_SYSCTL="$SANDBOX/sysctl.d"
  MOCK_OS="$SANDBOX/os-release"
  MOCK_GSETTINGS_DB="$SANDBOX/gsettings.db"

  mkdir -p "$MOCK_BIN" "$MOCK_HOME/.cache/thumbnails" "$MOCK_HOME/.local/share/Trash/files" "$MOCK_HOME/.local/share/Trash/info" "$MOCK_HOME/.local/bin" "$MOCK_SYSCTL"
  touch "$MOCK_LOG"
  echo "thumb" > "$MOCK_HOME/.cache/thumbnails/a.png"
  echo "trash" > "$MOCK_HOME/.local/share/Trash/files/old.txt"
  echo "export USER_CUSTOM_LINE=1" > "$MOCK_HOME/.bashrc"
  echo "export USER_ZSH_LINE=1" > "$MOCK_HOME/.zshrc"

  case "$distro" in
    ubuntu) printf 'ID=ubuntu\nID_LIKE=debian\n' > "$MOCK_OS" ;;
    debian) printf 'ID=debian\n' > "$MOCK_OS" ;;
    mint)   printf 'ID=linuxmint\nID_LIKE="ubuntu debian"\n' > "$MOCK_OS" ;;
    arch)   printf 'ID=arch\n' > "$MOCK_OS" ;;
  esac

  cat > "$MOCK_BIN/apt-get" <<'EOF'
#!/usr/bin/env bash
echo "apt-get $*" >> "$MOCK_LOG"
if [[ "${MOCK_FAIL_APT:-0}" -eq 1 ]]; then exit 42; fi
exit 0
EOF

  cat > "$MOCK_BIN/pacman" <<'EOF'
#!/usr/bin/env bash
echo "pacman $*" >> "$MOCK_LOG"
if [[ "$1" == "-Qtdq" ]]; then
  printf "%s\n" "${MOCK_ORPHANS:-}"
  exit 0
fi
if [[ "${MOCK_FAIL_PACMAN:-0}" -eq 1 ]]; then exit 43; fi
exit 0
EOF

  cat > "$MOCK_BIN/journalctl" <<'EOF'
#!/usr/bin/env bash
echo "journalctl $*" >> "$MOCK_LOG"
exit 0
EOF

  cat > "$MOCK_BIN/systemctl" <<'EOF'
#!/usr/bin/env bash
echo "systemctl $*" >> "$MOCK_LOG"
if [[ "$1" == "is-enabled" ]]; then
  echo "disabled"
  exit 1
fi
exit 0
EOF

  cat > "$MOCK_BIN/sysctl" <<'EOF'
#!/usr/bin/env bash
echo "sysctl $*" >> "$MOCK_LOG"
exit 0
EOF

  cat > "$MOCK_BIN/gsettings" <<'EOF'
#!/usr/bin/env bash
echo "gsettings $*" >> "$MOCK_LOG"
if [[ "$1" == "list-schemas" ]]; then
  echo "org.gnome.desktop.interface"
  exit 0
elif [[ "$1" == "get" ]]; then
  grep "^$2|$3=" "$MOCK_GSETTINGS_DB" 2>/dev/null | cut -d= -f2- || echo "false"
  exit 0
elif [[ "$1" == "set" ]]; then
  grep -v "^$2|$3=" "$MOCK_GSETTINGS_DB" 2>/dev/null > "$MOCK_GSETTINGS_DB.tmp" || true
  echo "$2|$3=$4" >> "$MOCK_GSETTINGS_DB.tmp"
  mv "$MOCK_GSETTINGS_DB.tmp" "$MOCK_GSETTINGS_DB"
  exit 0
fi
exit 0
EOF

  chmod +x "$MOCK_BIN"/*
  echo "org.gnome.desktop.interface|clock-show-seconds=false" > "$MOCK_GSETTINGS_DB"
  echo "org.gnome.desktop.interface|show-battery-percentage=false" >> "$MOCK_GSETTINGS_DB"

  export HOME="$MOCK_HOME"
  export MOCK_LOG
  export MOCK_GSETTINGS_DB
  export LINUX_BOOST_STATE_DIR="$MOCK_HOME/.linux-boost"
  export LINUX_BOOST_SYSCTL_DIR="$MOCK_SYSCTL"
  export LINUX_BOOST_OS_RELEASE="$MOCK_OS"
  export LINUX_BOOST_NO_SUDO=1
  export PATH="$MOCK_BIN:/usr/bin:/bin"
}

cleanup_sandbox() {
  [[ -n "${SANDBOX:-}" && -d "$SANDBOX" ]] && rm -rf "$SANDBOX"
}

echo "=== 1. Syntax checks ==="
bash -n "$SCRIPT" && echo "  [PASS] bash -n linux-boost.sh" && (( PASS += 1 ))
bash -n "$UNINSTALL" && echo "  [PASS] bash -n uninstall.sh" && (( PASS += 1 ))

echo "=== 2. Distro detection & dry-run across Ubuntu, Debian, Mint, Arch ==="
for d in ubuntu debian mint arch; do
  setup_sandbox "$d"
  out="$("$SCRIPT" --status)"
  assert_contains "$out" "Distro:       $d" "detects $d from os-release"
  dry="$("$SCRIPT" --dry-run --preset developer --yes)"
  assert_contains "$dry" "[dry-run]" "$d dry-run prints dry-run actions"
  assert_eq "0" "$(wc -l < "$MOCK_LOG" | tr -d ' ')" "$d dry-run invokes zero system commands"
  if [[ "$d" == "arch" ]]; then
    assert_contains "$dry" "pacman -S --needed --noconfirm base-devel" "arch maps build toolchain to base-devel"
    assert_contains "$dry" "pacman -S --needed --noconfirm ripgrep fd fzf" "arch maps fd-find to fd"
  else
    assert_contains "$dry" "apt-get install -y build-essential" "$d maps build toolchain to build-essential"
    assert_contains "$dry" "apt-get install -y ripgrep fd-find fzf" "$d maps fd to fd-find"
  fi
  cleanup_sandbox
done

echo "=== 3. Full apply, idempotent re-run preserving baseline, and full restore (Ubuntu) ==="
setup_sandbox "ubuntu"
git config --global init.defaultBranch legacy-master

apply1="$("$SCRIPT" --preset full --yes)"
assert_contains "$apply1" "failed=0" "Ubuntu full preset apply has 0 failures"
assert_eq "1" "$([[ -f "$MOCK_SYSCTL/99-linux-boost.conf" ]] && echo 1 || echo 0)" "sysctl drop-in created"
assert_contains "$(cat "$MOCK_SYSCTL/99-linux-boost.conf")" "vm.swappiness = 10" "swappiness written"
assert_contains "$(cat "$MOCK_SYSCTL/99-linux-boost.conf")" "fs.inotify.max_user_watches = 524288" "inotify written"
assert_eq "0" "$(find "$MOCK_HOME/.cache/thumbnails" -mindepth 1 | wc -l | tr -d ' ')" "thumbnails cleaned"
assert_eq "1" "$([[ -f "$MOCK_HOME/.local/share/Trash/files/old.txt" ]] && echo 1 || echo 0)" "Trash untouched by full preset (opt-in)"
assert_contains "$(cat "$MOCK_HOME/.bashrc")" "# >>> linux-boost >>>" ".bashrc has marker block"
assert_contains "$(cat "$MOCK_HOME/.bashrc")" "export USER_CUSTOM_LINE=1" ".bashrc preserved user line"
assert_eq "main" "$(git config --global --get init.defaultBranch)" "git defaultBranch set to main"

# User adds another custom line AFTER first run
echo "export USER_ADDED_LATER=1" >> "$MOCK_HOME/.bashrc"
baseline_ts="$(grep '^created_at=' "$MOCK_HOME/.linux-boost/baseline/created.marker")"

# Re-run must NOT overwrite baseline
"$SCRIPT" --preset full --yes >/dev/null
assert_eq "$baseline_ts" "$(grep '^created_at=' "$MOCK_HOME/.linux-boost/baseline/created.marker")" "re-run preserves original baseline timestamp"
assert_contains "$(cat "$MOCK_HOME/.linux-boost/baseline/git.tsv")" $'init.defaultBranch\tlegacy-master' "re-run preserves original git baseline"

# Restore must revert everything cleanly while keeping user lines
rest="$("$SCRIPT" --restore)"
assert_contains "$rest" "failed=0" "restore succeeded with 0 failures"
assert_eq "0" "$([[ -f "$MOCK_SYSCTL/99-linux-boost.conf" ]] && echo 1 || echo 0)" "sysctl drop-in removed on restore"
assert_not_contains "$(cat "$MOCK_HOME/.bashrc")" "# >>> linux-boost >>>" ".bashrc marker block stripped"
assert_contains "$(cat "$MOCK_HOME/.bashrc")" "export USER_CUSTOM_LINE=1" ".bashrc kept original user line"
assert_contains "$(cat "$MOCK_HOME/.bashrc")" "export USER_ADDED_LATER=1" ".bashrc kept user line added after tweak"
assert_eq "legacy-master" "$(git config --global --get init.defaultBranch)" "git defaultBranch restored to legacy-master"
assert_eq "false" "$(grep '^org.gnome.desktop.interface|clock-show-seconds=' "$MOCK_GSETTINGS_DB" | cut -d= -f2-)" "gsettings clock-show-seconds restored"
cleanup_sandbox

echo "=== 4. Arch orphan cleanup & error counting ==="
setup_sandbox "arch"
export MOCK_ORPHANS="oldpkg1 oldpkg2"
"$SCRIPT" --items clean_orphans --yes >/dev/null
assert_contains "$(cat "$MOCK_LOG")" "pacman -Rns --noconfirm oldpkg1 oldpkg2" "Arch removes listed orphans when explicitly selected"

export MOCK_FAIL_PACMAN=1
set +e
fail_out="$("$SCRIPT" --items clean_pkg_cache,opt_swappiness --yes 2>&1)"
fail_rc=$?
set -e
assert_eq "1" "$fail_rc" "non-zero exit code when a tweak fails"
assert_contains "$fail_out" "succeeded=1 skipped=0 failed=1" "accurate succeeded/skipped/failed counts"
cleanup_sandbox

echo "=== 5. Interactive menu smoke test ==="
setup_sandbox "debian"
menu_out="$(printf '1 12\nv\nq\n' | "$SCRIPT")"
assert_contains "$menu_out" "Selected: 2/17" "interactive toggle updates selection count"
assert_contains "$menu_out" "[dry-run] apt-get clean" "interactive preview runs dry-run"
cleanup_sandbox

echo "=== 6. Safe uninstall.sh validation ==="
setup_sandbox "ubuntu"
touch "$MOCK_HOME/.local/bin/linux-boost"
mkdir -p "$MOCK_HOME/.linux-boost"

set +e
bad_out="$(LINUX_BOOST_STATE_DIR="/tmp/outside-home/.linux-boost" "$UNINSTALL" --purge 2>&1)"
bad_rc=$?
set -e
assert_eq "1" "$bad_rc" "uninstall --purge refuses state path outside HOME"
assert_contains "$bad_out" "outside expected prefix" "uninstall explains path refusal"

"$UNINSTALL" >/dev/null
assert_eq "1" "$([[ -e "$MOCK_HOME/.local/bin/linux-boost" ]] && echo 1 || echo 0)" "uninstall leaves unrelated ~/.local/bin/linux-boost alone"
assert_eq "1" "$([[ -d "$MOCK_HOME/.linux-boost" ]] && echo 1 || echo 0)" "uninstall preserves state without --purge"

"$UNINSTALL" --purge >/dev/null
assert_eq "0" "$([[ -d "$MOCK_HOME/.linux-boost" ]] && echo 1 || echo 0)" "uninstall --purge removes state dir"
cleanup_sandbox

echo "=== 7. Review regressions: pacman, sudo guard, mktemp, sysctl baseline ==="
setup_sandbox "arch"
dry="$("$SCRIPT" --dry-run --preset developer --yes)"
assert_not_contains "$dry" "pacman -Sy" "Arch never uses partial-upgrade pacman -Sy"
assert_not_contains "$(cat "$SCRIPT")" "pacman -Sy" "linux-boost.sh contains no pacman -Sy"
cleanup_sandbox

setup_sandbox "ubuntu"
assert_not_contains "$(cat "$SCRIPT")" 'linux-boost-sysctl.$$' "sysctl temp file is not predictable (no $$)"
assert_contains "$(cat "$SCRIPT")" 'mktemp "${TMPDIR:-/tmp}/linux-boost-sysctl.XXXXXX"' "sysctl temp file created with mktemp"

assert_contains "$(cat "$SCRIPT")" 'refuse_sudo_invocation' "sudo guard function exists"
assert_contains "$(cat "$SCRIPT")" '"${SUDO_USER}" != "root"' "sudo guard checks SUDO_USER"
if command -v unshare >/dev/null 2>&1 && unshare -r true 2>/dev/null; then
  set +e
  r_out="$(unshare -r env SUDO_USER=box "$SCRIPT" --status 2>&1)"; r_rc=$?
  set -e
  assert_eq "2" "$r_rc" "running under sudo (root via SUDO_USER) is refused"
  assert_contains "$r_out" "Do not run linux-boost with sudo" "sudo refusal explains how to run"
  set +e
  r_out2="$(unshare -r env SUDO_USER=box LINUX_BOOST_ALLOW_SUDO=1 "$SCRIPT" --status 2>&1)"; r_rc2=$?
  set -e
  assert_eq "0" "$r_rc2" "LINUX_BOOST_ALLOW_SUDO=1 overrides sudo refusal"
  set +e
  u_out="$(unshare -r env SUDO_USER=box "$UNINSTALL" --purge 2>&1)"; u_rc=$?
  set -e
  assert_eq "2" "$u_rc" "uninstall.sh under sudo is refused"
else
  echo "  [SKIP] unshare -r unavailable; sudo guard checked statically only"
fi
cleanup_sandbox

setup_sandbox "ubuntu"
"$SCRIPT" --items opt_fstrim --yes >/dev/null
assert_eq "disabled" "$(cat "$MOCK_HOME/.linux-boost/baseline/fstrim.state")" "systemctl is-enabled disabled recorded exactly once"
assert_eq "1" "$(wc -l < "$MOCK_HOME/.linux-boost/baseline/fstrim.state" | tr -d ' ')" "fstrim baseline is a single line"
"$SCRIPT" --restore >/dev/null
cleanup_sandbox

setup_sandbox "ubuntu"
echo "# original pre-existing sysctl" > "$MOCK_SYSCTL/99-linux-boost.conf"
"$SCRIPT" --items opt_swappiness,opt_inotify --yes >/dev/null
assert_eq "existed=1" "$(cat "$MOCK_HOME/.linux-boost/baseline/sysctl.state")" "pre-existing sysctl drop-in recorded as existed=1"
assert_eq "1" "$([[ -f "$MOCK_HOME/.linux-boost/baseline/99-linux-boost.conf.orig" ]] && echo 1 || echo 0)" "original sysctl drop-in backed up to .orig"
rm -f "$MOCK_HOME/.linux-boost/baseline/99-linux-boost.conf.orig"
set +e
miss_out="$("$SCRIPT" --restore 2>&1)"; miss_rc=$?
set -e
assert_eq "1" "$([[ -f "$MOCK_SYSCTL/99-linux-boost.conf" ]] && echo 1 || echo 0)" "restore keeps existing sysctl file when existed=1 but .orig missing"
assert_contains "$miss_out" ".orig is missing" "restore reports missing .orig safely"
assert_eq "1" "$miss_rc" "restore exits non-zero when .orig missing"
cleanup_sandbox

echo "=== 8. Review regressions: rc symlinks, malformed markers, uninstall restore ==="
setup_sandbox "ubuntu"
mkdir -p "$MOCK_HOME/dotfiles"
echo "export DOTFILES_LINE=1" > "$MOCK_HOME/dotfiles/bashrc"
rm -f "$MOCK_HOME/.bashrc"
ln -s "$MOCK_HOME/dotfiles/bashrc" "$MOCK_HOME/.bashrc"
"$SCRIPT" --items ux_shell_rc --yes >/dev/null
assert_eq "1" "$([[ -L "$MOCK_HOME/.bashrc" ]] && echo 1 || echo 0)" "symlinked ~/.bashrc stays a symlink after apply"
assert_contains "$(cat "$MOCK_HOME/dotfiles/bashrc")" "# >>> linux-boost >>>" "marker block written into symlink target"
"$SCRIPT" --restore >/dev/null
assert_eq "1" "$([[ -L "$MOCK_HOME/.bashrc" ]] && echo 1 || echo 0)" "symlinked ~/.bashrc stays a symlink after restore"
assert_not_contains "$(cat "$MOCK_HOME/dotfiles/bashrc")" "# >>> linux-boost >>>" "marker block removed from symlink target on restore"
assert_contains "$(cat "$MOCK_HOME/dotfiles/bashrc")" "export DOTFILES_LINE=1" "symlink target keeps user content"
archived_count="$(find "$MOCK_HOME/.linux-boost" -maxdepth 1 -name 'baseline.restored-*' | wc -l | tr -d ' ')"
assert_eq "1" "$archived_count" "successful restore archives baseline dir"
cleanup_sandbox

setup_sandbox "ubuntu"
printf 'export USER_CUSTOM_LINE=1\n# >>> linux-boost >>>\nalias ll="ls -la"\nexport KEEP_ME_AFTER_MARKER=1\n' > "$MOCK_HOME/.bashrc"
cp "$MOCK_HOME/.bashrc" "$SANDBOX/bashrc.before"
set +e
mal_out="$("$SCRIPT" --items ux_shell_rc --yes 2>&1)"; mal_rc=$?
set -e
assert_eq "$(cat "$SANDBOX/bashrc.before")" "$(cat "$MOCK_HOME/.bashrc")" "unclosed marker block leaves ~/.bashrc untouched on apply"
assert_contains "$mal_out" "Malformed" "unclosed marker block reported as malformed"
assert_eq "1" "$mal_rc" "apply exits non-zero on malformed marker block"
cleanup_sandbox

setup_sandbox "ubuntu"
"$SCRIPT" --items ux_shell_rc,ux_git_defaults --yes >/dev/null
assert_contains "$(cat "$MOCK_HOME/.bashrc")" "# >>> linux-boost >>>" "marker present before uninstall --purge"
"$UNINSTALL" --purge >/dev/null
assert_not_contains "$(cat "$MOCK_HOME/.bashrc")" "# >>> linux-boost >>>" "uninstall --purge restores tweaks before purging"
assert_eq "0" "$([[ -d "$MOCK_HOME/.linux-boost/baseline" ]] && echo 1 || echo 0)" "uninstall --purge removes state after restore"
cleanup_sandbox

setup_sandbox "ubuntu"
"$SCRIPT" --items ux_shell_rc --yes >/dev/null
printf '\n# >>> linux-boost >>>\nbroken\n' >> "$MOCK_HOME/.bashrc"
set +e
pu_out="$("$UNINSTALL" --purge 2>&1)"; pu_rc=$?
set -e
assert_eq "1" "$pu_rc" "uninstall --purge aborts when restore fails"
assert_eq "1" "$([[ -d "$MOCK_HOME/.linux-boost/baseline" ]] && echo 1 || echo 0)" "baseline kept when restore before purge fails"
cleanup_sandbox

echo "=== 9. boost.sh launcher ==="
assert_contains "$(cat "$ROOT_DIR/../boost.sh")" "readlink -f" "boost.sh resolves symlinks"
mkdir -p /tmp/st-launch-test
ln -sf "$ROOT_DIR/../boost.sh" /tmp/st-launch-test/st-link
set +e
link_out="$(cd /tmp && /tmp/st-launch-test/st-link --status 2>&1)"; link_rc=$?
set -e
assert_eq "0" "$link_rc" "boost.sh works when invoked through a symlink from another directory"
rm -rf /tmp/st-launch-test

echo ""
echo "=== TEST RESULT: PASS=$PASS FAIL=$FAIL ==="
[[ "$FAIL" -eq 0 ]]
