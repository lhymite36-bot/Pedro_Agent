<!-- keywords: typing, type hints, annotations, Optional, Union, list[str], dict, TypedDict, Protocol, Callable, Any, mypy, generic, TypeVar, Literal, Final, dataclass types, pyright -->
# Type hints (typing)

Hints do not change how code runs; they document it and let tools (mypy, pyright, the editor) catch mistakes.
```python
from typing import Optional, Callable, Any, Literal, TypedDict, Protocol, TypeVar, Iterable

def greet(name: str, times: int = 1) -> str: ...
ages: dict[str, int] = {}                 # built-in generics (3.9+): list[int], dict[str, int], tuple[int, str], set[str]
maybe: Optional[str] = None               # same as str | None  (3.10+: str | None)
value: int | str = 5                      # union (3.10+)
handler: Callable[[int, int], int]        # a function taking two ints returning int
mode: Literal["r", "w"] = "r"             # only these values

class Row(TypedDict):                     # dict with known keys
    name: str
    score: int

class Closeable(Protocol):                # structural typing: anything with close()
    def close(self) -> None: ...

T = TypeVar("T")
def first(items: Iterable[T]) -> T:       # generic function
    return next(iter(items))
```
- Use "from __future__ import annotations" at the top for forward references and newer syntax on older Python (3.8/3.9).
- Optional[X] means "X or None", not "optional argument".
- Annotate public functions; skip obvious locals. Do not fight the type checker with Any everywhere.
- Check a project: python -m pip install mypy; python -m mypy file.py
- Dataclass fields and pydantic models use annotations at runtime.
