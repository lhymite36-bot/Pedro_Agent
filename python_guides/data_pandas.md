<!-- keywords: pandas, dataframe, series, read_csv, read_excel, groupby, merge, join, pivot, pivot_table, filter, loc, iloc, dropna, fillna, isna, duplicates, astype, to_datetime, apply, sort_values, value_counts, describe, agg, rename, concat, clean data, data cleaning, analysis, csv, excel, column, rows, missing values, outliers, resample, cumsum, rank, query, melt, crosstab, merge -->
# pandas: load, clean, analyse

Install: python -m pip install pandas openpyxl
```python
import pandas as pd
```

## Load, read files (read_csv, read_excel) and look
```python
df = pd.read_csv("sales.csv", encoding="utf-8-sig", parse_dates=["order_date"])   # encoding="latin-1" if utf-8 fails
df = pd.read_excel("sales.xlsx", sheet_name="Sheet1")        # needs openpyxl
df.head(); df.tail(3); df.shape; df.columns.tolist(); df.dtypes; df.info(); df.describe(include="all")
df["city"].value_counts(dropna=False); df["city"].unique(); df.nunique()
df.isna().sum()                                              # missing values per column
df.duplicated().sum()
```
ALWAYS look at head(), dtypes and isna().sum() first. Print df.columns.tolist() to catch hidden spaces/case.

## Clean data (columns, types, missing, duplicates)
```python
df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
df = df.drop_duplicates()
df["price"] = pd.to_numeric(df["price"].astype(str).str.replace("[$,₹]", "", regex=True), errors="coerce")
df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce", dayfirst=True)
df["city"] = df["city"].str.strip().str.title()
df["qty"] = df["qty"].fillna(0).astype(int)
df = df.dropna(subset=["customer_id"])                       # drop rows missing a key field
df = df.rename(columns={"cust": "customer"})
df["region"] = df["region"].replace({"N": "North", "S": "South"})
```
Decide on purpose for missing values: drop, fill with 0/median/"Unknown", or keep and explain.

## Select columns and filter rows (loc, query, isin)
```python
df["price"]; df[["name", "price"]]                           # column(s)
df.loc[df["price"] > 100, ["name", "price"]]                  # rows by condition, chosen columns
df[(df["city"] == "Delhi") & (df["qty"] >= 2)]                # & | ~ with PARENTHESES (not and/or)
df[df["city"].isin(["Delhi", "Pune"])]
df[df["name"].str.contains("pro", case=False, na=False)]
df.query("price > 100 and city == 'Delhi'")
df.iloc[0:5, 0:3]                                            # by position
df.loc[mask, "status"] = "VIP"                               # safe assignment (avoids SettingWithCopyWarning)
```

## New columns
```python
df["total"] = df["price"] * df["qty"]
df["month"] = df["order_date"].dt.to_period("M")             # or .dt.month, .dt.year, .dt.day_name()
import numpy as np
df["band"] = np.where(df["total"] > 1000, "high", "low")
df["tier"] = pd.cut(df["total"], bins=[0, 100, 500, np.inf], labels=["low", "mid", "high"])
df["rank"] = df["total"].rank(ascending=False)
df["running"] = df["total"].cumsum(); df["pct"] = df["total"] / df["total"].sum() * 100
```

## Group by, aggregate, pivot table (groupby, agg)
```python
by_city = df.groupby("city")["total"].sum().sort_values(ascending=False).reset_index()
summary = df.groupby("city").agg(orders=("order_id", "count"), revenue=("total", "sum"), avg=("total", "mean")).round(2)
monthly = df.groupby(df["order_date"].dt.to_period("M"))["total"].sum()
pivot = df.pivot_table(index="city", columns="month", values="total", aggfunc="sum", fill_value=0, margins=True)
top3 = df.nlargest(3, "total"); df.sort_values(["city", "total"], ascending=[True, False])
df.groupby("city")["total"].transform("sum")                 # group result aligned to every row
pd.crosstab(df["city"], df["tier"])
```

## Combine tables (merge, join, concat)
```python
merged = orders.merge(customers, on="customer_id", how="left")     # how: inner/left/right/outer
merged = orders.merge(customers, left_on="cust", right_on="id", validate="m:1")  # validate catches duplicate keys
stacked = pd.concat([jan, feb, mar], ignore_index=True)            # append rows
```
After a merge check len(), isna() on the joined columns, and duplicates. (Pedro's SQL rule is subqueries over JOINs; in pandas, merge is the normal tool - explain it in plain words.)

## Time series, windows
```python
daily = df.set_index("order_date").resample("D")["total"].sum()      # "W" weekly, "MS" month start
df["rolling7"] = df["total"].rolling(7).mean(); df["prev"] = df["total"].shift(1); df["growth"] = df["total"].pct_change()
```

## Outliers and checks
```python
q1, q3 = df["total"].quantile([0.25, 0.75]); iqr = q3 - q1
outliers = df[(df["total"] < q1 - 1.5 * iqr) | (df["total"] > q3 + 1.5 * iqr)]
assert df["order_id"].is_unique
```

## Save
```python
df.to_csv("clean.csv", index=False, encoding="utf-8-sig")
with pd.ExcelWriter("report.xlsx", engine="openpyxl") as xw:
    summary.to_excel(xw, sheet_name="Summary")
    df.to_excel(xw, sheet_name="Data", index=False)
```

## Performance and style
Do not loop with iterrows for calculations - use column operations. Chain steps: (df.query(...).assign(total=lambda d: d.price * d.qty).groupby("city").total.sum()). Use pd.set_option("display.max_columns", None) to see all columns. Pandas 2.x: use df.loc not chained indexing; df["col"] = df["col"].fillna(x) rather than inplace=True.
