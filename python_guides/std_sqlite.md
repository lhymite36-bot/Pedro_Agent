<!-- keywords: sqlite3, sqlite, database, sql, query, insert, select, update, delete, cursor, commit, parameterized, placeholder, table, create table, subquery, pandas read_sql, db, executemany, row_factory, connection, injection -->
# sqlite3: SQL from Python (built in, no server)

```python
import sqlite3
from pathlib import Path

DB = Path(__file__).with_name("shop.db")

def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row           # rows behave like dicts: row["name"]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

with get_conn() as conn:                     # "with conn" commits on success, rolls back on error (does NOT close)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            city TEXT
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL REFERENCES customers(id),
            amount REAL NOT NULL,
            ordered_on TEXT NOT NULL            -- ISO date text: 2026-12-10
        )""")
    conn.execute("INSERT INTO customers (name, city) VALUES (?, ?)", ("Asha", "Delhi"))
    conn.executemany("INSERT INTO orders (customer_id, amount, ordered_on) VALUES (?, ?, ?)",
                     [(1, 250.0, "2026-12-01"), (1, 90.5, "2026-12-05")])

    rows = conn.execute("SELECT name, city FROM customers WHERE city = ?", ("Delhi",)).fetchall()
    for r in rows:
        print(r["name"], r["city"])
conn.close()
```
## Rules
- ALWAYS use ? placeholders with a tuple of values. Never build SQL with f-strings from user text (SQL injection and quote bugs). Table or column names cannot be placeholders: check them against a fixed list.
- A single value needs a one-item tuple: ("Delhi",) - not ("Delhi").
- fetchone() -> one row or None; fetchall() -> list; iterate the cursor for big results.
- Dates are stored as text/ISO strings; compare with BETWEEN '2026-12-01' AND '2026-12-31'.
- "database is locked": another connection is writing; keep transactions short and close connections.
- Check what is inside: SELECT name FROM sqlite_master WHERE type = 'table';

## Subqueries (Pedro's preferred way instead of JOINs)
```python
# customers who ordered more than the average order amount
sql = """
SELECT name FROM customers
WHERE id IN (SELECT customer_id FROM orders WHERE amount > (SELECT AVG(amount) FROM orders))
"""
# each customer's total, using a scalar subquery (no table aliases needed)
sql = """
SELECT name,
       (SELECT SUM(amount) FROM orders WHERE orders.customer_id = customers.id) AS total_spent
FROM customers
ORDER BY total_spent DESC
"""
```

## With pandas
```python
import pandas as pd
df = pd.read_sql_query("SELECT * FROM orders WHERE amount > ?", conn, params=(100,))
df.to_sql("orders_copy", conn, if_exists="replace", index=False)
```
