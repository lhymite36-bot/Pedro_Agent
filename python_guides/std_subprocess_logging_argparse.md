<!-- keywords: subprocess, run, shell command, argparse, command line, cli, arguments, logging, logger, sys.argv, environment variable, dotenv, .env, config, configparser, yaml, toml, exit code, stdin, stdout, stderr, sys.exit, click, rich, tqdm progress -->
# subprocess, argparse, logging, configuration

## subprocess (run other programs)
```python
import subprocess, sys

result = subprocess.run(
    ["python", "--version"],              # a LIST, not one string: no shell, safe with spaces/quotes
    capture_output=True, text=True, timeout=60, check=False,
)
print(result.returncode, result.stdout.strip(), result.stderr.strip())
if result.returncode != 0:
    raise RuntimeError(f"command failed: {result.stderr}")

subprocess.run([sys.executable, "-m", "pip", "install", "requests"], check=True)   # sys.executable = THIS python
subprocess.Popen(["notepad.exe", "file.txt"])                                      # start and do not wait
```
- Do not use shell=True with text from users (command injection). Use shell=True only for Windows built-ins like "dir" with fixed text.
- check=True raises CalledProcessError on a non-zero exit code. timeout raises TimeoutExpired.
- On Windows hide a console window: creationflags=subprocess.CREATE_NO_WINDOW.

## argparse (command-line tools)
```python
import argparse
from pathlib import Path

def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Summarise a CSV file")
    p.add_argument("csv", type=Path, help="input CSV file")
    p.add_argument("-c", "--column", required=True, help="column to total")
    p.add_argument("-n", "--top", type=int, default=5, help="rows to show")
    p.add_argument("--verbose", action="store_true")
    return p.parse_args(argv)

args = parse_args()
print(args.csv, args.column, args.top, args.verbose)
```
Run: python tool.py data.csv -c sales -n 3. --help is generated for free. Subcommands: p.add_subparsers(dest="cmd").

## logging (better than print for real programs)
```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("app.log", encoding="utf-8")],
)
log = logging.getLogger(__name__)           # one logger per module
log.info("Loaded %d rows", 120)
log.warning("Missing column %s", "age")
try:
    1 / 0
except ZeroDivisionError:
    log.exception("calculation failed")     # logs the traceback too
```
Levels: DEBUG < INFO < WARNING < ERROR < CRITICAL. Use lazy "%s" formatting arguments, not f-strings, in log calls.

## Configuration and secrets
```python
import os
from dotenv import load_dotenv               # python -m pip install python-dotenv
load_dotenv()                                # reads a .env file next to the script
key = os.getenv("GEMINI_API_KEY")
if not key:
    raise SystemExit("Set GEMINI_API_KEY in the .env file")
```
- .env example: GEMINI_API_KEY=abc123 (never commit it; add ".env" to .gitignore).
- Settings files: json (built in), tomllib (read-only TOML, 3.11+), configparser (INI), pyyaml (YAML).

## Progress bars and nicer output
python -m pip install tqdm rich -> from tqdm import tqdm; for x in tqdm(items): ... ; from rich import print / rich.table.Table.

## sys
sys.argv (arguments), sys.exit(code), sys.platform ("win32"), sys.version_info >= (3, 10), sys.stdin.read(), print(..., file=sys.stderr).
