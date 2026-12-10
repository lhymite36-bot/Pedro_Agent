<!-- keywords: datetime, date, time, timedelta, strftime, strptime, timezone, zoneinfo, IST, regex, re, regular expression, match, search, findall, sub, group, pattern, parse date, format date, math, random, decimal, statistics -->
# datetime, regex, and small stdlib helpers

## datetime
```python
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo               # IANA zones (Windows needs: python -m pip install tzdata)

now = datetime.now()                          # local, naive
ist = datetime.now(ZoneInfo("Asia/Kolkata"))  # timezone aware (India, UTC+5:30)
utc = datetime.now(timezone.utc)
d = date.today()

dt = datetime.strptime("10/12/2026 16:30", "%d/%m/%Y %H:%M")   # text -> datetime
dt.strftime("%d %b %Y, %I:%M %p")                              # datetime -> text: '10 Dec 2026, 04:30 PM'
dt.isoformat(); datetime.fromisoformat("2026-12-10T16:30:00")

tomorrow = now + timedelta(days=1)
age_days = (date.today() - date(2006, 1, 12)).days
dt.replace(hour=0, minute=0, second=0, microsecond=0)
dt.weekday()                                  # Monday = 0 ... Sunday = 6
ist.astimezone(ZoneInfo("UTC"))               # convert between zones
```
Format codes: %Y 2026, %y 26, %m 12, %B December, %b Dec, %d 10, %H 24h, %I 12h, %M minute, %S second, %p AM/PM, %A Thursday, %a Thu, %j day of year.
Do not mix naive and aware datetimes (TypeError: can't compare offset-naive and offset-aware). Use time.perf_counter() to time code.

## Regular expressions
```python
import re

text = "Call 98765-43210 or mail pedro@example.com on 2026-12-10"
re.search(r"\d{5}-\d{5}", text).group()                # first match or None -> check before .group()
re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)           # list of all matches
re.sub(r"\s+", " ", "a   b \n c")                      # replace
m = re.match(r"(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})", "2026-12-10")
m["y"], m.groupdict()
pattern = re.compile(r"^\+?\d{10,13}$", re.IGNORECASE)  # compile when reused
bool(pattern.fullmatch("+919876543210"))
for m in re.finditer(r"\b\w+@\w+\.\w+\b", text): print(m.start(), m.group())
```
- Always use raw strings r"..." for patterns.
- Cheatsheet: . any char, \d digit, \w word char, \s space, \b word boundary, ^ start, $ end, * 0+, + 1+, ? 0-1 (also "lazy" after *, +), {n,m} counts, [abc] set, [^abc] not, (a|b) either, (...) group, (?:...) non-capturing.
- Greedy .* grabs too much: prefer [^"]* or .*?
- Do not parse HTML or nested structures with regex; use BeautifulSoup / a real parser.
- pandas: df["col"].str.extract(r"(\d+)"), .str.contains("x", case=False, na=False), .str.replace(r"\D", "", regex=True)

## Other small modules
```python
import math, random, statistics
from decimal import Decimal, ROUND_HALF_UP
math.sqrt(16); math.ceil(2.1); math.floor(2.9); math.isclose(0.1 + 0.2, 0.3)
random.choice(items); random.sample(items, 3); random.randint(1, 6); random.seed(42); random.shuffle(items)
statistics.mean(nums); statistics.median(nums); statistics.stdev(nums)
Decimal("19.99") * 3                                          # exact money maths (build from strings)
Decimal("2.675").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
import uuid; uuid.uuid4().hex
import secrets; secrets.token_urlsafe(16)                     # use secrets, not random, for passwords/tokens
import hashlib; hashlib.sha256(b"text").hexdigest()
import base64; base64.b64encode(b"hi").decode()
import urllib.parse; urllib.parse.quote("a b&c")
```
