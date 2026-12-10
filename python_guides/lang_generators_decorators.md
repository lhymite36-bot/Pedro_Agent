<!-- keywords: generator, yield, iterator, iterable, decorator, wraps, closure, functools, lru_cache, partial, context manager, contextlib, contextmanager, with, lazy, __iter__, __next__, itertools, cache, timer decorator, memoize -->
# Generators, iterators, decorators, context managers

## Iterators and generators
```python
def read_lines(path):                     # generator: yields one line at a time, uses little memory
    with open(path, encoding="utf-8") as f:
        for line in f:
            yield line.rstrip("\n")

def countdown(n):
    while n > 0:
        yield n
        n -= 1

for x in countdown(3): print(x)           # 3 2 1
squares = (n * n for n in range(10**6))   # generator expression: lazy
first_ten = [next(squares) for _ in range(10)]
```
- A generator can be used once. list(gen) consumes it.
- Use generators for big files or streams; use lists when you need len(), indexing, or several passes.
- yield from other_gen() delegates to another generator.

## Custom iterable class
```python
class Repeat:
    def __init__(self, text, n): self.text, self.n = text, n
    def __iter__(self):
        for _ in range(self.n):
            yield self.text
```

## Decorators (a function that wraps a function)
```python
import functools, time

def timer(func):
    @functools.wraps(func)                # keeps the name and docstring of func
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        print(f"{func.__name__} took {time.perf_counter() - start:.3f}s")
        return result
    return wrapper

@timer
def slow(n):
    return sum(range(n))

def retry(times=3):                       # decorator WITH arguments: one more level
    def deco(func):
        @functools.wraps(func)
        def wrapper(*a, **k):
            for attempt in range(1, times + 1):
                try:
                    return func(*a, **k)
                except Exception:
                    if attempt == times:
                        raise
        return wrapper
    return deco
```
Handy ready-made ones: functools.lru_cache(maxsize=None) / functools.cache (memoize pure functions), functools.partial(func, arg) (pre-fill arguments), @property, @staticmethod, @classmethod, @dataclass.

## Context managers
```python
from contextlib import contextmanager, suppress
import os

@contextmanager
def working_dir(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)                     # always restored

with working_dir("C:/temp"):
    ...

with suppress(FileNotFoundError):         # ignore one specific error
    os.remove("old.tmp")

class Timer:                              # class version: __enter__ / __exit__
    def __enter__(self):
        self.t = time.perf_counter(); return self
    def __exit__(self, exc_type, exc, tb):
        print("elapsed", time.perf_counter() - self.t)
        return False                      # False = do not swallow exceptions
```
Open several at once: with open(a) as fa, open(b, "w") as fb: ...
