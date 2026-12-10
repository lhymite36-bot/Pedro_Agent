<!-- keywords: pip, venv, virtualenv, install, environment, requirements.txt, python not recognized, PATH, py launcher, windows, version, upgrade, uninstall, package, interpreter, conda, pipx, jupyter, vscode, powershell, activate, site-packages, wheel, build tools, pip install failed -->
# Python environments, pip and venv on Windows

## Which Python am I running?
```text
py --version                  # Windows launcher: py -3.12 picks a version
python --version
where python                  # which python.exe comes first on PATH
python -c "import sys; print(sys.executable)"
python -m pip --version       # shows the pip AND the python it belongs to
```
- "python is not recognized": reinstall from python.org and tick "Add python.exe to PATH", or use "py". The Microsoft Store stub (opens the Store) can be turned off in Settings > Apps > App execution aliases.
- ALWAYS install with the same interpreter that runs the code: python -m pip install pandas (not bare "pip").

## Virtual environments (one per project)
```text
cd C:\Users\Pedro\Projects\myapp
python -m venv .venv
.venv\Scripts\activate            # PowerShell: .\.venv\Scripts\Activate.ps1   (prompt shows (.venv))
python -m pip install --upgrade pip
python -m pip install pandas matplotlib openpyxl
python -m pip freeze > requirements.txt     # record exact versions
python -m pip install -r requirements.txt   # recreate elsewhere
deactivate
```
- Without activating: .venv\Scripts\python.exe script.py works too (best for scheduled tasks and shortcuts; pythonw.exe runs with no console window).
- If PowerShell says scripts are disabled: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned, or use cmd and activate.bat.
- Never commit .venv; add it to .gitignore. Delete and recreate it if it breaks.
- Do not install into the system Python for projects; do not run pip as administrator.

## pip essentials
```text
python -m pip install requests                 # install
python -m pip install "pandas>=2.0,<3"         # version rule
python -m pip install -U package               # upgrade
python -m pip uninstall package
python -m pip list ; python -m pip show pandas
python -m pip install --user package           # no venv, current user only
python -m pip check                            # find broken dependencies
```
- Import name is not always the install name: PIL = pillow, cv2 = opencv-python, bs4 = beautifulsoup4, sklearn = scikit-learn, yaml = pyyaml, dotenv = python-dotenv, docx = python-docx, win32com = pywin32.
- "Microsoft Visual C++ 14.0 is required" / build failed: a package has no wheel for your Python version. Use a slightly older Python (3.11/3.12), a newer package version, or a pre-built alternative.
- SSL / proxy errors: python -m pip install --upgrade certifi; try another network.
- Slow downloads: use a venv + requirements.txt once rather than reinstalling.
- Everything here is free: PyPI is free; avoid paid "installer" tools.

## Running code
- Script: python script.py (add arguments after). Module: python -m package.module. One-liner: python -c "print(1+1)".
- Interactive: python (exit with exit() or Ctrl+Z then Enter). History/tab completion work better in IPython: python -m pip install ipython.
- Jupyter notebook for data work: python -m pip install notebook ; python -m notebook (or use VS Code's notebook support). Restart the kernel and "Run All" before trusting results.
- VS Code: install the Python extension, press Ctrl+Shift+P > "Python: Select Interpreter" and choose the .venv.
- Environment variables: set NAME=value (cmd) / $env:NAME="value" (PowerShell); read with os.getenv.

## Python versions
Use a currently supported version (3.10-3.13). New syntax: match (3.10), X | Y types (3.10), tomllib (3.11), better error messages (3.10/3.11). Check a feature's version before using it if the user's Python is old.
