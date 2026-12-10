<!-- keywords: requests, http, api, rest, json api, web scraping, beautifulsoup, bs4, scrape, download, schedule, scheduler, cron, task scheduler, automation, email, smtplib, watch folder, watchdog, retry, timeout, headers, rate limit, session, gemini api, groq api, rss -->
# Automation: web requests, scraping, scheduling, email

## requests (HTTP APIs)
Install: python -m pip install requests
```python
import requests

def get_json(url: str, params: dict | None = None) -> dict:
    resp = requests.get(url, params=params, timeout=15, headers={"User-Agent": "PedBot/1.0"})
    resp.raise_for_status()                    # turns 4xx/5xx into an exception
    return resp.json()

r = requests.post("https://httpbin.org/post", json={"a": 1}, timeout=15)   # json= sets header + body
print(r.status_code, r.headers["content-type"], r.json())
```
- ALWAYS set timeout. Use requests.Session() for many calls (keeps the connection).
- 429 = rate limit: sleep and retry with backoff. 401/403 = key/permission problem. Print resp.text[:300] when debugging.
- Retry pattern:
```python
import time
def get_with_retry(url, tries=3):
    for n in range(tries):
        try:
            r = requests.get(url, timeout=15); r.raise_for_status(); return r
        except requests.RequestException as exc:
            if n == tries - 1: raise
            time.sleep(2 ** n)
```
- Download a file: with requests.get(url, stream=True, timeout=30) as r: r.raise_for_status(); open(path, "wb").writelines(r.iter_content(8192)).
- Free APIs only. Keep keys in environment variables. Respect each site's terms and robots.txt.

## Scraping static pages
```python
from bs4 import BeautifulSoup               # python -m pip install beautifulsoup4
html = requests.get("https://example.com", timeout=15).text
soup = BeautifulSoup(html, "html.parser")
title = soup.select_one("h1").get_text(strip=True)
links = [a["href"] for a in soup.select("a[href]")]
rows = [[td.get_text(strip=True) for td in tr.select("td")] for tr in soup.select("table tr")]
```
pandas.read_html(url) reads simple HTML tables in one line. If the page is built by JavaScript (empty HTML), use an API the page calls (browser DevTools > Network) or Playwright (free).

## Scheduling
- Simple loop inside a running program:
```python
import schedule, time           # python -m pip install schedule
schedule.every().day.at("09:00").do(run_report)
schedule.every(30).minutes.do(check_downloads)
while True:
    schedule.run_pending(); time.sleep(1)
```
- Survives reboots: Windows Task Scheduler. Command example (run once to create): schtasks /Create /SC DAILY /ST 09:00 /TN "DailyReport" /TR "C:\Users\Pedro\proj\.venv\Scripts\python.exe C:\Users\Pedro\proj\report.py". Use full paths to python.exe and the script; set the working directory inside the script (os.chdir(Path(__file__).parent)). Log to a file so you can see why it failed.
- Ped Bot has its own Routines page for scheduled bot jobs.

## Watching a folder
Poll with pathlib (list files, compare to the last set) every few seconds, or python -m pip install watchdog for events.

## Sending email (only when the user asks and approves)
```python
import smtplib, ssl, os
from email.message import EmailMessage

msg = EmailMessage(); msg["From"] = me; msg["To"] = to; msg["Subject"] = "Report"
msg.set_content("Attached.")
msg.add_attachment(Path("report.xlsx").read_bytes(), maintype="application", subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename="report.xlsx")
with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
    s.login(me, os.environ["APP_PASSWORD"])          # a Google App Password from the environment, never typed in code
    s.send_message(msg)
```
Never send mail, post, or delete anything without the user's approval.

## Working with other file types
python-docx (Word), PyPDF2/pypdf (read PDFs), reportlab or fpdf2 (make PDFs), Pillow (images: Image.open, resize, save), qrcode, pyttsx3 / edge-tts (speech), moviepy/ffmpeg (video).
```python
from PIL import Image
img = Image.open("photo.jpg"); img.thumbnail((800, 800)); img.save("small.jpg", quality=85)
```
