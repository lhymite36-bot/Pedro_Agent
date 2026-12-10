<!-- keywords: error, traceback, exception, bug, debug, fix, fails, failed, crash, not working, KeyError, TypeError, ValueError, IndexError, AttributeError, NameError, ImportError, ModuleNotFoundError, SyntaxError, IndentationError, FileNotFoundError, PermissionError, UnicodeDecodeError, ZeroDivisionError, RecursionError, KeyboardInterrupt, OSError, JSONDecodeError, pip, SettingWithCopyWarning, UnboundLocalError, StopIteration, AssertionError, TimeoutError, ConnectionError -->
# Debugging playbook: reading tracebacks, common errors -> causes -> fixes

## How to read a traceback
```text
Traceback (most recent call last):
  File "C:\Users\me\app\main.py", line 12, in <module>
    total = sum_prices(rows)
  File "C:\Users\me\app\util.py", line 5, in sum_prices
    return sum(r["price"] for r in rows)
KeyError: 'price'
```
- Read the LAST line first: error type (KeyError) and message ('price').
- The frame just above it is where it blew up (util.py line 5). Frames above are who called it.
- Open that line, print the values involved (print(repr(r), type(r))), and find why they are not what you assumed.
- "During handling of the above exception, another exception occurred" means there are two errors; fix the FIRST one.

## Debugging steps (always in this order)
1. Reproduce it with the smallest input.
2. Read the last line of the traceback.
3. Print the actual values: repr(), type(), len(), df.head(), df.dtypes, df.columns.tolist().
4. Form ONE hypothesis, change ONE thing, rerun.
5. For tricky logic: python -m pdb script.py, or breakpoint() in the code (then n = next, s = step, p var, c = continue, q = quit).
6. After it works, add a test or a guard so it cannot come back.

## Common errors
| Error | Usual cause | Fix |
|---|---|---|
| SyntaxError: invalid syntax | missing colon, bracket, quote, or "=" instead of "==" | look at the line AND the line above; check the closing ) ] } and quotes |
| SyntaxError: unterminated string literal | a quote not closed, or a Windows path with backslash at the end | use raw string r"C:\folder\" is invalid; use Path("C:/folder") or "C:\\folder\\" |
| SyntaxError: (unicode error) 'unicodeescape' | "C:\Users\..." normal string, \U starts an escape | use r"C:\Users\x" or forward slashes |
| IndentationError: unexpected indent / expected an indented block | mixed tabs and spaces, or empty block | use 4 spaces everywhere; put pass in an empty block |
| NameError: name 'x' is not defined | typo, used before assignment, forgot import, wrong scope | check spelling and order; import it; define it earlier |
| UnboundLocalError | assigning to a global inside a function | pass it as an argument and return the new value (or use global only if you must) |
| TypeError: unsupported operand type(s) for +: 'int' and 'str' | mixing types, input() always returns str | convert: int(input(...)), str(n), or use f-strings |
| TypeError: 'NoneType' object is not subscriptable / not iterable | a function returned None (forgot return, or .sort() / .append() result used) | return the value; do not assign x = lst.sort() |
| TypeError: f() takes 1 positional argument but 2 were given | method missing self, wrong call | add self to methods; check the signature |
| TypeError: 'int' object is not callable | you shadowed a built-in (sum = 5, then sum(...)) | rename the variable (total, not sum/list/str/max/id/type) |
| AttributeError: 'NoneType' object has no attribute 'x' | earlier call returned None (regex no match, dict.get missing, find() not found) | check "if m:" before m.group(); handle None |
| AttributeError: module 'x' has no attribute 'y' | your file is named like the library (random.py, pandas.py, requests.py) or wrong version | rename your file; delete its __pycache__ |
| AttributeError: 'DataFrame' object has no attribute 'x' | column name has a space/case difference | print(df.columns.tolist()); use df["col name"] |
| KeyError: 'name' | key/column is not there (spelling, case, trailing space) | print keys; use d.get("name", default); df.columns = df.columns.str.strip() |
| IndexError: list index out of range | empty list or off-by-one | check len(lst) first; use range(len(lst)); for item in lst |
| ValueError: invalid literal for int() with base 10: 'abc' | text that is not a number (also "3.5" or " 7\n") | strip(), validate, try/except ValueError, use float() first |
| ValueError: too many values to unpack | wrong number of variables | print the value; match the count, or use *rest |
| ValueError: The truth value of a Series/array is ambiguous | using and/or/if on a whole column | use & | ~ with parentheses: (df.a > 1) & (df.b < 3), or .any() / .all() |
| ValueError: could not convert string to float: '' or '$1,200' | blanks or currency symbols | df["x"].str.replace("[$,]", "", regex=True); pd.to_numeric(col, errors="coerce") |
| ZeroDivisionError | dividing by 0 | check the denominator; use if d else 0 |
| ModuleNotFoundError: No module named 'x' | not installed in THIS Python, or wrong interpreter | python -m pip install x (same python you run); check "where python"; PIL = pillow, cv2 = opencv-python, bs4 = beautifulsoup4, sklearn = scikit-learn, yaml = pyyaml |
| ImportError: cannot import name | circular import, misspelled name, wrong version | restructure imports; move shared code to a third module; upgrade the package |
| FileNotFoundError: [Errno 2] No such file or directory | wrong path or wrong working directory | print(Path.cwd()); use an absolute path or Path(__file__).parent / "file.csv"; check the extension (file.csv.csv) |
| PermissionError: [Errno 13] | file open in Excel, a folder instead of a file, no rights | close the file; write to Documents/Desktop; check the path is a file |
| UnicodeDecodeError: 'utf-8' codec can't decode byte 0x.. | file is not UTF-8 (Excel CSV often cp1252/latin-1) | open(path, encoding="utf-8-sig") or encoding="cp1252"; pd.read_csv(path, encoding="latin-1") |
| UnicodeEncodeError: 'charmap' codec can't encode | writing emoji/unicode to a Windows console or file without encoding | open(..., "w", encoding="utf-8"); set PYTHONIOENCODING=utf-8 |
| json.JSONDecodeError: Expecting value | empty/HTML response or invalid JSON | print(resp.status_code, resp.text[:200]) first |
| RecursionError: maximum recursion depth | no base case, or infinite recursion | add a base case; use a loop |
| StopIteration | calling next() on an exhausted iterator | next(it, None) |
| AssertionError | a test or assert failed | read the assert message; print both sides |
| TimeoutError / requests.exceptions.ConnectTimeout | slow server or no internet | add timeout=10 and retries; check the URL in a browser |
| requests.exceptions.SSLError | corporate proxy or old certs | python -m pip install -U certifi; do NOT disable verification in real code |
| OSError: [WinError 10048] address already in use | port already used | change the port or close the other program |
| sqlite3.OperationalError: no such table / database is locked | wrong database file path; another connection open | check the db path; close connections (with conn:); one writer at a time |
| pandas SettingWithCopyWarning | assigning to a slice | df = df.copy() first, or use df.loc[mask, "col"] = value |
| pandas MergeError / duplicate rows after merge | key not unique | check df["id"].is_unique; drop_duplicates; validate="one_to_one" |
| ValueError: Length of values does not match length of index | assigning a list of the wrong size to a column | print len() of both |
| matplotlib shows nothing in a script | missing plt.show() or a headless backend | call plt.show() or plt.savefig("a.png") then plt.close() |
| tkinter: _tkinter.TclError: no display / image "pyimage1" doesn't exist | no Tk root yet / image garbage-collected | create Tk() first; keep a reference: label.image = photo |
| pip: 'pip' is not recognized | PATH not set | use python -m pip ... or py -m pip ... |
| pip: externally-managed-environment | system Python on Linux/mac | use a venv: python -m venv .venv |
| PowerShell: running scripts is disabled (activate.ps1) | execution policy | Set-ExecutionPolicy -Scope CurrentUser RemoteSigned or use .venv\Scripts\activate.bat |
| Program prints nothing / closes immediately (double-click) | window closes at the end | run it in a terminal; add input("Press Enter") only for demos |
| ModuleNotFoundError after PyInstaller build | hidden import not detected | --hidden-import name; or --collect-all package |

## Logic bugs (no traceback, wrong answer)
- Print intermediate values at each step; compare with a hand calculation.
- Off-by-one: range(n) is 0..n-1; slices a[start:stop] exclude stop.
- Mutating while iterating a list: iterate over a copy (for x in lst[:]) or build a new list.
- Mutable default argument (def f(x, acc=[])): use acc=None then acc = [] inside.
- Integer vs float division: / is float, // is floor division. round(2.5) is 2 (banker's rounding); use Decimal for money.
- Strings are immutable: s.upper() returns a new string; assign it.
- == compares values, "is" compares identity; use "is None" only for None.
- Floating point: 0.1 + 0.2 != 0.3; use math.isclose or round for display.
- Comparing dates as strings; parse them first (datetime.strptime / pd.to_datetime).
- Silent NaN: df.isna().sum() before computing; decide to fillna or dropna on purpose.
- Wrong working directory: scripts run from a shortcut or IDE may have a different cwd. Print Path.cwd().

## When stuck
- Search the exact last line of the error (without your file paths).
- Reduce: make a new file with only the failing lines and hard-coded data.
- Check versions: python --version; python -m pip show pandas.
- Read the library docs for that function: help(func) or func.__doc__.
- Ask a precise question: show the code, the full traceback, the input, and what you expected.
