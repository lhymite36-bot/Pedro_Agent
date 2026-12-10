<!-- keywords: sql, database, mysql, postgres, sqlite, pandas read_sql, query, select, where, group by, order by, having, subquery, in, exists, aggregate, count, sum, avg, window function, case when, sqlalchemy, itvedant sql, practice, join -->
# SQL from Python and SQL reminders

## Connect
```python
import sqlite3, pandas as pd
conn = sqlite3.connect("shop.db")                           # file database, nothing to install
df = pd.read_sql_query("SELECT * FROM orders WHERE amount > ?", conn, params=(100,))

# MySQL / PostgreSQL (free servers): python -m pip install sqlalchemy pymysql   (or psycopg2-binary)
from sqlalchemy import create_engine, text
engine = create_engine("mysql+pymysql://user:password@localhost:3306/shop")     # keep the password in .env, not in code
with engine.connect() as c:
    df = pd.read_sql(text("SELECT * FROM orders WHERE city = :city"), c, params={"city": "Delhi"})
```
Use bound parameters (? or :name). Never format user text into the SQL string.

## SQL cheat-sheet (subquery style)
```sql
SELECT name, city FROM customers WHERE city = 'Delhi' ORDER BY name LIMIT 10;
SELECT city, COUNT(*) AS n, ROUND(AVG(amount), 2) AS avg_amount FROM orders GROUP BY city HAVING COUNT(*) > 5;
-- customers above average spend (subquery, no joins)
SELECT name FROM customers WHERE id IN (SELECT customer_id FROM orders GROUP BY customer_id HAVING SUM(amount) > (SELECT AVG(amount) FROM orders));
-- customers with no orders
SELECT name FROM customers WHERE id NOT IN (SELECT customer_id FROM orders);
SELECT name FROM customers WHERE EXISTS (SELECT 1 FROM orders WHERE orders.customer_id = customers.id);
-- value computed per row with a scalar subquery
SELECT name, (SELECT COUNT(*) FROM orders WHERE orders.customer_id = customers.id) AS order_count FROM customers;
-- case when
SELECT amount, CASE WHEN amount >= 1000 THEN 'high' WHEN amount >= 100 THEN 'mid' ELSE 'low' END AS band FROM orders;
-- second highest
SELECT MAX(amount) FROM orders WHERE amount < (SELECT MAX(amount) FROM orders);
-- window function (SQLite 3.25+, MySQL 8, Postgres)
SELECT customer_id, amount, RANK() OVER (PARTITION BY customer_id ORDER BY amount DESC) AS rk FROM orders;
```
- Order of reading a query: FROM -> WHERE -> GROUP BY -> HAVING -> SELECT -> ORDER BY -> LIMIT. WHERE filters rows, HAVING filters groups.
- NULL: use IS NULL / IS NOT NULL, never = NULL. COUNT(col) skips NULLs, COUNT(*) does not.
- NOT IN with a NULL in the subquery returns nothing; use NOT EXISTS or filter NULLs.
- Pedro prefers subqueries to JOINs (table aliases confuse him). Write queries with full table names (orders.customer_id), no one-letter aliases, and explain in plain words what the inner query returns. Only switch to JOIN if he asks.
- Work out a query step by step: run the inner query alone first, check its output, then wrap it.
