<!-- keywords: performance, slow, speed, optimize, profile, cProfile, timeit, memory, big file, large csv, vectorize, numpy, set lookup, generator, caching, lru_cache, chunks, bottleneck, fast -->
# Performance: measure first, then fix

1. Make it correct. 2. Measure (do not guess). 3. Fix the biggest cost only. 4. Measure again.

## Measuring
```python
import time
t = time.perf_counter()
work()
print(f"{time.perf_counter() - t:.3f}s")

import timeit
timeit.timeit("sum(range(1000))", number=1000)

# whole-program profile (shows where time goes)
#   python -m cProfile -s cumtime script.py | more
import cProfile, pstats
cProfile.run("main()", "prof.out"); pstats.Stats("prof.out").sort_stats("cumtime").print_stats(15)
```
Memory: python -m pip install memory-profiler, or tracemalloc (stdlib). In pandas: df.memory_usage(deep=True).sum().

## Big wins (in order)
1. Right data structure: membership test in a list is O(n), in a set/dict O(1). Convert once: allowed = set(items); if x in allowed.
2. Avoid repeated work in loops: move len(), regex compile, file reads, and lookups outside the loop; cache with functools.lru_cache.
3. Do not build strings with += in a big loop; collect pieces in a list and "".join(parts).
4. Use built-ins and comprehensions (sum, max, sorted, any) - they run in C.
5. Vectorize numeric work: numpy/pandas operations on whole columns instead of Python loops or df.iterrows() / df.apply(axis=1).
```python
df["total"] = df["price"] * df["qty"]                          # fast
df["band"] = np.where(df["total"] > 1000, "high", "low")       # fast conditional
```
6. Read less: pd.read_csv(path, usecols=["a", "b"], dtype={"id": "int32"}, parse_dates=["date"]); category dtype for repeated text: df["city"] = df["city"].astype("category").
7. Big files: process in chunks: for chunk in pd.read_csv(path, chunksize=100_000): ...; or stream lines with a generator.
8. Network: reuse requests.Session(), run requests in a ThreadPoolExecutor, cache responses on disk.
9. Database: add an index on columns used in WHERE/JOIN; select only needed columns; insert with executemany inside one transaction.
10. CPU-bound and still slow: multiprocessing, or numba (free), or move the hot loop to a vectorized form.

## Pitfalls
- Micro-optimizing code that takes 1% of the time.
- Sorting repeatedly inside a loop; use heapq or sort once.
- Copying big DataFrames needlessly; chain operations or use inplace-free pipelines.
- Premature caching without invalidation.
