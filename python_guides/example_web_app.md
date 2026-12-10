<!-- keywords: example, worked example, web app, flask, notes app, website, html, css, form, json storage, test client, screenshot, mobile, responsive, end to end, build a website, backend -->
# Worked example 4: a small web app (Flask notes app with JSON storage)

**Task:** "Make a notes web app I can open in the browser on my PC and phone."

## Plan
- Routes: GET / (page), POST /add, POST /delete/<id>, GET /api/notes. Storage: notes.json next to the script (simple; use sqlite3 if it grows).
- Safety: Jinja auto-escapes text (no HTML injection), blank notes ignored, damaged JSON does not crash, delete of missing id gives 404.
- Checks: pytest with Flask test_client; run the server and screenshot the page at phone width (390 px).

## Complete file notes_app.py (ran, tested, screenshot-checked)
```python
"""Tiny notes web app (Flask). Run: python notes_app.py  then open http://127.0.0.1:5000"""
import json
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template_string, request, url_for

DATA_FILE = Path(__file__).with_name("notes.json")
app = Flask(__name__)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Notes</title>
<style>
  body{font-family:system-ui,Segoe UI,sans-serif;max-width:640px;margin:0 auto;padding:1rem;background:#f6f7fb;color:#1c1e26}
  form{display:flex;gap:.5rem;margin-bottom:1rem} input{flex:1;padding:.7rem;border:1px solid #c9ccd6;border-radius:8px;font-size:1rem}
  button{padding:.7rem 1rem;border:0;border-radius:8px;background:#3b5bdb;color:#fff;font-size:1rem}
  .note{background:#fff;border-radius:10px;padding:.8rem 1rem;margin:.5rem 0;display:flex;justify-content:space-between;gap:1rem}
  .note small{color:#6b7080;display:block} .empty{color:#6b7080;text-align:center;padding:2rem}
  .del{background:#e03131;padding:.4rem .7rem}
</style></head><body>
<h1>Notes</h1>
<form method="post" action="{{ url_for('add') }}">
  <input name="text" placeholder="Write a note…" maxlength="200" required autofocus>
  <button>Add</button>
</form>
{% for n in notes %}
  <div class="note"><div>{{ n.text }}<small>{{ n.when }}</small></div>
    <form method="post" action="{{ url_for('delete', note_id=n.id) }}"><button class="del" aria-label="Delete note">✕</button></form></div>
{% else %}<div class="empty">No notes yet. Add your first one above.</div>{% endfor %}
</body></html>"""


def load_notes() -> list[dict]:
    if not DATA_FILE.exists():
        return []
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []          # a damaged file should not crash the app


def save_notes(notes: list[dict]) -> None:
    DATA_FILE.write_text(json.dumps(notes, indent=2, ensure_ascii=False), encoding="utf-8")


@app.get("/")
def home():
    return render_template_string(PAGE, notes=list(reversed(load_notes())))


@app.post("/add")
def add():
    text = request.form.get("text", "").strip()[:200]
    if text:
        notes = load_notes()
        next_id = max((n["id"] for n in notes), default=0) + 1
        notes.append({"id": next_id, "text": text, "when": datetime.now().strftime("%d %b %Y, %I:%M %p")})
        save_notes(notes)
    return redirect(url_for("home"))


@app.post("/delete/<int:note_id>")
def delete(note_id: int):
    notes = load_notes()
    if not any(n["id"] == note_id for n in notes):
        abort(404)
    save_notes([n for n in notes if n["id"] != note_id])
    return redirect(url_for("home"))


@app.get("/api/notes")
def api_notes():
    return jsonify(load_notes())


if __name__ == "__main__":
    app.run(port=5000)
```

## Tests (5 passed)
```python
import pytest
import notes_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(notes_app, "DATA_FILE", tmp_path / "notes.json")
    return notes_app.app.test_client()


def test_empty_page(client):
    assert b"No notes yet" in client.get("/").data


def test_add_and_list(client):
    client.post("/add", data={"text": "buy pens"})
    assert client.get("/api/notes").get_json()[0]["text"] == "buy pens"
    assert b"buy pens" in client.get("/").data


def test_blank_note_ignored(client):
    client.post("/add", data={"text": "   "})
    assert client.get("/api/notes").get_json() == []


def test_html_is_escaped(client):
    client.post("/add", data={"text": "<script>alert(1)</script>"})
    assert b"<script>alert(1)" not in client.get("/").data


def test_delete_missing_is_404(client):
    assert client.post("/delete/99").status_code == 404
```

## Run and verify
```text
python -m pip install flask
python notes_app.py          # open http://127.0.0.1:5000
python -m pytest -q
```
Visual check: open at 390 px width. The real screenshot showed: heading, input + blue Add button on one row, the note card with date and a red delete button, no horizontal scrolling. Check empty state ("No notes yet") too.

## Typical bugs
- 404 on a route -> wrong path or method (POST vs GET). 405 Method Not Allowed -> the form uses another method than the route.
- "Address already in use" -> another server on the port: change port=.
- Changes not showing -> server not restarted (or debug=True reloader) / browser cache (Ctrl+F5).
- Notes vanish on restart -> data was in a Python list; this version saves to JSON.
- Opening from a phone: use the PC's IP and host="0.0.0.0" ONLY on a trusted network, and turn debug off.

## No-server alternative
For a plain page with no Python backend, App Builder makes HTML/CSS/JS in a folder with localStorage and checks it with screenshots.
