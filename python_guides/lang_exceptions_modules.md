<!-- keywords: exception, try, except, finally, raise, error handling, custom exception, with, import, module, package, __name__, __main__, __init__.py, sys.path, relative import, circular import, assert, logging errors, raise from -->
# Exceptions, modules and packages

## try / except / else / finally
```python
def read_age(text: str) -> int:
    try:
        age = int(text)
    except ValueError:                      # catch the SPECIFIC error you expect
        raise ValueError(f"Age must be a whole number, got {text!r}") from None
    else:                                   # runs only if no exception
        if age < 0:
            raise ValueError("Age cannot be negative")
        return age
    finally:                                # always runs (cleanup)
        print("checked age")
```
- Catch several: except (KeyError, IndexError) as exc: print(exc)
- Never write "except:" or "except Exception: pass" - it hides real bugs. If you must catch broadly (top of a program), log the traceback: logging.exception("failed").
- raise (alone) inside except re-raises the same error. "raise NewError(...) from exc" keeps the chain.
- Show the full traceback yourself: import traceback; traceback.print_exc().

## Common built-in exceptions
ValueError (right type, bad value), TypeError (wrong type), KeyError, IndexError, AttributeError, NameError, FileNotFoundError, PermissionError, ZeroDivisionError, ImportError/ModuleNotFoundError, StopIteration, KeyboardInterrupt, OSError (parent of file/network errors), RuntimeError, NotImplementedError, TimeoutError.

## Custom exceptions
```python
class DataError(Exception):
    """Raised when the input file is not usable."""

class MissingColumnError(DataError):
    def __init__(self, column: str):
        super().__init__(f"Missing column: {column}")
        self.column = column
```

## Fail clearly (pattern for scripts)
```python
import sys

def main() -> int:
    try:
        run()
    except FileNotFoundError as exc:
        print(f"Cannot find the file: {exc.filename}", file=sys.stderr)
        return 2
    except DataError as exc:
        print(f"Bad data: {exc}", file=sys.stderr)
        return 3
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

## assert
assert is for "this can never happen" checks while developing and in tests. Do not use it to validate user input (it can be turned off with -O).

## Modules and packages
```python
import math
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np            # alias
from mypkg.utils import clean # your own module
```
- A module is one .py file; a package is a folder (add __init__.py to be safe) with modules inside.
- Project layout:
```text
myapp/
  main.py
  myapp/__init__.py
  myapp/loader.py
  tests/test_loader.py
  requirements.txt
```
- if __name__ == "__main__": runs only when the file is executed directly, not when imported. Put script code in main() under that guard.
- Imports go at the top: standard library first, then third-party, then your own (blank line between groups). Do not use "from x import *".
- Circular import (a imports b, b imports a): move the shared code to a third module, or import inside the function that needs it.
- Do not name your file like a library (random.py, json.py, pandas.py, test.py): it shadows the real one.
- Run a module from the project root: python -m myapp.loader. sys.path[0] is the script's folder.
- Reload data files relative to the code: BASE = Path(__file__).resolve().parent.

## Context managers (with)
```python
with open("data.txt", encoding="utf-8") as f:   # file is closed even if an error happens
    text = f.read()
```
