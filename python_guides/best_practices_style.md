<!-- keywords: best practices, style, pep8, clean code, naming, docstring, comments, format, black, ruff, lint, flake8, readability, structure, project layout, git, gitignore, requirements, refactor, DRY, code review, security, secrets, magic numbers, constants -->
# Best practices and code style

## Style (PEP 8 in short)
- 4 spaces per indent; lines up to ~88-100 characters; two blank lines between top-level functions/classes, one between methods.
- snake_case for variables, functions, modules; PascalCase for classes; UPPER_CASE for constants; _leading_underscore for internal.
- Names say what it is: customer_total, is_valid, load_orders(). No single letters except i, j, x in tiny scopes. Do not shadow built-ins (list, dict, id, sum, max, input, type, file).
- Imports at the top, grouped: stdlib, third party, local. One import per line for clarity.
- Strings: f-strings for formatting; double quotes consistently.
- Auto-format and lint (free): python -m pip install ruff ; ruff format . ; ruff check . --fix (or black + flake8).

## Structure
- Small functions (about 5-30 lines) that do one thing, take arguments, and return values. Avoid global variables.
- Separate: reading input, processing, and output. The processing part becomes easy to test.
- Entry point: def main(): ... and if __name__ == "__main__": main().
- Constants at the top (FILE_NAME, TAX_RATE) instead of magic numbers in the middle of code.
- Do not repeat yourself: if you copy-paste three times, write a function or loop.
- Prefer clear over clever: one obvious line beats a dense one-liner.

## Comments and docstrings
- Docstring on every public function/class: one sentence on what and what it returns. Comments explain WHY, not WHAT. Delete commented-out code (git remembers).
```python
def discount(price: float, percent: float) -> float:
    """Return price after applying a percent discount (0-100)."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)
```

## Safety and robustness
- Validate inputs at the edges (user input, files, network); trust internal data.
- Never put API keys or passwords in code or git; use environment variables / .env (gitignored). Never print secrets.
- Use pathlib and "with" for files; close resources; set timeouts on network calls (requests.get(url, timeout=10)).
- Do not use eval() or exec() on text from users or the internet. Use ast.literal_eval for literals, json for data.
- Do not use pickle on files you did not create (it can run code).
- Never concatenate user text into SQL or shell commands (see sqlite3 placeholders; subprocess with a list).
- Be careful with destructive actions (delete, overwrite, mass rename): dry-run first, confirm, back up.

## Version control (git, free)
```text
git init ; git add . ; git commit -m "Add CSV loader"
git status ; git diff ; git log --oneline
```
Small commits with clear messages. .gitignore: .venv/, __pycache__/, *.pyc, .env, *.log, dist/, build/. Do not commit big data files or secrets.

## README and handoff
A short README: what it does, how to install (python -m pip install -r requirements.txt), how to run (one command), example input/output. Pin dependencies in requirements.txt.

## Review checklist before saying "done"
Runs from a clean start - handles empty/bad input - no secrets - no leftover prints/TODOs - names clear - tests (or a manual run) pass - files saved where promised.
