<!-- keywords: example, worked example, pandas, analysis, data analysis, clean, groupby, chart, excel report, matplotlib, end to end, itvedant, eda, project, dataset -->
# Worked example 2: a pandas analysis (clean -> analyse -> chart -> Excel)

**Task:** "Analyse this sales file: revenue by city and by month, make a chart and an Excel report."

## Plan
1. Load and inspect (head, dtypes, isna().sum(), duplicates). 2. Clean (headers, text spaces/case, numbers stored as text, dates, missing, duplicates). 3. Analyse (groupby city/month/product). 4. Chart (saved PNG, then look at it). 5. Export to Excel (new file). 6. Check one number by hand.

## Complete script (ran successfully; makes its own messy demo data so it works anywhere)
```python
"""Sales analysis: load, clean, analyse, chart, export to Excel."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path("output")
OUT.mkdir(exist_ok=True)


def make_demo_csv(path: Path) -> None:
    """Create a small messy file so the example is runnable without real data."""
    rng = np.random.default_rng(1)
    n = 200
    df = pd.DataFrame({
        "Order ID": np.arange(1, n + 1),
        "Order Date": pd.date_range("2026-01-01", periods=n, freq="D").strftime("%d/%m/%Y"),
        "City ": rng.choice(["delhi", "Pune", " mumbai", "Delhi", "Chennai"], n),
        "Product": rng.choice(["Pen", "Book", "Bag", "Lamp"], n),
        "Qty": rng.integers(1, 6, n).astype(object),
        "Price": rng.choice([5, 120, 450, 899], n).astype(object),
    })
    df.loc[[3, 40], "Qty"] = None                       # missing values
    df.loc[10, "Price"] = "Rs 120"                      # text where a number should be
    df = pd.concat([df, df.iloc[[5]]])                  # a duplicate row
    df.to_csv(path, index=False)


def load_and_clean(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
    df = df.drop_duplicates()
    df["city"] = df["city"].str.strip().str.title()
    df["order_date"] = pd.to_datetime(df["order_date"], dayfirst=True, errors="coerce")
    df["price"] = pd.to_numeric(df["price"].astype(str).str.replace(r"[^\d.]", "", regex=True), errors="coerce")
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    before = len(df)
    df = df.dropna(subset=["qty", "price", "order_date"])
    print(f"Dropped {before - len(df)} unusable rows, kept {len(df)}")
    df["total"] = df["qty"] * df["price"]
    return df


def analyse(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    by_city = (df.groupby("city")["total"].agg(orders="count", revenue="sum", average="mean")
                 .round(2).sort_values("revenue", ascending=False))
    monthly = df.groupby(df["order_date"].dt.to_period("M"))["total"].sum().rename("revenue").to_frame()
    monthly.index = monthly.index.astype(str)
    top_products = df.groupby("product")["total"].sum().sort_values(ascending=False).to_frame("revenue")
    return {"by_city": by_city, "monthly": monthly, "top_products": top_products}


def chart(tables: dict[str, pd.DataFrame]) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    by_city = tables["by_city"].sort_values("revenue")
    axes[0].barh(by_city.index, by_city["revenue"], color="#4C78A8")
    axes[0].set_title("Revenue by city"); axes[0].set_xlabel("Revenue")
    monthly = tables["monthly"]
    axes[1].plot(monthly.index, monthly["revenue"], marker="o", color="#F58518")
    axes[1].set_title("Revenue by month"); axes[1].tick_params(axis="x", rotation=45)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    path = OUT / "sales_charts.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main() -> None:
    raw = OUT / "demo_sales.csv"
    make_demo_csv(raw)
    df = load_and_clean(raw)
    tables = analyse(df)
    print(tables["by_city"])
    print("Chart saved to", chart(tables).resolve())
    with pd.ExcelWriter(OUT / "sales_report.xlsx") as xw:
        for name, table in tables.items():
            table.to_excel(xw, sheet_name=name)
        df.to_excel(xw, sheet_name="clean_data", index=False)
    print("Excel saved to", (OUT / "sales_report.xlsx").resolve())


if __name__ == "__main__":
    main()
```

## What the real run printed
```text
Dropped 2 unusable rows, kept 198
         orders  revenue  average
city
Delhi        73  72596.0   994.47
Chennai      45  48535.0  1078.56
Mumbai       43  45289.0  1053.23
Pune         37  22895.0   618.78
```
Files: output/demo_sales.csv, output/sales_charts.png, output/sales_report.xlsx.

## Checks a careful analyst does
- Row counts before/after each cleaning step (we print how many rows were dropped and why).
- "delhi", "Delhi " and " Delhi" became one city after strip().title() - without this, groupby would split them.
- "Rs 120" was converted with a regex + to_numeric(errors="coerce"); anything still unparseable became NaN and was dropped on purpose (and reported).
- Dates were parsed with dayfirst=True because the file used dd/mm/yyyy (month 5 vs day 5 mix-ups are a classic bug).
- Total revenue equals the sum of the city table: assert df["total"].sum() == by_city["revenue"].sum().
- Open the PNG and check labels are readable.

## Reporting the result in plain words
"Delhi earns the most (72,596) and Pune the least (22,895). 2 rows had missing/unusable values and were dropped. Charts and the Excel report are saved in output/ (full path printed)."

## Variations
Different file: change read_csv options (encoding, sep=";", skiprows). Excel input: pd.read_excel. Power BI / Tableau: export the cleaned CSV and load it there.
