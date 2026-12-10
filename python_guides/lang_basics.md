<!-- keywords: python basics, types, int, float, str, list, dict, set, tuple, bool, None, variable, if, else, elif, for, while, break, continue, function, def, return, args, kwargs, lambda, comprehension, list comprehension, dict comprehension, slicing, f-string, input, print, loop, enumerate, zip, range, sorted, map, filter, unpacking, walrus, match -->
# Core language: types, control flow, functions, comprehensions

## Types and literals
```python
n = 42            # int (unlimited size)
x = 3.14          # float
s = "hello"       # str (immutable, unicode)
ok = True         # bool (subclass of int)
nothing = None    # the single "no value"
items = [1, 2, 3]            # list: ordered, mutable
point = (3, 4)               # tuple: ordered, immutable
tags = {"a", "b"}            # set: unique, unordered
user = {"name": "Pedro", "age": 20}   # dict: key -> value, keeps insertion order
```
- type(x) tells the type; isinstance(x, (int, float)) checks it.
- Convert: int("5"), float("2.5"), str(7), list("abc"), set([1,1,2]), dict(a=1).
- Truthiness: 0, 0.0, "", [], {}, set(), None are False; everything else is True. Write "if items:" not "if len(items) > 0:".

## Strings
```python
name = "Pedro"
f"Hello {name}, total {1234.5:,.2f}"   # f-string with formatting -> 'Hello Pedro, total 1,234.50'
s.strip(); s.lower(); s.upper(); s.title()
s.split(","); ",".join(["a", "b"])
s.replace("a", "b"); s.startswith("x"); "ab" in s
s[0]; s[-1]; s[1:4]; s[::-1]         # indexing and slicing (stop is excluded)
"  x ".strip(); s.find("z")          # find returns -1 when missing; index raises ValueError
```

## Lists, dicts, sets
```python
nums = [5, 2, 9]
nums.append(1); nums.extend([7, 8]); nums.insert(0, 0); nums.pop(); nums.remove(2)
sorted(nums); sorted(nums, reverse=True); nums.sort()   # sorted() returns new; .sort() returns None
nums[1:3]; nums[::-1]; len(nums); sum(nums); min(nums); max(nums)

d = {"a": 1}
d["b"] = 2; d.get("z", 0); d.pop("a", None); "a" in d
for k, v in d.items(): ...
d.setdefault("k", []).append(1)
merged = {**d, "c": 3}                 # or d | {"c": 3} (3.9+)

a, b = {1, 2, 3}, {2, 3, 4}
a & b; a | b; a - b; a ^ b            # intersection, union, difference, symmetric difference
```

## Control flow
```python
if score >= 90:
    grade = "A"
elif score >= 75:
    grade = "B"
else:
    grade = "C"

for i, item in enumerate(items, start=1):   # index + value
    print(i, item)
for a, b in zip(list1, list2):              # walk two lists together
    ...
for i in range(0, 10, 2):                   # 0,2,4,6,8
    ...
while True:
    line = input("> ")
    if line == "q":
        break
    if not line:
        continue
else:
    pass          # for/while "else" runs only if no break happened

value = a if cond else b                     # conditional expression
```
- Match (3.10+): match command: / case "go": ... / case [x, y]: ... / case _: ...
- Walrus (3.8+): if (n := len(items)) > 10: print(n)

## Functions
```python
def area(width: float, height: float = 1.0) -> float:
    """Return the area of a rectangle."""
    return width * height

area(3, 4); area(width=3); area(3)

def total(*numbers, **options):    # *args = tuple of extras, **kwargs = dict of named extras
    return sum(numbers)

def f(a, b, /, c, *, d): ...       # a,b positional-only; d keyword-only
```
- A function with no return gives None. Return several values as a tuple: return lo, hi; then lo, hi = f().
- Never use a mutable default (def f(x=[])); use None and create inside.
- Variables assigned inside a function are local. Pass values in and return results.
- lambda x: x * 2 is a one-expression anonymous function; use for sort keys: sorted(rows, key=lambda r: r["age"]).
- Functions are objects: pass them around, store them in dicts (dispatch tables).

## Comprehensions (short, readable loops that build collections)
```python
squares = [n * n for n in range(10)]
evens = [n for n in nums if n % 2 == 0]
lookup = {p["id"]: p for p in people}
unique_lengths = {len(w) for w in words}
total = sum(price for price in prices)         # generator expression (no list built)
pairs = [(a, b) for a in "ab" for b in (1, 2)]
```
If a comprehension needs more than one condition and a nested loop, write a normal for loop.

## Useful built-ins
len, sum, min, max, abs, round, sorted, reversed, any, all, enumerate, zip, map, filter, range, isinstance, type, open, print, input, divmod, pow, chr, ord, hex, bin, id, dir, help, vars, getattr, setattr, hasattr.
```python
any(x > 5 for x in nums); all(isinstance(x, int) for x in nums)
max(people, key=lambda p: p["age"])
list(map(str, [1, 2])); list(filter(None, [0, 1, "", "a"]))
```

## Unpacking and copying
```python
first, *middle, last = [1, 2, 3, 4]
a, b = b, a                       # swap
copy1 = items.copy()              # shallow copy (also list(items) or items[:])
import copy; deep = copy.deepcopy(nested)
```
Assignment (b = a) does NOT copy a list/dict: both names point to the same object.

## Input and output
```python
name = input("Name: ").strip()
age = int(input("Age: "))          # input() always returns text
print("a", "b", sep="-", end="")   # print options
print(f"{value:>10}")               # right-align width 10; :<10 left; :^10 centre; :05d zero-pad; :.1% percent
```
