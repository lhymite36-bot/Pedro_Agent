<!-- keywords: collections, Counter, defaultdict, deque, OrderedDict, namedtuple, ChainMap, itertools, groupby, product, permutations, combinations, chain, islice, accumulate, zip_longest, count most common, frequency, group by, heapq, bisect, sort, sorted key, operator -->
# collections, itertools and friends

## collections
```python
from collections import Counter, defaultdict, deque

words = "the cat and the hat and the bat".split()
c = Counter(words)                   # counts
c.most_common(2)                     # [('the', 3), ('and', 2)]
c["cat"]; c.update(["cat"])

groups = defaultdict(list)           # missing key -> empty list automatically
for w in words:
    groups[len(w)].append(w)
totals = defaultdict(int); totals["x"] += 5

q = deque(maxlen=3)                  # fast appends/pops at both ends; keeps only the last 3
q.append(1); q.appendleft(0); q.pop(); q.popleft()
```

## itertools
```python
import itertools as it

list(it.chain([1, 2], [3]))                          # [1, 2, 3]
list(it.islice(range(100), 5))                       # first 5
list(it.product("ab", [1, 2]))                       # all pairs: ('a',1),('a',2),('b',1),('b',2)
list(it.permutations([1, 2, 3], 2)); list(it.combinations([1, 2, 3], 2))
list(it.accumulate([1, 2, 3, 4]))                    # running total [1, 3, 6, 10]
list(it.zip_longest([1, 2], ["a"], fillvalue=0))
for key, grp in it.groupby(sorted(rows, key=lambda r: r["city"]), key=lambda r: r["city"]):
    print(key, [r["name"] for r in grp])             # groupby needs the data SORTED by the key first
def batched(seq, n):                                  # chunking (it.batched exists in 3.12+)
    it_ = iter(seq)
    while chunk := list(it.islice(it_, n)):
        yield chunk
```

## Sorting and other helpers
```python
from operator import itemgetter, attrgetter
sorted(rows, key=itemgetter("age"), reverse=True)
sorted(rows, key=lambda r: (r["city"], -r["age"]))   # multi-key: city A-Z, age high-low
import heapq; heapq.nlargest(3, nums); heapq.nsmallest(3, nums)
import bisect; bisect.insort(sorted_list, 5)
```

## Quick recipes
```python
dict(zip(keys, values))                    # build dict from two lists
{v: k for k, v in d.items()}               # invert a dict
sorted(d.items(), key=lambda kv: kv[1], reverse=True)[:5]    # top 5 by value
list(dict.fromkeys(items))                 # remove duplicates, keep order
flat = [x for sub in nested for x in sub]  # flatten one level
```
