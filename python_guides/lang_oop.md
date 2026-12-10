<!-- keywords: class, object, oop, init, self, inheritance, super, dataclass, property, classmethod, staticmethod, dunder, __str__, __repr__, __eq__, __lt__, polymorphism, composition, abstract, enum, slots, namedtuple, attribute, method -->
# Object-oriented Python: classes, dataclasses, properties, enums

## A basic class
```python
class Account:
    interest_rate = 0.03                 # class attribute (shared)

    def __init__(self, owner: str, balance: float = 0.0):
        self.owner = owner               # instance attributes
        self._balance = balance          # leading _ = "internal, please do not touch"

    def deposit(self, amount: float) -> None:
        if amount <= 0:
            raise ValueError("amount must be positive")
        self._balance += amount

    @property
    def balance(self) -> float:          # acts like an attribute: acct.balance
        return self._balance

    def __repr__(self) -> str:           # for developers (shown in the REPL / logs)
        return f"Account({self.owner!r}, {self._balance})"

    def __str__(self) -> str:            # for users (print)
        return f"{self.owner}: {self._balance:.2f}"

acct = Account("Pedro", 100)
acct.deposit(50)
print(acct, acct.balance)
```
- Methods always take self first. Forgetting it gives "takes 1 positional argument but 2 were given".
- @classmethod gets the class (cls) - good for alternative constructors: Account.from_dict(d). @staticmethod gets neither - a plain function grouped with the class.

## Dataclasses (use these for plain data holders)
```python
from dataclasses import dataclass, field, asdict

@dataclass
class Student:
    name: str
    marks: list[int] = field(default_factory=list)   # never marks: list = []
    batch: str = "A1"

    def average(self) -> float:
        return sum(self.marks) / len(self.marks) if self.marks else 0.0

s = Student("Asha", [80, 90])
print(s, s.average(), asdict(s))
```
Options: @dataclass(frozen=True) for immutable, order=True for sorting, slots=True (3.10+) for less memory.

## Inheritance and polymorphism
```python
class Shape:
    def area(self) -> float:
        raise NotImplementedError

class Circle(Shape):
    def __init__(self, r): self.r = r
    def area(self): return 3.14159 * self.r ** 2

class Square(Shape):
    def __init__(self, s): self.s = s
    def area(self): return self.s ** 2

for shape in (Circle(2), Square(3)):
    print(type(shape).__name__, shape.area())   # same call, different behaviour

class Base:
    def __init__(self, name): self.name = name
class Child(Base):
    def __init__(self, name, age):
        super().__init__(name)                  # always call the parent initializer
        self.age = age
```
Prefer composition ("has a") over deep inheritance ("is a"): give a Car an Engine object rather than making Car a subclass of Engine.

## Special (dunder) methods
__init__ construct, __repr__/__str__ text, __eq__ equality, __lt__ ordering (or use functools.total_ordering), __len__ len(x), __getitem__ x[i], __iter__ for loops, __contains__ in, __call__ call like a function, __enter__/__exit__ with-statement, __add__ the + operator.

## Abstract classes and enums
```python
from abc import ABC, abstractmethod
class Exporter(ABC):
    @abstractmethod
    def export(self, rows): ...

from enum import Enum
class Status(Enum):
    TODO = "todo"
    DONE = "done"
Status("done") is Status.DONE      # True; Status.DONE.value == "done"
```

## Small helpers
```python
from collections import namedtuple
Point = namedtuple("Point", "x y")        # tiny immutable record; typing.NamedTuple is the typed version
class Temp:
    __slots__ = ("c",)                     # saves memory, blocks new attributes
```
Rule of thumb: use a dict for ad-hoc data, a dataclass for structured data, a class when data and behaviour belong together.
