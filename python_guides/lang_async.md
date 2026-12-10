<!-- keywords: async, await, asyncio, coroutine, concurrent, threading, thread, multiprocessing, concurrent.futures, ThreadPoolExecutor, ProcessPoolExecutor, aiohttp, parallel, gather, GIL, race condition, lock, queue, event loop -->
# Concurrency: asyncio, threads, processes

## Choosing
- Waiting on network/disk (many downloads, API calls): asyncio or ThreadPoolExecutor.
- Heavy CPU work (image processing, number crunching): ProcessPoolExecutor / multiprocessing (the GIL stops threads from running Python code in parallel).
- A GUI that must stay responsive: run the slow work in a thread and send results back to the UI thread (tkinter: root.after / queue).
- Simple scripts: do NOT add concurrency until it is slow.

## asyncio
```python
import asyncio

async def fetch(n: int) -> str:
    await asyncio.sleep(1)                 # a non-blocking wait
    return f"done {n}"

async def main():
    results = await asyncio.gather(fetch(1), fetch(2), fetch(3))   # runs concurrently, ~1s total
    print(results)

asyncio.run(main())                        # start the event loop ONCE at the top level
```
- "await" only works inside "async def". Calling an async function without await just creates a coroutine (warning: coroutine was never awaited).
- Never call blocking code (time.sleep, requests.get) inside a coroutine; use await asyncio.sleep, aiohttp/httpx, or await asyncio.to_thread(func, args).
- Timeouts: await asyncio.wait_for(coro, timeout=5). Limit concurrency: sem = asyncio.Semaphore(10); async with sem: ...
- Jupyter already runs a loop: use await main() directly there.

## Threads
```python
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

urls = ["https://example.com", "https://python.org"]
def get(url):
    return url, requests.get(url, timeout=10).status_code

with ThreadPoolExecutor(max_workers=5) as pool:
    futures = [pool.submit(get, u) for u in urls]
    for fut in as_completed(futures):
        print(fut.result())

import threading
lock = threading.Lock()
with lock:                                 # protect shared state
    counter += 1
```
- threading.Thread(target=f, args=(x,), daemon=True).start(); daemon threads stop when the program ends.
- Pass data between threads with queue.Queue, not shared lists.

## Processes
```python
from concurrent.futures import ProcessPoolExecutor

def heavy(n): return sum(i * i for i in range(n))

if __name__ == "__main__":                 # REQUIRED on Windows for multiprocessing
    with ProcessPoolExecutor() as pool:
        print(list(pool.map(heavy, [10**6, 2 * 10**6])))
```
On Windows always guard process-spawning code with if __name__ == "__main__": (also needed for PyInstaller: call multiprocessing.freeze_support()).
