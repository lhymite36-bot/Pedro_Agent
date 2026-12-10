<!-- keywords: flask, web app, website, server, route, html, template, jinja, form, api, fastapi, http.server, localhost, port, json api, css, javascript, frontend, backend, streamlit, dashboard, deploy, static files -->
# Small web apps in Python (Flask), plus no-install options

## Flask in one file
Install: python -m pip install flask
```python
from flask import Flask, render_template_string, request, jsonify

app = Flask(__name__)
TASKS: list[dict] = []                       # in-memory; use a JSON file or sqlite3 to persist

PAGE = """
<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tasks</title>
<style>body{font-family:system-ui;max-width:560px;margin:2rem auto;padding:0 1rem}
li.done{text-decoration:line-through;color:#888} input{padding:.5rem;width:70%}</style>
<h1>Tasks</h1>
<form method="post" action="/add"><input name="title" placeholder="New task" required autofocus> <button>Add</button></form>
<ul>{% for t in tasks %}<li class="{{ 'done' if t.done else '' }}">{{ t.title }}
  <a href="/toggle/{{ loop.index0 }}">toggle</a></li>{% else %}<li>Nothing yet.</li>{% endfor %}</ul>
"""

@app.get("/")
def home():
    return render_template_string(PAGE, tasks=TASKS)

@app.post("/add")
def add():
    title = request.form.get("title", "").strip()
    if title:
        TASKS.append({"title": title, "done": False})
    return "", 303, {"Location": "/"}

@app.get("/toggle/<int:i>")
def toggle(i):
    if 0 <= i < len(TASKS):
        TASKS[i]["done"] = not TASKS[i]["done"]
    return "", 303, {"Location": "/"}

@app.get("/api/tasks")
def api_tasks():
    return jsonify(TASKS)

if __name__ == "__main__":
    app.run(debug=True, port=5000)            # open http://127.0.0.1:5000
```
- Jinja auto-escapes variables ({{ x }}), which prevents HTML injection. Use real files templates/index.html and static/style.css for bigger apps.
- "Address already in use": change port. 404: check the route and method. 500: read the traceback in the terminal (debug=True also shows it in the page - turn it OFF when sharing).
- Never run the debug server on a public network.

## Other free options
- Streamlit (python -m pip install streamlit; streamlit run app.py): fastest way to a data dashboard with sliders, tables and charts.
- FastAPI + uvicorn for JSON APIs with automatic docs at /docs.
- Zero-install static site: HTML/CSS/JS files opened in the browser, or: python -m http.server 8000 in the folder.
- Ped Bot App Builder makes plain HTML/CSS/JS apps (no server) and checks them with screenshots.
- Visual check: open the page at phone width (390 px) and desktop width; nothing should overflow horizontally.
