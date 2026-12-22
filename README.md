# SuperTweaker

> Windows (`x86` / `x64` / `ARM64`) + Linux (`amd64` / `arm64` / `armv7`) + macOS (`Apple Silicon arm64` & `Intel x86_64`) in one repository.

All-in-one interactive checkbox-style system tweaker, junk cleaner, and developer setup toolkit for **Windows** (Windows 7 32-bit x86 through Windows 11 x64/ARM64), **Linux** (**Ubuntu**, **Debian**, **Linux Mint**, and **Arch Linux** on `amd64`/`arm64`/`armv7`), and **macOS** (macOS 12 Monterey through macOS 15 Sequoia+ on **Apple Silicon `arm64`** & **Intel `x86_64`**) — in **one single repository**.

## Pick Your OS / Выбери свою ОС

### Windows (Windows 7 x86/x64, 8, 8.1, 10, 11 x64 & ARM64)

Double-click **`boost.bat`** (or `windows\run.bat`), or run in PowerShell (compatible with **PowerShell 2.0, 5.1, and 7+**):

```powershell
git clone https://github.com/TeamOfCats/SuperTweaker.git
cd SuperTweaker
.\boost.bat                                                      # interactive OS launcher
.\windows\win-boost.ps1                                          # auto-detect OS & arch (x86/x64/ARM64)
.\windows\win-boost.ps1 -DryRun -Preset Developer                # preview without changes
.\windows\win-boost.ps1 -DryRun -SimOS Win7 -SimArch x86 -Preset Full  # preview Win 7 32-bit
.\windows\win-boost.ps1 -Restore                                 # exact rollback
```

### Linux (Ubuntu, Debian, Linux Mint, Arch Linux — `amd64` / `arm64` / `armv7`)

```bash
git clone https://github.com/TeamOfCats/SuperTweaker.git
cd SuperTweaker
./boost.sh                                      # pick distro or auto-detect
./linux/linux-boost.sh --dry-run --preset developer
./linux/linux-boost.sh --preset cleanup --yes
./linux/linux-boost.sh --restore                # exact rollback
```

### macOS (Apple Silicon `arm64` & Intel `x86_64`)

Works out of the box with stock macOS `/bin/bash` **3.2** (no extra dependencies):

```bash
git clone https://github.com/TeamOfCats/SuperTweaker.git
cd SuperTweaker
./boost.sh                                                      # auto-dispatches to macos/mac-tweaker.sh
./macos/mac-tweaker.sh --dry-run --preset safe --non-interactive
./macos/mac-tweaker.sh --preset dev --non-interactive           # Apple Silicon (/opt/homebrew) or Intel (/usr/local)
./macos/mac-tweaker.sh --status
./macos/mac-tweaker.sh --restore                                # exact rollback
```

## Что внутри (RU)

- **Один репозиторий под все ОС (Windows + Linux + macOS):** выбираешь свою систему (или скрипт определяет её сам) и отмечаешь галочками `[x]` / `[ ]` только то, что хочешь сделать со своим компьютером. Ничего не запускается без твоего выбора.
- **Windows (7 x86/x64 → 11 x64 / ARM64):**
  - Работает даже на встроенном в Windows 7 **PowerShell 2.0** (а также на PS 5.1 и 7+).
  - Неподходящие твики автоматически помечаются `[N/A]` и не ломают старую ОС.
  - На Windows 10/11 (x64 & ARM64) программы ставятся через `winget` с учётом архитектуры; на Windows 7/8/8.1 (x86/x64) подбираются совместимые официальные установщики.
- **Linux (Ubuntu, Debian, Linux Mint, Arch Linux — `amd64` / `arm64` / `armv7`):** автоопределение по `/etc/os-release` (`apt` / `pacman`), очистка кэшей, журналов и миниатюр, установка инструментов разработчика, оптимизация через `/etc/sysctl.d/99-linux-boost.conf`, алиасы в `~/.bashrc` / `~/.zshrc` строго в маркерном блоке и твики GNOME/Cinnamon.
- **macOS (Apple Silicon `arm64` и Intel `x86_64`):**
  - Полная совместимость со встроенным в macOS `/bin/bash` 3.2 (без сторонних зависимостей).
  - Автоопределение архитектуры (`arm64` → `/opt/homebrew`, `x86_64` → `/usr/local`), пресеты `safe` / `dev` / `full`, `--dry-run`, `--status` и точный откат `--restore` из `~/.local/state/supertweaker/macos-baseline.tsv`.
  - Ускорение Dock и анимаций, быстрый повтор клавиш, настройки Finder и скриншотов (PNG без тени в `~/Desktop/Screenshots`, без `.DS_Store` на USB/сети), отключение лишней телеметрии Siri/CrashReporter, безопасная очистка пользовательских кэшей и установка dev-утилит через Homebrew.

## Repository Layout

| Path | Purpose |
| --- | --- |
| `boost.bat` | Windows root launcher (auto-detect or preview any Windows version) |
| `boost.sh` | Unified Unix root launcher (dispatches macOS → `macos/mac-tweaker.sh`, Linux → `linux/linux-boost.sh`) |
| `windows/` | [win-boost](windows/README.md) — Windows 7 x86/x64 → Windows 11 x64/ARM64 tweaker, uninstaller & tests |
| `linux/` | [linux-boost](linux/README.md) — Ubuntu / Debian / Mint / Arch (`amd64`/`arm64`/`armv7`) tweaker, uninstaller & tests |
| `macos/` | [mac-tweaker](macos/README.md) — macOS Apple Silicon (`arm64`) & Intel (`x86_64`) tweaker, uninstaller & tests |

## Testing

```bash
./macos/tests/test_mac_tweaker.sh          # sandbox tests (arm64, x86_64, presets, restore, bash 3.2 check)
./linux/tests/test_linux_boost.sh          # 50 sandbox tests (Ubuntu, Debian, Mint, Arch)
python3 windows/tests/test_win_boost.py    # PowerShell 2.0/5.1/7+ syntax & OS/Arch matrix verifier
```

On Windows:

```powershell
.\windows\tests\Test-WinBoost.ps1
```

## License

MIT — see [LICENSE](LICENSE).
