"""Python knowledge pack: the working method for coding plus practical Python reference.

The pack is a folder of small markdown files (python_guides/, split by topic and by "## " section) that works
offline. Nothing is downloaded and no model is called to find things:

  for_prompt(text)            the few most relevant sections (about 1 to 4 KB) for system_prompt() when a message
                              is about Python or code; "" otherwise. Keeps free models inside their context.
  python_guide(topic)         a whole topic file (like blender_guide).
  python_knowledge_search(q)  the best sections for a query.
  python_run_check(path)      run a script (or pytest, or just compile it), read the traceback, get the playbook fix.

Extra notes: any *.md file in <storage>/python_knowledge/ is searched too.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

GUIDES = Path(__file__).resolve().parent / "python_guides"
MAX_CHUNK = 1800            # characters per retrievable chunk
DEFAULT_BUDGET = 3800       # characters of reference put in a prompt
COMPACT_BUDGET = 2200       # for the fast / small-model path

METHOD = (
    "Coding method (follow it for any code task): 1) Understand the goal; read the existing files before changing them. "
    "2) Make a short plan (3-6 steps). 3) Write COMPLETE runnable files: every import, no placeholders, no '...', no TODO. "
    "4) RUN the code (python_run_check, self_heal_execution, or build_local_program with run true); never say it works without running it. "
    "5) On an error read the traceback from the last line up, find the root cause, fix, rerun; change one thing at a time; "
    "look the error up with python_knowledge_search or python_guide debugging_playbook. "
    "6) Test edge cases: empty input, missing file or column, wrong type, bad number. "
    "7) For a window or web page take a screenshot and check it. "
    "8) Keep changes small and focused, use well-known libraries, give clear error messages, free tools only. "
    "9) Finish with a brief report: what was built, the full path of every file, how to run it."
)
METHOD_SHORT = ("Method: plan briefly, write complete runnable code (no placeholders), run it, fix from the traceback, "
                "test edge cases, check UIs with a screenshot, report file paths.")

_STOP = set("""a an and are as at be but by can could do does for from had has have how i if in into is it its just me my
of on or our so some that the their them then there these they this to up us was we what when where which who why will
with would you your please want need make get use using should about also like any all not no yes ok okay hey hi hello
can't dont don't isnt isn't thing things stuff one two new old then than too very more most much many""".split())

STRONG = re.compile(
    r"\b(python|ursina|panda3d|simplepbr|pygame|pyopengl|opengl|moderngl|glsl|bpy|three\.?js|webgl|pandas|numpy|matplotlib|seaborn|openpyxl|pytest|pip|venv|virtualenv|pyinstaller|tkinter|flask|fastapi|"
    r"sqlite3?|jupyter|dataframe|traceback|pyautogui|playwright|beautifulsoup|bs4|scipy|sklearn|scikit-learn|"
    r"pypi|virtual environments?|requirements\.txt|asyncio|pylint|ruff|dataclass|docstring|decorators?|generators?|comprehensions?|lambda|"
    r"pep ?8|f-strings?|type hints?|iterators?|context managers?|unit tests?|palindrome|fibonacci|factorial|armstrong|fizzbuzz)\b|\.py\b|\b[A-Za-z]+Error\b|"
    r"\bimport\s+\w+|\bdef\s+\w+\(|\bModuleNotFound", re.I)
WEAK = re.compile(
    r"\b(code|coding|coder|script|scripts|program|programs|function|functions|bug|bugs|debug|debugging|algorithm|csv|json|"
    r"regex|loop|variable|syntax|compile|sql|query|queries|exe|automate|automation|scrape|scraping|excel|spreadsheet|"
    r"chart|plot|graph|library|module|package|api|database|unit test|refactor|app|tool|3d|game|shader|render|mesh)\b", re.I)
BUILD_VERB = re.compile(r"\b(build|make|write|create|code|fix|debug|develop|implement|generate|automate|script|program|"
                        r"convert|refactor|improve|repair|solve|run|test|app)\b", re.I)
ERROR_NAME = re.compile(r"\b([A-Z][A-Za-z]+(?:Error|Exception|Warning)|StopIteration|KeyboardInterrupt|SystemExit)\b")

_WANTS_EXAMPLE = re.compile(r"example|walk ?through|worked|end to end|step by step|build|make|create|app|website|tkinter|flask|expense|notes|analysis|dashboard")
_lock = threading.Lock()
_CACHE: dict[str, Any] = {}


# ---------- loading ----------
def _extra_dir() -> Path | None:
    try:
        import agent_config

        folder = agent_config.storage_dir() / "python_knowledge"
        return folder if folder.is_dir() else None
    except Exception:
        return None


def _tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z][a-z0-9_.+#]*|\d+", (text or "").lower()):
        w = w.strip(".")
        if len(w) > 1 and w not in _STOP:
            out.append(w)
            if "_" in w or "." in w:           # read_csv -> read, csv ; pd.read_csv -> pd, read, csv
                out.extend(p for p in re.split(r"[_.]", w) if len(p) > 1 and p not in _STOP and p != w)
    return out


def _split_sections(text: str) -> list[tuple[str, str]]:
    """Split a markdown file at '## ' headings, ignoring '#' lines inside code fences."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            sections.append((line[3:].strip(), [line]))
        elif not in_fence and line.startswith("# ") and not sections[-1][0] and not sections[-1][1]:
            sections[-1] = (line[2:].strip(), [line])
        else:
            sections[-1][1].append(line)
    return [(h, "\n".join(body).strip()) for h, body in sections if "\n".join(body).strip()]


def _chunks(heading: str, body: str) -> list[str]:
    """Break a long section into pieces of at most MAX_CHUNK characters, never inside a code fence."""
    if len(body) <= MAX_CHUNK:
        return [body]
    blocks, cur, in_fence = [], [], False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        cur.append(line)
        if not in_fence and not line.strip():
            blocks.append("\n".join(cur)); cur = []
    if cur:
        blocks.append("\n".join(cur))
    lines_split: list[str] = []
    for block in blocks:                      # a block with no blank line (a big table) is cut by lines
        if len(block) <= MAX_CHUNK:
            lines_split.append(block)
            continue
        cur2 = ""
        for ln in block.splitlines():
            if cur2 and len(cur2) + len(ln) > MAX_CHUNK:
                lines_split.append(cur2); cur2 = ""
            cur2 += ln + "\n"
        if cur2:
            lines_split.append(cur2)
    blocks = lines_split
    pieces, acc = [], ""
    for block in blocks:
        if acc and len(acc) + len(block) > MAX_CHUNK:
            pieces.append(acc.strip()); acc = ""
        acc += block + "\n"
    if acc.strip():
        pieces.append(acc.strip())
    head = f"## {heading} (continued)\n" if heading else ""
    return [p if i == 0 else head + p for i, p in enumerate(pieces)]


def _load() -> dict[str, Any]:
    with _lock:
        if "files" in _CACHE:
            return _CACHE
        files: dict[str, dict[str, Any]] = {}
        folders = [GUIDES]
        extra = _extra_dir()
        if extra:
            folders.append(extra)
        for folder in folders:
            for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
                try:
                    text = path.read_text(encoding="utf-8")
                except OSError:
                    continue
                m = re.match(r"\s*<!--\s*keywords:(.*?)-->", text, re.S)
                keywords = [k.strip().lower() for k in (m.group(1).split(",") if m else []) if k.strip()]
                body = text[m.end():] if m else text
                chunks = []
                for heading, section in _split_sections(body):
                    for piece in _chunks(heading, section):
                        chunks.append({"file": path.stem, "heading": heading or path.stem.replace("_", " "),
                                       "text": piece, "tokens": _tokens(piece), "head_tokens": set(_tokens(heading))})
                files[path.stem] = {"keywords": keywords, "chunks": chunks, "text": body.strip(), "extra": folder is not GUIDES}
        df: dict[str, int] = {}
        total = 0
        for info in files.values():
            for ch in info["chunks"]:
                total += 1
                for t in set(ch["tokens"]):
                    df[t] = df.get(t, 0) + 1
        lens = [len(ch["tokens"]) for info in files.values() for ch in info["chunks"]] or [150]
        _CACHE.update(files=files, df=df, total=max(total, 1), avg_len=sum(lens) / len(lens))
        return _CACHE


def reset() -> None:
    """Forget the loaded pack (tests, or after adding notes)."""
    with _lock:
        _CACHE.clear()


def topics() -> list[str]:
    return sorted(_load()["files"])


# ---------- intent ----------
def user_part(text: str) -> str:
    """Drop a bot wrapper like '[You are the bot ...]' so only the real request is matched."""
    raw = text or ""
    if raw.startswith("[You are the bot") and "\n]\n\n" in raw:
        raw = raw.split("\n]\n\n", 1)[1]
    return raw[:6000]


def strength(text: str) -> int:
    """2 = clearly about Python/code, 1 = maybe, 0 = no."""
    t = user_part(text)
    if STRONG.search(t):
        return 2
    return 1 if WEAK.search(t) else 0


# ---------- scoring ----------
def _score(chunk: dict[str, Any], info: dict[str, Any], q_tokens: set[str], q_text: str, df: dict[str, int], total: int,
           avg_len: float = 150.0) -> float:
    score = 0.0
    body = chunk["tokens"]
    for t in q_tokens:
        idf = math.log(1 + total / (1 + df.get(t, 0)))
        if t in chunk["head_tokens"]:
            score += 4 * idf
        n = body.count(t)
        if n:
            norm = 0.25 + 0.75 * (len(body) / avg_len)
            score += idf * (n * 2.2) / (n + 1.2 * norm)
    kw_hits = 0.0
    for k in info["keywords"]:
        if len(k) < 3:
            continue
        if re.search(r"(?<![a-z0-9_])" + re.escape(k) + r"(?![a-z0-9_])", q_text):
            kw_hits += 5 if " " in k else 3
    stem = set(chunk["file"].split("_"))
    score += 3.0 * len(q_tokens & stem)           # the question names the topic file itself (pandas -> data_pandas)
    score += min(kw_hits, 15) * 1.2
    if chunk["file"].startswith("example_") and not _WANTS_EXAMPLE.search(q_text):
        score *= 0.6                            # long worked examples only when the question is about building that kind of thing
    return score


def search(query: str, limit: int = 4, per_file: int = 2) -> list[dict[str, Any]]:
    data = _load()
    q_text = user_part(query).lower()
    q_tokens = set(_tokens(q_text))
    if not q_tokens:
        return []
    scored = []
    for name, info in data["files"].items():
        for ch in info["chunks"]:
            s = _score(ch, info, q_tokens, q_text, data["df"], data["total"], data["avg_len"])
            if s > 0:
                scored.append((s, ch))
    scored.sort(key=lambda x: -x[0])
    out, used = [], {}
    for s, ch in scored:
        if used.get(ch["file"], 0) >= per_file:
            continue
        used[ch["file"]] = used.get(ch["file"], 0) + 1
        out.append({"score": round(s, 1), "file": ch["file"], "heading": ch["heading"], "text": ch["text"]})
        if len(out) >= limit:
            break
    return out


def error_hints(text: str, limit: int = 3) -> list[str]:
    """Rows of the debugging playbook table whose error name appears in the text (a traceback or a question)."""
    names = [n for n in ERROR_NAME.findall(text or "")]
    if "ModuleNotFoundError" in names and "ImportError" not in names:
        pass
    info = _load()["files"].get("debugging_playbook")
    if not info or not names:
        return []
    rows = [ln for ln in info["text"].splitlines() if ln.startswith("| ") and not ln.startswith("| Error") and not ln.startswith("|---")]
    hints, seen = [], set()
    for name in names:
        for row in rows:
            first = row.split("|")[1].strip() if row.count("|") >= 3 else ""
            if name.lower() in first.lower() and row not in seen:
                seen.add(row)
                cells = [c.strip() for c in row.strip("|").split("|")]
                if len(cells) >= 3:
                    hints.append(f"{cells[0]}: usual cause - {cells[1]}. Fix - {cells[2]}")
        if len(hints) >= limit:
            break
    return hints[:limit]


def for_prompt(text: str, budget: int = DEFAULT_BUDGET, compact: bool = False) -> str:
    """Reference block for the system prompt of this turn; empty when the message is not about code."""
    try:
        t = user_part(text)
        level = strength(t)
        if not level or not _GUIDES_OK():
            return ""
        results = search(t, limit=4 if not compact else 2, per_file=2 if not compact else 1)
        floor = 5.0 if level == 1 else 4.0
        results = [r for r in results if r["score"] >= floor]
        if level == 1 and results:
            results = [r for r in results if r["score"] >= max(floor, 0.5 * results[0]["score"])]
        parts: list[str] = []
        building = bool(BUILD_VERB.search(t)) and (level == 2 or results)
        if building:
            parts.append(METHOD_SHORT if compact else METHOD)
        hints = error_hints(t)
        if hints:
            parts.append("Known fixes: " + " | ".join(hints))
        if not results and not hints and not building:
            return ""
        used = sum(len(p) for p in parts)
        if results:
            parts.append("Python reference (saved on this PC; use it, do not paste it back or mention it unless asked):")
            for r in results:
                piece = f"### {r['file']} > {r['heading']}\n{r['text']}"
                if used + len(piece) > budget and len(parts) > 1:
                    continue
                parts.append(piece[: max(600, budget - used)] if used + len(piece) > budget else piece)
                used += len(piece)
        if len(parts) == 1 and parts[0] in (METHOD, METHOD_SHORT) and level == 1:
            return ""
        return "\n".join(parts)
    except Exception:
        return ""


def _GUIDES_OK() -> bool:
    return bool(_load()["files"])


# ---------- tools ----------
def _ok(**kw: Any) -> dict[str, Any]:
    return {"ok": True, **kw}


def _err(msg: str, **kw: Any) -> dict[str, Any]:
    return {"ok": False, "error": msg, **kw}


def python_guide(topic: str = "") -> dict[str, Any]:
    """Return a whole topic file (coding_method, debugging_playbook, data_pandas, ...). topic 'list' lists them."""
    files = _load()["files"]
    t = re.sub(r"[^a-z0-9]", "", str(topic or "").lower())
    if not t or t in ("list", "topics", "index"):
        return _ok(topics=sorted(files), message="Pick one and call python_guide with its name.")
    for name in sorted(files):
        if t == name.replace("_", ""):
            return _ok(topic=name, guide=files[name]["text"])
    hits = [n for n in sorted(files) if t in n.replace("_", "") or n.replace("_", "") in t]
    if not hits:
        best = search(topic, limit=1)
        hits = [best[0]["file"]] if best else []
    if hits:
        return _ok(topic=hits[0], guide=files[hits[0]]["text"])
    return _err("No guide by that name.", topics=sorted(files))


def python_knowledge_search(query: str, limit: int = 4) -> dict[str, Any]:
    """Best matching sections of the Python knowledge pack for a question or an error message."""
    if not str(query or "").strip():
        return _err("Say what to look up, e.g. 'read csv with pandas' or 'KeyError in dictionary'.")
    results = search(query, limit=max(1, min(8, int(limit or 4))))
    return _ok(results=[{"file": r["file"], "section": r["heading"], "text": r["text"]} for r in results],
               known_fixes=error_hints(query), message=f"{len(results)} section(s) found.")


def _traceback_summary(stderr: str, script: Path) -> dict[str, Any]:
    lines = [ln for ln in (stderr or "").strip().splitlines() if ln.strip()]
    info: dict[str, Any] = {}
    if lines:
        info["error_line"] = lines[-1][:400]
    frames = re.findall(r'File "([^"]+)", line (\d+)', stderr or "")
    mine = [f for f in frames if Path(f[0]).name == script.name or str(script.parent) in f[0]]
    pick = (mine or frames or [None])[-1]
    if pick:
        info["where"] = f"{pick[0]} line {pick[1]}"
        try:
            src = Path(pick[0]).read_text(encoding="utf-8", errors="replace").splitlines()
            n = int(pick[1])
            info["code"] = "\n".join(f"{i + 1}: {src[i]}" for i in range(max(0, n - 3), min(len(src), n + 2)))
        except Exception:
            pass
    return info


def python_run_check(path: str, args: str = "", mode: str = "run", timeout_seconds: int = 30) -> dict[str, Any]:
    """Run a Python file you wrote (mode run), run its tests (mode test), or only check it compiles (mode compile).

    Returns the exit code, the output, the traceback summary (error line, file and line, the code around it) and
    known fixes from the debugging playbook, so the next step is: fix that line and run again."""
    import shlex

    import agent_core as agent
    import self_heal

    try:
        mode = str(mode or "run").lower()
        if mode not in ("run", "test", "compile"):
            return _err("mode must be run, test or compile.")
        target = Path(os.path.expanduser(str(path or "").strip().strip('"')))
        if mode == "test" and (target.is_dir() or not target.suffix):
            folder = target.resolve()
            if not agent._path_is_allowed(folder) or not folder.is_dir():
                return _err("That folder is not allowed or does not exist.")
            script = folder
            command = [sys.executable, "-m", "pytest", "-q", "-x", "--tb=short", "--maxfail=3"]
            cwd = folder
        else:
            script = self_heal._resolve(str(path))
            source = script.read_text(encoding="utf-8")
            problem = self_heal._check_source(script, source)
            if problem and not problem.startswith("SyntaxError"):
                return _err(problem, path=str(script))
            if problem:
                try:
                    compile(source, str(script), "exec")
                except SyntaxError as exc:
                    return _ok(status="failed", mode=mode, returncode=1, path=str(script),
                               error_line=f"SyntaxError: {exc.msg}", where=f"{script} line {exc.lineno}",
                               code="\n".join(f"{i + 1}: {ln}" for i, ln in enumerate(source.splitlines()) if abs(i + 1 - int(exc.lineno or 1)) <= 2),
                               known_fixes=error_hints("SyntaxError IndentationError"),
                               next="Fix that line, then call python_run_check again.")
            if mode == "compile":
                return _ok(status="ready", mode=mode, returncode=0, path=str(script), message="The file compiles. Now run it.")
            cwd = script.parent
            command = [sys.executable, "-m", "pytest", "-q", "-x", "--tb=short", str(script)] if mode == "test" else [sys.executable, str(script)]
        if args:
            command += shlex.split(args, posix=(os.name != "nt"))
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "MPLBACKEND": os.environ.get("MPLBACKEND", "Agg")}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        timeout = max(5, min(int(timeout_seconds or 30), 120))
        try:
            done = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout, stdin=subprocess.DEVNULL, env=env, creationflags=flags, shell=False)
            code, out, err = done.returncode, done.stdout or "", done.stderr or ""
        except subprocess.TimeoutExpired as exc:
            code = 124
            out = exc.stdout if isinstance(exc.stdout, str) else ""
            err = (exc.stderr if isinstance(exc.stderr, str) else "") + f"\nTimed out after {timeout}s (a loop that never ends, or waiting for input?)."
        except OSError as exc:
            return _err(f"Could not start Python: {exc}")
        out, err = agent._scrub(out), agent._scrub(err)
        result: dict[str, Any] = {"mode": mode, "returncode": code, "path": str(script),
                                  "stdout": out[-3000:], "stderr": err[-2500:]}
        if code == 0:
            result.update(status="ready", message="It ran without errors. Check that the output is what was asked for.")
        else:
            summary = _traceback_summary(err if err.strip() else out, script if script.is_file() else Path("x.py"))
            result.update(status="failed", **summary,
                          known_fixes=error_hints(err + "\n" + out),
                          next="Fix the root cause at that line (one change), then call python_run_check again.")
        return _ok(**result)
    except AssertionError:
        raise
    except Exception as exc:
        return _err(f"python_run_check failed: {exc}")


DECLARATIONS = [
    {"name": "python_guide",
     "description": ("Read a topic from Ped Bot's Python knowledge pack: coding_method (how to code well), debugging_playbook (errors -> fixes), "
                     "data_pandas, std_files_paths, gui_tkinter, testing_pytest, example_* worked examples, pedro_preferences, ... "
                     "Call with topic 'list' to see all. Use it before writing or fixing Python."),
     "parameters": {"type": "object", "properties": {"topic": {"type": "string"}}, "required": ["topic"]}},
    {"name": "python_knowledge_search",
     "description": "Search the Python knowledge pack for a question, task or error message; returns the best sections and known fixes.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["query"]}},
    {"name": "python_run_check",
     "description": ("Run a .py file you wrote and get the result: exit code, output, traceback summary (error line, file and line, code around it) "
                     "and known fixes. mode 'run' (default), 'test' (pytest on a file or folder) or 'compile'. Use it after every edit "
                     "until it passes; do not say code works before this shows status ready."),
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Full path of the .py file (or the folder for mode test)."},
         "args": {"type": "string", "description": "Optional command-line arguments."},
         "mode": {"type": "string", "enum": ["run", "test", "compile"]},
         "timeout_seconds": {"type": "integer"}}, "required": ["path"]}},
]
TOOLS = {"python_guide": python_guide, "python_knowledge_search": python_knowledge_search, "python_run_check": python_run_check}
