<!-- keywords: example, worked example, script, csv, command line, cli, argparse, end to end, sales summary, tests, run fix loop, walkthrough, build a script -->
# Worked example 1: a command-line script (CSV sales summary), built with the code-run-fix loop

**Task:** "Make a tool that reads a sales CSV (city, product, qty, price) and prints the revenue per city."

## Step 1 - understand + plan (say it in 4 lines)
- Input: CSV path argument. Output: printed table, top N cities. Errors: missing file, missing column, bad numbers -> clear message, non-zero exit code.
- Files: sales_summary.py (the tool), test_sales_summary.py (tests). Libraries: csv, argparse, pathlib (all standard library, nothing to install).
- Test plan: normal file, one bad number line, missing column, missing file.

## Step 2 - write complete files
```python
"""Summarise a sales CSV: total and average per city, top products. Usage: python sales_summary.py sales.csv"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

REQUIRED = {"city", "product", "qty", "price"}


def load_rows(path: Path) -> list[dict]:
    """Read the CSV and return rows with qty/price converted to numbers."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing column(s): {', '.join(sorted(missing))}")
        rows = []
        for line_no, row in enumerate(reader, start=2):   # line 1 is the header
            try:
                row["qty"] = int(row["qty"])
                row["price"] = float(row["price"])
            except ValueError:
                print(f"Skipping line {line_no}: bad number in {row}", file=sys.stderr)
                continue
            rows.append(row)
    return rows


def summarise(rows: list[dict]) -> dict[str, float]:
    """Return revenue per city."""
    totals: dict[str, float] = defaultdict(float)
    for r in rows:
        totals[r["city"].strip().title()] += r["qty"] * r["price"]
    return dict(totals)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Summarise a sales CSV")
    parser.add_argument("csv", type=Path)
    parser.add_argument("-n", "--top", type=int, default=3, help="how many cities to show")
    args = parser.parse_args(argv)
    try:
        rows = load_rows(args.csv)
    except FileNotFoundError:
        print(f"File not found: {args.csv}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Bad file: {exc}", file=sys.stderr)
        return 3
    if not rows:
        print("No usable rows.", file=sys.stderr)
        return 4
    totals = summarise(rows)
    print(f"{len(rows)} rows, total revenue {sum(totals.values()):,.2f}")
    for city, value in sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[: args.top]:
        print(f"{city:<12}{value:>12,.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

```python
import pytest
from sales_summary import load_rows, summarise, main


@pytest.fixture
def csv_file(tmp_path):
    p = tmp_path / "sales.csv"
    p.write_text("city,product,qty,price\ndelhi,pen,2,5\nDelhi,book,1,100\npune,pen,x,5\nPune,pen,3,5\n", encoding="utf-8")
    return p


def test_bad_line_is_skipped(csv_file):
    assert len(load_rows(csv_file)) == 3


def test_totals(csv_file):
    assert summarise(load_rows(csv_file)) == {"Delhi": 110.0, "Pune": 15.0}


def test_missing_column(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("city,qty\nA,1\n", encoding="utf-8")
    assert main([str(p)]) == 3


def test_missing_file(tmp_path):
    assert main([str(tmp_path / "nope.csv")]) == 2
```

## Step 3 - run, read, fix
```text
python sales_summary.py sales.csv
python -m pytest -q
```
Real output from this example: "3 rows, total revenue 125.00" then "Delhi 110.00", "Pune 15.00"; a missing file prints "File not found: nope.csv" and exits with code 2; pytest: 4 passed.

What the loop looks like when something breaks (typical first-run bugs and the fix):
- `KeyError: 'Qty'` -> the header is "Qty" not "qty": normalise headers (row keys lower-case) or fix REQUIRED. Print reader.fieldnames to see the truth.
- `ValueError: invalid literal for int()` -> a blank/"3.5" value: convert with float() then int, or skip with a message (done above).
- `UnicodeDecodeError` -> file saved by Excel: use encoding="utf-8-sig" (done above) or "cp1252".
- Output looks wrong -> compute one city by hand from the CSV and compare.

## Step 4 - report (brief)
"Saved C:\Users\Pedro\Projects\sales\sales_summary.py and test_sales_summary.py. Run: python sales_summary.py sales.csv -n 5. Skips bad lines with a warning; tests pass."

## Lessons
Small functions (load, summarise, main), friendly errors, tests for the edge cases, no placeholders, ran it before claiming it works.
