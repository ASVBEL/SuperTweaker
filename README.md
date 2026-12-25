# SuperTweaker v3.0

Native desktop suite for Windows, macOS, and Linux. No localhost server, no browser UI, no WebView.

The tweak catalog is data: `catalog/windows.json`, `catalog/macos.json`, `catalog/linux.json`, `catalog/presets.json`.

## Credits

SuperTweaker v3.0 uses ideas and work from **Mark Adderly** ([MarkAdderly/MakuTweaker](https://github.com/MarkAdderly/MakuTweaker), MIT) with the author's personal permission. See `CREDITS.md` and `THIRD_PARTY_LICENSES.md`.

## Run

### Linux (GTK4 + Libadwaita)

```bash
./apps/linux/run.sh
```

The GUI refuses to start as root. System tweaks go through `pkexec` and `apps/linux/helper.py`, which accepts only catalog tweak ids.

### Windows (C# / .NET 8 / WPF + MicaWPF)

```powershell
dotnet publish apps/windows/SuperTweaker/SuperTweaker.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true
```

The app starts as the current user (`asInvoker`). HKLM, services, and `powercfg` run in an elevated helper (`--helper <id> <apply|restore>`).

### macOS (SwiftUI / AppKit)

```bash
cd apps/macos
swift build -c release
.build/release/SuperTweaker
```

The GUI never runs as root. Privileged commands use `osascript` with administrator privileges. Persistent file limits use a LaunchDaemon and `kern.maxfiles`, not `/etc/launchd.conf`.

## Catalog

Regenerate from the v2 catalogs plus v3 extras:

```bash
python3 tools/generate_v3.py
python3 tools/postprocess_catalogs.py
python3 tests/validate_catalogs.py
python3 tests/test_engine.py
```

Each OS catalog has at least 305 unique tweaks. Presets: `quick`, `video`, `gaming`, `streaming`, `audio`, `dev`, `privacy`, `battery`, `clean`.

## Safety

- Baseline snapshot before the first change; undo restores baseline values.
- `GPU Priority` default is 8. USB/PCIe ASPM keep AC and DC. NTFS last-access and 8dot3 restore the original 0..3 value.
- `AllowTelemetry=1` on Home/Pro. `SystemResponsiveness=10`. `kernel.split_lock_mitigate=0`. `vm.max_map_count=2147483642`.
- UWP removal calls `Remove-AppxPackage` and `Remove-AppxProvisionedPackage`, with a critical-package deny-list.
- `hosts` edits stay inside the SuperTweaker marker block and never delete user `microsoft.com` lines.
- Empty `catch` blocks are not used; operations write a structured execution log.
- Red lines: no UAC/SmartScreen/VBS/Defender/SIP/Gatekeeper/SELinux disable, no pagefile disable, no full Windows Update disable.

## v2 archive

The v2 localhost UI lives in `archive/v2/`. CLI scripts remain in `windows/`, `linux/`, and `macos/`.

---

# SuperTweaker v3.0 (RU)

Нативные приложения: Windows WPF, macOS SwiftUI, Linux GTK4/Libadwaita. Каталог — JSON. Подборки: видеомонтаж, гейминг, стриминг, студийный звук, разработка, приватность, автономность.

Благодарность: **Марк Аддерли (Mark Adderly)**, автор [MakuTweaker](https://github.com/MarkAdderly/MakuTweaker). Идеи использованы с личного разрешения автора.
