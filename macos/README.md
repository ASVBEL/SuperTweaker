# SuperTweaker for macOS

Safe, reversible, preset-driven macOS system tweaker, cleaner, and developer toolkit for **Apple Silicon (`arm64`)** and **Intel (`x86_64`)** Macs (macOS 12 Monterey through macOS 15 Sequoia+).

Works out of the box with stock macOS `/bin/bash` **3.2** — zero extra dependencies required.

## Quick Start

```bash
# Interactive checkbox menu (or auto-dispatched via ./boost.sh on macOS)
./boost.sh
./macos/mac-tweaker.sh

# Preview changes without modifying anything
./macos/mac-tweaker.sh --dry-run --preset safe --non-interactive

# Apply presets
./macos/mac-tweaker.sh --preset safe --non-interactive
./macos/mac-tweaker.sh --preset dev --non-interactive
./macos/mac-tweaker.sh --preset full --non-interactive

# Check status or roll back every modified default
./macos/mac-tweaker.sh --status
./macos/mac-tweaker.sh --restore
```

## Architecture Support

- **Apple Silicon (`arm64`)**: automatically uses `/opt/homebrew`
- **Intel (`x86_64`)**: automatically uses `/usr/local`
- **Simulation**: preview either architecture with `--sim-arch arm64` or `--sim-arch x86_64`

## Categories

1. **Performance & UI Speed** — faster Dock hide/show animations, disable window animations & spring-loading delay, fast key repeat, disable press-and-hold accent popup for coding, expand Save & Print dialogs by default.
2. **Finder & Screenshots** — show filename extensions, path bar & status bar, keep folders on top, avoid `.DS_Store` on network & USB drives, save screenshots as PNG without drop shadow to `~/Desktop/Screenshots`.
3. **Privacy & Telemetry** — disable Siri analytics/suggestions telemetry defaults, hide Siri menu bar icon, disable Crash Reporter popup dialog.
4. **Safe User-Level Cleanup** — optional cleanup of Homebrew cache, Xcode `DerivedData`, macOS Help cache, and user DiagnosticReports logs (skipped in `--dry-run`, enabled only in `full` preset or interactive toggle).
5. **Dev & CLI Tools (Homebrew)** — installs `git`, `ripgrep`, `fd`, `fzf`, `htop`, `jq`, `wget` using the architecture-appropriate Homebrew prefix.

## Backup, Restore & Uninstall

- Prior `defaults` values are backed up to `~/.local/state/supertweaker/macos-baseline.tsv` before any change.
- Run `./macos/mac-tweaker.sh --restore` to revert every modified setting and restart only affected macOS UI services (`Dock`, `Finder`, `SystemUIServer`).
- Run `./macos/uninstall.sh` (add `--restore` to roll back settings first) to remove `~/.local/bin/supertweaker` and `~/.local/share/supertweaker`.

## Tests

```bash
./macos/tests/test_mac_tweaker.sh
```
