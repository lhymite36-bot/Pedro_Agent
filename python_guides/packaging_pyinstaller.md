<!-- keywords: pyinstaller, exe, package, executable, build, installer, onefile, windowed, noconsole, icon, spec file, hidden import, add-data, dist, nsis, inno setup, distribute, share app, auto-py-to-exe, cx_Freeze, nuitka, resource path, _MEIPASS, antivirus false positive -->
# Packaging a Python program to a Windows .exe (PyInstaller)

Install (in the project venv): python -m pip install pyinstaller
```text
python -m PyInstaller --noconfirm --onefile --windowed --name MyApp --icon app.ico main.py
```
- --onefile: one exe (slower start, unpacks to a temp folder). Without it you get a folder dist\MyApp\ (faster start, easier to debug, zip it to share).
- --windowed (--noconsole): no black console for GUI apps. Build WITHOUT it first so you can see errors, add it for the final build.
- Output: dist\MyApp.exe; build\ and MyApp.spec are by-products (rebuild with: python -m PyInstaller MyApp.spec).
- Build on Windows for Windows (PyInstaller cannot cross-compile).

## Data files and paths
```python
import sys
from pathlib import Path

def resource(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))   # works frozen and unfrozen
    return base / rel

logo = resource("assets/logo.png")
```
Include files: --add-data "assets;assets" (Windows uses ; between source and destination). Write user data (settings, outputs) to Path.home() / "AppData/Local/MyApp" or Documents, NOT next to the exe.

## Common problems
| Problem | Fix |
|---|---|
| ModuleNotFoundError when running the exe | --hidden-import module_name, or --collect-all package (e.g. for pandas plugins, tkinterdnd2, playwright) |
| Missing data/images/templates | --add-data, and load them with resource() |
| Exe closes instantly | run from cmd to see the error, or build without --windowed |
| Antivirus flags the exe | common with --onefile; build --onedir, sign if possible, submit the file as a false positive; keep builds small |
| Very large exe | build in a clean venv with only needed packages; avoid pulling in whole scientific stacks you do not use; --exclude-module |
| multiprocessing opens many windows | call multiprocessing.freeze_support() under the main guard |
| Console encoding errors | open files with encoding="utf-8" |

## Installer (optional, free)
Inno Setup (free) or NSIS (free) wrap the dist folder in a Setup.exe with Start-menu shortcuts and an uninstaller. For sharing with friends a zipped --onedir folder is often enough.

## Alternatives
- Nuitka (compiles to C, faster, harder to build), cx_Freeze, py2exe. For web apps: just give a start.bat that activates the venv and runs the server.
- No-install sharing: a single .py plus requirements.txt and a one-line "python -m pip install -r requirements.txt && python app.py".
- Ped Bot ships as an NSIS installer with its own bundled Python; its App Builder can package an app for you with approval.

## Pre-release checklist
Run the exe on a clean user profile (or another PC), with no Python installed; test every feature; check that logs/settings are written to a user folder; version number in the file name; never bundle .env or secrets.
