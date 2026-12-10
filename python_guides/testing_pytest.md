<!-- keywords: test, pytest, unittest, assert, fixture, parametrize, mock, monkeypatch, tmp_path, coverage, tdd, test fails, testing, unit test, raises, edge cases, conftest, doctest -->
# Testing with pytest

Install: python -m pip install pytest. Run: python -m pytest -q (all) | python -m pytest tests/test_x.py::test_name -x -q (one, stop at first failure) | -k "keyword" | -s (show prints) | --lf (rerun last failed).

## Basic test
```python
# calc.py
def average(nums):
    if not nums:
        raise ValueError("no numbers")
    return sum(nums) / len(nums)

# test_calc.py  (file starts with test_, functions start with test_)
import pytest
from calc import average

def test_average_simple():
    assert average([1, 2, 3]) == 2

def test_average_float():
    assert average([0.1, 0.2]) == pytest.approx(0.15)     # never == on floats

def test_average_empty_raises():
    with pytest.raises(ValueError, match="no numbers"):
        average([])
```

## parametrize (many cases, one test)
```python
@pytest.mark.parametrize("nums, expected", [([1], 1), ([1, 3], 2), ([-1, 1], 0)])
def test_average_cases(nums, expected):
    assert average(nums) == expected
```

## fixtures, temp files, monkeypatch
```python
@pytest.fixture
def sample_csv(tmp_path):                      # tmp_path = a fresh temporary folder
    p = tmp_path / "data.csv"
    p.write_text("name,score\nA,10\nB,20\n", encoding="utf-8")
    return p

def test_load(sample_csv):
    import pandas as pd
    assert pd.read_csv(sample_csv)["score"].sum() == 30

def test_env(monkeypatch):
    monkeypatch.setenv("API_KEY", "fake")
    monkeypatch.setattr("builtins.input", lambda _: "42")   # fake user input
```

## Mocking network/time
```python
from unittest.mock import patch, MagicMock

def test_fetch_title():
    fake = MagicMock(status_code=200, text="<title>Hi</title>")
    with patch("mymodule.requests.get", return_value=fake) as get:
        assert mymodule.fetch_title("http://x") == "Hi"
        get.assert_called_once()
```
Patch where the name is USED (mymodule.requests), not where it is defined. Never call real paid/slow services in tests.

## What to test (edge cases checklist)
Empty input, one item, duplicates, None, wrong type, negative/zero, huge value, unicode and spaces, missing file or column, already-existing output file, bad date format.

## Habits
- Write the failing test first when fixing a bug (it proves the fix), then make it pass.
- One behaviour per test; clear names (test_average_empty_raises).
- Tests must not depend on each other or on the order, the clock, or the internet.
- unittest also works (python -m unittest) but pytest needs less code.
- Coverage: python -m pip install pytest-cov ; python -m pytest --cov=myapp.
- Quick self-check without a framework: put "assert" lines under if __name__ == "__main__": for tiny scripts.
