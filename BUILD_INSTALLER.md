# Building CS2 Tracker Installer

## Prerequisites

1. **Python 3.10+** with packages: `fastapi`, `uvicorn`, `pywebview`, `pystray`, `Pillow`, `requests`, `python-multipart`
2. **PyInstaller**: `pip install pyinstaller`
3. **Inno Setup 6**: Download from https://jrsoftware.org/isdl.php

## Quick Build

### Option A: Batch Script (Windows CMD)
```cmd
build_installer.bat 1.6.0
```

### Option B: PowerShell Script (Recommended - better error handling)
```powershell
.\build_installer.ps1 1.6.0
```

Both will:
1. Clean previous builds
2. Build with PyInstaller (`--onedir` mode for DLL reliability)
3. Compile Inno Setup installer
4. Output: `CS2Tracker_Setup_v1.6.0.exe`

## Manual Steps

### 1. Build with PyInstaller
```cmd
py -m PyInstaller --noconsole --onedir --clean --name "CS2Tracker" --icon="app.ico" --add-data "index.html;." --add-data "app.ico;." desktop_app.py
```

Creates: `dist/CS2Tracker/` folder with:
- `CS2Tracker.exe` (main app)
- `python312.dll` + other Python DLLs
- `index.html` (embedded web UI)
- `app.ico` (icon)
- All Python dependencies

### 2. Compile Inno Setup
```cmd
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" CS2Tracker.iss
```

Creates: `CS2Tracker_Setup_v1.6.0.exe`

## Release Checklist

- [ ] Update version in `index.html` (`CURRENT_VERSION = "1.6.0"`)
- [ ] Update version in `CS2Tracker.iss` (`AppVersion=1.6.0`)
- [ ] Run `build_installer.bat 1.6.0` or `.\build_installer.ps1 1.6.0`
- [ ] Test installer: `CS2Tracker_Setup_v1.6.0.exe`
- [ ] Generate SHA256: `certutil -hashfile CS2Tracker_Setup_v1.6.0.exe SHA256`
- [ ] Create GitHub Release with tag `v1.6.0`
- [ ] Attach `CS2Tracker_Setup_v1.6.0.exe` and `CS2Tracker_Setup_v1.6.0.exe.sha256`

## Auto-Updater Notes

The in-app updater expects:
- GitHub Release asset named `CS2Tracker_Setup_v{version}.exe` (or similar)
- First attached file is downloaded
- Version comparison: `1.10.0` > `1.4.0` (semantic versioning)

## Data Preservation

The installer preserves:
- `accounts.db` (your account data)
- `backups/` folder (auto-backups)

These are NOT removed on upgrade/uninstall (see `[UninstallDelete]` section in `.iss`).

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `python312.dll` not found | Use `--onedir` mode (already in script) |
| Inno Setup not found | Install Inno Setup 6, or update path in `build_installer.bat`/`build_installer.ps1` |
| Antivirus blocks installer | Sign the exe with code signing cert, or whitelist |
| App won't start after install | Check `%LOCALAPPDATA%\CS2Tracker` for logs, run exe directly from install folder |
| "Text is not inside a section" error | The `.iss` file must use `Key=Value` format, not `#define` (fixed in current version) |

## Inno Setup Script Format

The `.iss` file uses standard Inno Setup format (not `#define` preprocessor):
```ini
[Setup]
AppName=CS2 Account Tracker
AppVersion=1.6.0
...
```

This is compatible with all Inno Setup versions (5 and 6).