<!-- keywords: numpy, array, ndarray, vectorized, broadcasting, reshape, mean, std, linspace, arange, random, matrix, dot, boolean mask, axis, scipy, statistics, linear algebra, np -->
# numpy essentials

```python
import numpy as np

a = np.array([1, 2, 3, 4]); m = np.array([[1, 2], [3, 4]])
np.zeros((2, 3)); np.ones(3); np.arange(0, 10, 2); np.linspace(0, 1, 5); np.eye(3)
a.shape; a.dtype; a.ndim; a.size; a.reshape(2, 2); m.T; a.astype(float)

a * 2; a + a; a ** 2; np.sqrt(a); np.log(a)          # whole-array maths, no loops
a[a > 2]; a[(a > 1) & (a < 4)]                       # boolean masks (use & | ~ and parentheses)
np.where(a > 2, "big", "small")
a.sum(); a.mean(); a.std(); a.min(); a.argmax(); np.median(a); np.percentile(a, 90)
m.sum(axis=0)    # down the rows -> one value per column;  axis=1 -> one value per row
m @ m            # matrix multiplication (also np.dot)
np.concatenate([a, a]); np.vstack([m, m]); np.hstack([m, m])
np.sort(a); np.argsort(a); np.unique(a, return_counts=True)

rng = np.random.default_rng(42)                      # reproducible random numbers
rng.integers(1, 7, size=10); rng.normal(0, 1, 1000); rng.choice(a, 2, replace=False)
np.isnan(x).sum(); np.nan_to_num(x); np.nanmean(x)   # nan-safe versions
np.corrcoef(x, y)[0, 1]; np.polyfit(x, y, 1)         # correlation, straight-line fit
np.save("a.npy", a); b = np.load("a.npy")
```
- Broadcasting: shapes (3,1) + (1,4) -> (3,4); a (n,) array combines with a (n,m) when the last dimension matches.
- Slices are views (changing them changes the original); use .copy() to detach.
- dtype problems: integer division/overflow with int8/int32; use float64 or int64 for sums.
- "ValueError: operands could not be broadcast together" - print the .shape of both.
- Prefer pandas for labelled tables; numpy for numeric arrays, simulation and image data.
