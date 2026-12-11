r"""1.9.6 Project Builder: build big multi-file apps step by step on free models.

A free model cannot hold a whole app in one reply, so the app is built like a person builds it:

  1. project_create   -> its own folder (default Documents\PedBot Projects\<name>), PLAN.md checklist
                         (architecture, files, packages, milestones). Shown to Pedro before anything is built.
  2. project_build    -> after his OK a background worker does one milestone at a time: it gives the model only the
                         project map, the plan, a short progress log and the few files that matter for this step,
                         applies the FILE / EDIT blocks it returns, runs the check (compile, pytest, a smoke run),
                         feeds errors back, retries (generous caps), ticks the item, refreshes PROJECT_MAP.md and
                         makes a checkpoint (local git, or plain snapshots when git is missing).
  3. project_stop / project_resume / project_undo -> state lives in <project>/.pedbot/state.json, so Stop, Resume
                         and Undo survive an app restart; a build that was running resumes when Ped Bot starts.

Workspace tools for coding bots (paths always stay inside the project): project_list_tree, project_read_file
(ranged), project_search_code, project_write_file, project_apply_edit (search/replace), project_run_command
(python / pip / pytest / npm / node in the project's .venv, with a timeout) and project_run_tests.

Models: the best free model for planning and hard fixes, a quicker one for small edits, backoff + resume on rate
limits. Free models and free keys only.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

STATE_DIR = ".pedbot"
SKIP = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", STATE_DIR, ".pytest_cache", "dist", "build",
        ".mypy_cache", ".idea", ".vscode"}
TEXT_EXT = {".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".html", ".htm", ".css", ".json", ".md", ".txt",
            ".toml", ".yaml", ".yml", ".ini", ".cfg", ".csv", ".sql", ".bat", ".cmd", ".ps1", ".sh", ".svg", ".env.example"}
KINDS = {"auto": "pick the best fit", "tkinter": "Python desktop app with tkinter", "pyside": "Python desktop app with PySide6",
         "flask": "Python web app with Flask", "fastapi": "Python web API/app with FastAPI", "pygame": "Python game with Pygame",
         "electron": "desktop app with Electron (HTML/CSS/JS)", "web": "static web app (HTML/CSS/JS, no server)",
         "cli": "Python command-line tool",
         "ursina": "3D game in Python with Ursina (the default for 3D games)",
         "panda3d": "3D app or game in Python with Panda3D + simplepbr",
         "moderngl": "3D app/renderer in Python with pygame + ModernGL (own shaders)",
         "threejs": "3D web app with three.js (HTML/JS, can sit inside Flask or Electron)",
         "blender": "Blender bpy scripts that build models/renders (Blender 5.x, run through Blender)"}
THREE_D = {"ursina", "panda3d", "moderngl", "threejs", "blender"}
KIND_HINTS = {
    "3d": ("3D QUALITY: full quality is the default (Pedro wants it to go all out): PBR materials (metallic/roughness), "
           "real-time shadows from a sun with a 4096 shadow map and soft filtering, post-processing (bloom and SSAO/GTAO), "
           "MSAA, tone mapping, detailed smooth models, vsync off / uncapped FPS with an FPS counter. Also add a --performance "
           "flag (web: ?performance=1) as a fallback: 1024 shadows, no post effects, no MSAA, 60 FPS cap. Keep game rules in a "
           "module with no 3D imports and test it with pytest. The entry file MUST support --screenshot <file.png>: render "
           "about 30 frames, save the picture, quit (web: count frames in window.__frames and keep preserveDrawingBuffer). "
           "Use the check 'shot python main.py' (web: 'shot index.html') on the milestones that change what is drawn."),
    "ursina": "Use Ursina: Entity.default_shader = lit_with_shadows_shader, DirectionalLight(shadows=True), unlit Sky, FirstPersonController, colliders, app.win.saveScreenshot for --screenshot. Package: ursina.",
    "panda3d": "Use Panda3D + panda3d-simplepbr (+ panda3d-gltf for .glb). For --screenshot use window-type offscreen and app.taskMgr.step() a few times before app.win.saveScreenshot. Packages: panda3d, panda3d-simplepbr, panda3d-gltf.",
    "moderngl": "Use pygame + moderngl + numpy (+ pillow). For --screenshot use moderngl.create_standalone_context(require=330) and read a framebuffer into Pillow. Packages: pygame, moderngl, numpy, pillow.",
    "threejs": "Use three.js from an importmap CDN (unpkg three@0.170.0) or npm. MeshStandard/PhysicalMaterial, RoomEnvironment PMREM, PCFSoftShadowMap, EffectComposer with GTAOPass + UnrealBloomPass + OutputPass. Entry index.html.",
    "blender": "Write bpy scripts for run_blender_task: build the scene only (no file paths, no open(), no export/save calls, no os/subprocess). Principled BSDF materials, bevel/subdivision modifiers, area lights, EEVEE (BLENDER_EEVEE in 5.x, BLENDER_EEVEE_NEXT in 4.2-4.4). Test pure-Python helpers with pytest.",
}
TEMPLATES = {
    "3d-game": {"label": "3D game (Ursina)", "kind": "ursina", "name": "My 3D Game",
                "goal": "A first-person 3D game: walk around a detailed arena, collect glowing coins, avoid enemies, score and timer on screen, "
                        "win and lose screens, sound effects, full-quality graphics (PBR, shadows, bloom) with a --performance option."},
    "3d-web": {"label": "3D web page (three.js)", "kind": "threejs", "name": "My 3D Site",
               "goal": "A 3D web page: an interactive product showcase with orbit controls, PBR materials, soft shadows, bloom and ambient "
                       "occlusion, a clean UI overlay, and ?performance=1 for slow PCs."},
    "3d-viewer": {"label": "3D renderer (ModernGL)", "kind": "moderngl", "name": "My 3D Viewer",
                  "goal": "A 3D scene viewer with pygame + ModernGL: PBR shading, shadow map, HDR bloom, mouse orbit camera, --performance option."},
    "desktop-app": {"label": "Desktop app (Tkinter)", "kind": "tkinter", "name": "My Desktop App",
                    "goal": "A desktop app with a clean window, data saved to a local file, and tests for the logic."},
    "web-app": {"label": "Web app (Flask)", "kind": "flask", "name": "My Web App",
                "goal": "A Flask web app with pages, a form, a SQLite database and tests."},
    "2d-game": {"label": "2D game (Pygame)", "kind": "pygame", "name": "My 2D Game",
                "goal": "A 2D Pygame game with a menu, score, levels, sounds and tests for the game rules."},
}
SHOT_TIMEOUT = 150
MAX_ATTEMPTS = 6          # tries per milestone before it is marked stuck
MAX_MILESTONES = 16
COMMAND_TIMEOUT = 180
SMOKE_SECONDS = 5
BUDGET = {"plan": 36000, "code": 26000, "quick": 12000}
BACKOFF = [5, 15, 30, 60, 120, 240]
LONG_WAIT = 600
MAX_WAIT_TOTAL = 6 * 3600
MAX_PARALLEL = 2

model_override: Callable[[str, str], str] | None = None      # tests: (prompt, tier) -> reply text
_lock = threading.RLock()
_threads: dict[str, threading.Thread] = {}
_stops: dict[str, threading.Event] = {}


class RateLimited(RuntimeError):
    """Every free model said 'too many requests' / 'busy' for now."""


class Stopped(RuntimeError):
    """Pedro pressed Stop."""


# ---------------------------------------------------------------- folders and state
def projects_root() -> Path:
    raw = os.environ.get("PEDBOT_PROJECTS", "").strip().strip('"')
    root = Path(raw).expanduser() if raw else Path.home() / "Documents" / "PedBot Projects"
    root.mkdir(parents=True, exist_ok=True)
    return root


def slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9 _-]+", "", str(name or "")).strip()
    s = re.sub(r"\s+", " ", s)[:48].strip()
    return s or "My App"


def _registry_file() -> Path:
    try:
        import agent_config

        base = agent_config.storage_dir()
    except Exception:
        base = Path.home() / ".pedbot"
    base.mkdir(parents=True, exist_ok=True)
    return base / "project_builder.json"


def _registry() -> dict[str, str]:
    try:
        data = json.loads(_registry_file().read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _register(name: str, path: Path) -> None:
    with _lock:
        reg = _registry()
        reg[name] = str(path)
        _registry_file().write_text(json.dumps(reg, indent=2), encoding="utf-8")


def _find(project: str) -> Path | None:
    key = str(project or "").strip()
    if not key:
        return None
    reg = _registry()
    for name, path in reg.items():
        if name.casefold() == key.casefold() or slug(name).casefold() == slug(key).casefold():
            p = Path(path)
            if (p / STATE_DIR / "state.json").is_file():
                return p
    cand = Path(key).expanduser()
    if cand.is_absolute() and (cand / STATE_DIR / "state.json").is_file():
        return cand
    cand = projects_root() / slug(key)
    return cand if (cand / STATE_DIR / "state.json").is_file() else None


def _state_path(root: Path) -> Path:
    return root / STATE_DIR / "state.json"


def _stop_file(root: Path) -> Path:
    """Exists while Pedro has pressed Stop; survives restarts, so a stopped build never resumes by itself."""
    return root / STATE_DIR / "STOP"


def _stopped(root: Path, stop: threading.Event | None) -> bool:
    return bool((stop is not None and stop.is_set()) or _stop_file(root).exists())


def load_state(root: Path) -> dict[str, Any]:
    return json.loads(_state_path(root).read_text(encoding="utf-8"))


def save_state(root: Path, state: dict[str, Any]) -> None:
    state["updated"] = time.time()
    p = _state_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _log(root: Path, state: dict[str, Any], line: str) -> None:
    stamp = time.strftime("%H:%M")
    state.setdefault("log", []).append(f"{stamp} {line}")
    state["log"] = state["log"][-200:]
    save_state(root, state)


def _safe(root: Path, rel: str) -> Path:
    text = str(rel or "").strip().strip('"').replace("\\", "/")
    if not text:
        raise ValueError("A file path inside the project is required.")
    if text.startswith("/") or text.startswith("~"):
        raise ValueError(f"{rel}: paths must stay inside the project folder.")
    p = Path(text)
    if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", text):
        raise ValueError(f"{rel}: paths must stay inside the project folder.")
    if p.parts[0] in SKIP:
        raise ValueError(f"{rel}: that folder is managed by Ped Bot.")
    target = (root / p).resolve()
    if root.resolve() != target and root.resolve() not in target.parents:
        raise ValueError(f"{rel}: paths must stay inside the project folder.")
    return target


def _rel(root: Path, p: Path) -> str:
    return p.resolve().relative_to(root.resolve()).as_posix()


def _files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        try:
            parts = p.relative_to(root).parts
        except ValueError:
            continue
        if any(part in SKIP for part in parts) or not p.is_file():
            continue
        out.append(p)
    return out


def _is_text(p: Path) -> bool:
    return p.suffix.lower() in TEXT_EXT or p.name in {"README", "LICENSE", "Procfile", ".gitignore"}


# ---------------------------------------------------------------- models (free only) + backoff
_RATE = re.compile(r"429|quota|rate.?limit|resource.?exhausted|too many|503|overload|busy|unavailable|at its limit|temporar", re.I)


def _routes(tier: str) -> list[tuple[str, str]]:
    try:
        import brain

        top = [("gemini", brain.TOP)] if brain.top_left() > 0 else []
        main = brain.MAIN
    except Exception:
        top, main = [], "gemini-3.6-flash"
    lite = "gemini-3.5-flash-lite"
    big, small = ("groq", "openai/gpt-oss-120b"), ("groq", "openai/gpt-oss-20b")
    if tier == "plan":
        return top + [("gemini", main), big, ("gemini", "gemini-3-flash-preview"), small, ("gemini", lite)]
    if tier == "quick":
        return [("gemini", lite), small, ("gemini", main), big]
    return [("gemini", main), big, ("gemini", "gemini-3-flash-preview"), small, ("gemini", lite)]


def _call(provider: str, model: str, prompt: str, tier: str) -> str:
    if provider == "groq":
        import app_builder

        return app_builder._groq(prompt, 12000 if tier != "quick" else 4000, model)
    import llm

    out = llm.text(prompt, model=model)
    try:
        import brain

        brain.note_call(model)
    except Exception:
        pass
    return out


def ask_once(prompt: str, tier: str = "code") -> tuple[str, str]:
    """One pass over the free models for this tier. Returns (text, model). Raises RateLimited when all are busy."""
    if model_override is not None:
        return str(model_override(prompt, tier) or ""), "stub"
    errors, limited = [], 0
    for provider, model in _routes(tier):
        try:
            if provider == "gemini":
                import brain

                if not brain.usable(model):
                    continue
            text = _call(provider, model, prompt, tier)
            if str(text or "").strip():
                return text, model
            errors.append(f"{model}: empty reply")
        except Exception as exc:
            msg = f"{model}: {exc}"
            errors.append(msg)
            if _RATE.search(str(exc)) or "no Groq key" in str(exc):
                limited += 1
    if limited and limited >= len(errors) - sum(1 for e in errors if "empty" in e):
        raise RateLimited("; ".join(errors[-3:]))
    raise RuntimeError("No free model answered: " + "; ".join(errors[-3:]))


def _wait(stop: threading.Event | None, seconds: float) -> None:
    if seconds <= 0:
        if stop is not None and stop.is_set():
            raise Stopped()
        return
    if stop is not None:
        if stop.wait(seconds):
            raise Stopped()
    else:
        time.sleep(seconds)


def ask(prompt: str, tier: str = "code", *, stop: threading.Event | None = None,
        on_wait: Callable[[str], None] | None = None) -> tuple[str, str]:
    """ask_once with backoff: 5 s, 15 s, 30 s ... then every 10 min (up to 6 h) until a free model answers or Stop."""
    waited, i = 0.0, 0
    while True:
        if stop is not None and stop.is_set():
            raise Stopped()
        try:
            return ask_once(prompt, tier)
        except RateLimited as exc:
            delay = BACKOFF[i] if i < len(BACKOFF) else LONG_WAIT
            i += 1
            if waited >= MAX_WAIT_TOTAL:
                raise
            if on_wait:
                on_wait(f"Free model limit reached ({str(exc)[:120]}). Waiting {int(delay)} s, then trying again.")
            _wait(stop, delay)
            waited += delay


# ---------------------------------------------------------------- reply format (FILE / EDIT blocks)
_BLOCK = re.compile(r"^=== (FILE|EDIT|COMMAND|NOTE): ?(.*?) ?===\s*$", re.M)


def parse_reply(text: str) -> dict[str, Any]:
    """Read '=== FILE: path ===' ... '=== END FILE ===' blocks (robust for code); JSON is accepted as a fallback."""
    raw = str(text or "")
    out: dict[str, Any] = {"files": [], "edits": [], "commands": [], "notes": ""}
    marks = list(_BLOCK.finditer(raw))
    if not marks:
        try:
            import llm

            data = llm.json_from(raw)
        except Exception:
            return out
        if isinstance(data, dict):
            for f in data.get("files") or []:
                if isinstance(f, dict) and f.get("path"):
                    out["files"].append({"path": str(f["path"]), "content": str(f.get("content") or "")})
            for e in data.get("edits") or []:
                if isinstance(e, dict) and e.get("path"):
                    out["edits"].append({"path": str(e["path"]), "search": str(e.get("search") or ""),
                                         "replace": str(e.get("replace") or "")})
            out["commands"] = [str(c) for c in (data.get("commands") or []) if str(c).strip()][:3]
            out["notes"] = str(data.get("notes") or "")[:300]
        return out
    for n, m in enumerate(marks):
        kind, arg = m.group(1), m.group(2).strip()
        end = marks[n + 1].start() if n + 1 < len(marks) else len(raw)
        body = raw[m.end():end]
        if kind == "FILE":
            body = re.split(r"^=== END FILE ===\s*$", body, maxsplit=1, flags=re.M)[0]
            body = body[1:] if body.startswith("\n") else body
            fence = re.match(r"^```[^\n]*\n(.*?)\n```\s*$", body, re.S)
            if fence:
                body = fence.group(1) + "\n"
            out["files"].append({"path": arg, "content": body.rstrip("\n") + "\n"})
        elif kind == "EDIT":
            body = re.split(r"^=== END EDIT ===\s*$", body, maxsplit=1, flags=re.M)[0]
            for sm in re.finditer(r"<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n?>>>>>>> REPLACE", body, re.S):
                out["edits"].append({"path": arg, "search": sm.group(1), "replace": sm.group(2)})
        elif kind == "COMMAND":
            if arg and len(out["commands"]) < 3:
                out["commands"].append(arg)
        elif kind == "NOTE":
            out["notes"] = (arg or body.strip())[:300]
    return out


# ---------------------------------------------------------------- workspace tools
def _project(project: str) -> Path:
    root = _find(project)
    if root is None:
        raise ValueError(f"No project called '{project}'. project_status lists them.")
    return root


def _ok(message: str, **kw: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **kw}


def _err(message: str, **kw: Any) -> dict[str, Any]:
    return {"ok": False, "error": message, **kw}


def list_tree(project: str, sub: str = "", depth: int = 4) -> dict[str, Any]:
    try:
        root = _project(project)
        base = _safe(root, sub) if sub else root
        lines = []
        for p in _files(base if base.is_dir() else root):
            rel = p.relative_to(base).as_posix()
            if rel.count("/") >= max(1, int(depth or 4)):
                continue
            lines.append(f"{rel}  ({p.stat().st_size} B)")
        return _ok(f"{len(lines)} file(s) in {base}", path=str(base), tree=lines[:400])
    except Exception as exc:
        return _err(str(exc))


def read_file(project: str, path: str, start: int = 1, end: int = 0) -> dict[str, Any]:
    try:
        root = _project(project)
        p = _safe(root, path)
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        s = max(1, int(start or 1))
        e = int(end or 0) or min(len(lines), s + 399)
        e = min(e, len(lines), s + 399)
        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1))
        return _ok(f"{_rel(root, p)} lines {s}-{e} of {len(lines)}", content=body, total_lines=len(lines),
                   more=e < len(lines))
    except Exception as exc:
        return _err(str(exc))


def search_code(project: str, pattern: str, glob: str = "", regex: bool = False) -> dict[str, Any]:
    try:
        root = _project(project)
        if not str(pattern or ""):
            return _err("Say what to search for.")
        rx = re.compile(pattern if regex else re.escape(pattern), re.I)
        hits = []
        for p in _files(root):
            if not _is_text(p) or (glob and not p.match(glob)):
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{_rel(root, p)}:{n}: {line.strip()[:200]}")
                    if len(hits) >= 80:
                        return _ok("80+ matches (first 80 shown)", hits=hits)
        return _ok(f"{len(hits)} match(es)", hits=hits)
    except Exception as exc:
        return _err(str(exc))


def _write(root: Path, rel: str, content: str) -> str:
    p = _safe(root, rel)
    if len(content) > 400_000:
        raise ValueError(f"{rel}: file too large.")
    key = os.environ.get("GEMINI_API_KEY", "")
    if key and len(key) > 8 and key in content:
        raise ValueError(f"{rel}: an API key must not be written into the code.")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return _rel(root, p)


def write_file(project: str, path: str, content: str) -> dict[str, Any]:
    try:
        root = _project(project)
        rel = _write(root, path, str(content))
        refresh_map(root)
        return _ok(f"Saved {root / rel}", path=str(root / rel))
    except Exception as exc:
        return _err(str(exc))


def _apply_edit(root: Path, rel: str, search: str, replace: str, count: int = 1) -> str:
    p = _safe(root, rel)
    if not p.is_file():
        raise ValueError(f"{rel} does not exist (write it with a FILE block first).")
    text = p.read_text(encoding="utf-8")
    if not search:
        raise ValueError(f"{rel}: the SEARCH text is empty.")
    n = text.count(search)
    if n == 0:
        stripped = [ln.strip() for ln in search.splitlines() if ln.strip()]
        hint = ""
        if stripped:
            for i, ln in enumerate(text.splitlines(), 1):
                if stripped[0] in ln:
                    hint = f" The first SEARCH line appears near line {i}; copy the text exactly (spaces too)."
                    break
        raise ValueError(f"{rel}: SEARCH text not found.{hint}")
    if n > 1 and int(count or 1) == 1:
        raise ValueError(f"{rel}: SEARCH text appears {n} times; include more surrounding lines so it is unique.")
    p.write_text(text.replace(search, replace, n if int(count or 1) != 1 else 1), encoding="utf-8")
    return _rel(root, p)


def apply_edit(project: str, path: str, search: str, replace: str, count: int = 1) -> dict[str, Any]:
    try:
        root = _project(project)
        rel = _apply_edit(root, path, str(search), str(replace), count)
        refresh_map(root)
        return _ok(f"Edited {root / rel}", path=str(root / rel))
    except Exception as exc:
        return _err(str(exc))


# ---- commands
_PKG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*(\[[A-Za-z0-9_,\-]+\])?([<>=!~]=?[A-Za-z0-9_.*+\-]+)?$")


def _venv_python(root: Path) -> Path | None:
    for c in (root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python"):
        if c.is_file():
            return c
    return None


def _ensure_venv(root: Path, timeout: int) -> Path:
    py = _venv_python(root)
    if py:
        return py
    subprocess.run([sys.executable, "-m", "venv", str(root / ".venv")], capture_output=True, text=True, timeout=timeout,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    py = _venv_python(root)
    if not py:
        raise RuntimeError("Could not create the project's .venv.")
    return py


def _pkg_name(spec: str) -> str:
    return re.split(r"[\[<>=!~]", spec, maxsplit=1)[0].lower().replace("_", "-")


def _allowed_packages(root: Path) -> set[str]:
    try:
        st = load_state(root)
    except Exception:
        return set()
    return {_pkg_name(p) for p in st.get("packages") or []}


def _build_command(root: Path, command: str, timeout: int) -> tuple[list[str], bool]:
    """Turn a command line into an argv that only runs python/pip/pytest/npm/node inside the project. (argv, smoke)"""
    text = str(command or "").strip()
    smoke = False
    if text.lower().startswith("smoke "):
        smoke, text = True, text[6:].strip()
    try:
        argv = shlex.split(text, posix=True)
    except ValueError as exc:
        raise ValueError(f"Could not read the command: {exc}")
    if not argv:
        raise ValueError("Empty command.")
    if any(ch in text for ch in ("&&", "||", ";", "|", ">", "<", "`", "$(")):
        raise ValueError("One plain command only (no &&, pipes or redirects).")
    head = argv[0].lower().removesuffix(".exe")
    rest = argv[1:]
    allowed = _allowed_packages(root)

    def check_install(pkgs: list[str], tool: str) -> None:
        bad = [p for p in pkgs if p.startswith("-") or not _PKG.match(p)]
        if bad:
            raise ValueError(f"Only plain {tool} package names can be installed (not {', '.join(bad)}).")
        extra = [p for p in pkgs if _pkg_name(p) not in allowed and _pkg_name(p).lstrip("@").split("/")[-1] not in allowed]
        if extra:
            raise ValueError(f"{', '.join(extra)} is not in the approved plan's packages. Use the standard library, or "
                             "revise the plan (project_revise_plan) so Pedro approves the new package.")

    if head in ("pip", "pip3") or (head in ("python", "py", "python3") and rest[:2] == ["-m", "pip"]):
        args = rest if head in ("pip", "pip3") else rest[2:]
        if not args:
            raise ValueError("Say what pip should do.")
        if args[0] == "install":
            pkgs = args[1:]
            if pkgs[:1] == ["-r"] and len(pkgs) == 2:
                req = _safe(root, pkgs[1])
                names = [ln.split("#")[0].strip() for ln in req.read_text(encoding="utf-8").splitlines()]
                check_install([n for n in names if n], "pip")
            else:
                check_install(pkgs, "pip")
        elif args[0] not in ("list", "show", "freeze", "check"):
            raise ValueError("pip may only install (approved packages), list, show, freeze or check.")
        return [str(_ensure_venv(root, timeout)), "-m", "pip", *args, "--disable-pip-version-check"], smoke
    if head in ("python", "py", "python3", "pytest"):
        py = str(_venv_python(root) or sys.executable)
        if head == "pytest":
            return [py, "-m", "pytest", *rest], smoke
        if rest[:1] == ["-m"]:
            if len(rest) < 2 or rest[1] not in ("pytest", "py_compile", "unittest", "compileall", "http.server", "flask", "uvicorn"):
                raise ValueError("python -m may run pytest, py_compile, unittest, compileall, http.server, flask or uvicorn.")
            return [py, *rest], smoke
        if rest[:1] == ["-c"]:
            raise ValueError("Write the code into a file in the project and run that file.")
        if not rest:
            raise ValueError("Say which file to run.")
        _safe(root, rest[0])
        return [py, *rest], smoke
    if head in ("npm", "npm.cmd"):
        npm = shutil.which("npm") or shutil.which("npm.cmd")
        if not npm:
            raise ValueError("npm is not installed on this PC (install Node.js LTS, free) to build this project.")
        if not rest or rest[0] not in ("install", "ci", "test", "run", "start"):
            raise ValueError("npm may run install, ci, test, run or start.")
        if rest[0] == "install" and len(rest) > 1:
            check_install([r for r in rest[1:] if r not in ("--save", "--save-dev", "-D")], "npm")
        return [npm, *rest], smoke
    if head == "node":
        node = shutil.which("node")
        if not node:
            raise ValueError("Node.js is not installed on this PC.")
        if not rest:
            raise ValueError("Say which file to run.")
        _safe(root, rest[0])
        return [node, *rest], smoke
    raise ValueError("Allowed commands: python, pip, pytest, npm, node (inside the project).")


def _run(root: Path, argv: list[str], timeout: int, smoke: bool, stop: threading.Event | None = None) -> dict[str, Any]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "MPLBACKEND": "Agg",
           "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
    env.pop("GEMINI_API_KEY", None)
    env.pop("GROQ_API_KEY", None)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    started = time.time()
    try:
        proc = subprocess.Popen(argv, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace", env=env, creationflags=flags)
    except OSError as exc:
        return {"returncode": 127, "stdout": "", "stderr": str(exc), "seconds": 0}
    limit = SMOKE_SECONDS if smoke else timeout
    while proc.poll() is None and time.time() - started < limit:
        if stop is not None and stop.is_set():
            proc.kill()
            break
        time.sleep(0.2)
    alive = proc.poll() is None
    if alive:
        proc.kill()
    try:
        out, err = proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        out, err = "", ""
    code = proc.returncode if not alive else (0 if smoke else 124)
    if alive and not smoke:
        err = (err or "") + f"\nTimed out after {timeout}s."
    if alive and smoke:
        out = (out or "") + f"\n(Still running after {SMOKE_SECONDS}s with no crash: OK for a window, game or server.)"
    return {"returncode": code, "stdout": (out or "")[-4000:], "stderr": (err or "")[-4000:],
            "seconds": round(time.time() - started, 1)}


# ---- screenshot check (3D and visual apps)
def image_check(path: Path) -> tuple[bool, str]:
    """A saved screenshot must exist and not be blank (one flat colour) or black."""
    if not path.is_file() or path.stat().st_size < 200:
        return False, "No screenshot was saved: the entry file must support --screenshot <file.png> (render ~30 frames, save, quit)."
    try:
        from PIL import Image, ImageStat

        with Image.open(path) as im:
            stat = ImageStat.Stat(im.convert("RGB").resize((160, 90)))
        spread = sum(stat.stddev) / 3
        mean = sum(stat.mean) / 3
        if spread < 3.0:
            return False, f"The screenshot is one flat colour (mean brightness {mean:.0f}): nothing was drawn. Check camera, lights and that the scene is added."
        if mean < 4.0:
            return False, "The screenshot is almost black: add or brighten lights, check the camera position and near/far planes."
        return True, f"Screenshot looks drawn (brightness {mean:.0f}, detail {spread:.0f})."
    except ImportError:
        return True, "Screenshot saved (Pillow missing, so it was not inspected)."
    except Exception as exc:
        return False, f"The screenshot could not be read: {exc}"


def _vision_review(path: Path, goal: str) -> tuple[bool, str]:
    """Free vision model looks at the picture (skipped in tests and when no key/model answers)."""
    if model_override is not None or os.environ.get("PEDBOT_NO_VISION") == "1":
        return True, ""
    try:
        import llm

        reply = llm.text("This is a screenshot of an app being built: " + goal[:300] + "\nReply GOOD if the scene/UI is visibly drawn "
                         "(objects visible, lit, nothing obviously broken), else BAD: <one short reason>.", [path.read_bytes()],
                         model="gemini-3.5-flash-lite")
        if reply.strip().upper().startswith("BAD"):
            return False, "Vision check: " + reply.strip()[:300]
        return True, ""
    except Exception:
        return True, ""


def _browser_exe() -> str:
    try:
        import app_builder

        return app_builder._browser()
    except Exception:
        return shutil.which("msedge") or shutil.which("google-chrome") or ""


def _node_exe() -> str:
    here = Path(__file__).resolve().parent
    bundled = here / "node" / ("node.exe" if os.name == "nt" else "bin/node")
    if bundled.is_file():
        return str(bundled)
    return shutil.which("node") or ""


def _web_shot(root: Path, page: str, png: Path, stop: threading.Event | None) -> dict[str, Any]:
    import functools
    import http.server

    target = _safe(root, page)
    if not target.is_file():
        return {"returncode": 1, "stdout": "", "stderr": f"{page} is missing."}
    node, browser = _node_exe(), _browser_exe()
    script = Path(__file__).resolve().parent / "tools" / "cdp_shot.mjs"
    if not (node and browser and script.is_file()):
        return {"returncode": 0, "stdout": "(no Node/Edge to take a web screenshot here: skipped)", "stderr": "", "skipped": True}
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a: Any) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/{_rel(root, target)}"
        extra = [] if os.name == "nt" else ["--no-sandbox", "--use-angle=swiftshader"]
        res = _run(root, [node, str(script), browser, url, str(png), "1280", "720", "20", "60000", *extra], SHOT_TIMEOUT, False, stop)
        try:
            info = json.loads((res["stdout"] or "").strip().splitlines()[-1])
            logs = [ln for ln in info.get("logs") or [] if ln.startswith(("ERROR", "error"))]
            if logs:
                res["returncode"] = 1
                res["stderr"] = "Page errors:\n" + "\n".join(logs[:8])
        except (ValueError, IndexError):
            pass
        return res
    finally:
        server.shutdown()


def shot(root: Path, command: str, label: str = "shot", stop: threading.Event | None = None) -> tuple[bool, str, str]:
    """'shot python main.py' runs main.py --screenshot <png>; 'shot index.html' screenshots a web page. Then the picture
    is checked (not blank/black, plus a free vision look when available). Returns (ok, message, png path)."""
    rest = command.strip()[5:].strip()
    shots = root / STATE_DIR / "shots"
    shots.mkdir(parents=True, exist_ok=True)
    png = shots / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', label)}.png"
    png.unlink(missing_ok=True)
    if re.search(r"\.html?$", rest, re.I):
        res = _web_shot(root, rest, png, stop)
        if res.get("skipped"):
            return True, res["stdout"], ""
    else:
        argv, _smoke = _build_command(root, rest, SHOT_TIMEOUT)
        env_png = ["--screenshot", str(png)]
        res = _run(root, argv + env_png, SHOT_TIMEOUT, False, stop)
    if res["returncode"] != 0:
        return False, f"$ {command}\n{(res.get('stdout') or '')[-1500:]}\n{(res.get('stderr') or '')[-2500:]}", ""
    ok, why = image_check(png)
    if ok:
        good, review = _vision_review(png, label)
        if not good:
            return False, review, str(png)
    return ok, why, str(png)


def run_command(project: str, command: str, timeout_seconds: int = COMMAND_TIMEOUT) -> dict[str, Any]:
    try:
        root = _project(project)
        timeout = max(10, min(int(timeout_seconds or COMMAND_TIMEOUT), 900))
        if str(command or "").strip().lower().startswith("shot "):
            ok, msg, png = shot(root, str(command), "manual")
            return _ok(msg, status="ready" if ok else "failed", returncode=0 if ok else 1, screenshot=png)
        argv, smoke = _build_command(root, command, timeout)
        res = _run(root, argv, timeout, smoke)
        hints = []
        if res["returncode"]:
            try:
                import python_knowledge

                hints = python_knowledge.error_hints(res["stderr"] + "\n" + res["stdout"])
            except Exception:
                pass
        return _ok(f"Exit code {res['returncode']} after {res['seconds']}s.", status="ready" if res["returncode"] == 0 else "failed",
                   known_fixes=hints, **res)
    except Exception as exc:
        return _err(str(exc))


def _default_check(root: Path) -> str:
    has_tests = any(p.name.startswith("test_") and p.suffix == ".py" for p in _files(root))
    if has_tests:
        return "python -m pytest -q"
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            if json.loads(pkg.read_text(encoding="utf-8")).get("scripts", {}).get("test"):
                return "npm test"
        except ValueError:
            pass
    return ""


def _compile_all(root: Path, only: list[str] | None = None) -> list[str]:
    errors = []
    for p in _files(root):
        if p.suffix not in (".py", ".pyw"):
            continue
        rel = _rel(root, p)
        if only is not None and rel not in only:
            continue
        try:
            compile(p.read_text(encoding="utf-8"), rel, "exec")
        except SyntaxError as exc:
            errors.append(f"{rel} line {exc.lineno}: SyntaxError: {exc.msg}\n    {(exc.text or '').rstrip()}")
        except UnicodeDecodeError:
            errors.append(f"{rel}: not UTF-8 text")
    return errors


def run_tests(project: str, command: str = "", timeout_seconds: int = 300) -> dict[str, Any]:
    try:
        root = _project(project)
        errors = _compile_all(root)
        if errors:
            return _ok("Some files do not compile.", status="failed", returncode=1, stderr="\n".join(errors), stdout="")
        cmd = command or _default_check(root)
        if not cmd:
            return _ok("Every Python file compiles. There are no tests yet.", status="ready", returncode=0, stdout="", stderr="")
        return run_command(project, cmd, timeout_seconds)
    except Exception as exc:
        return _err(str(exc))


# ---------------------------------------------------------------- project map
def _py_summary(text: str) -> tuple[str, list[str]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return "(does not compile yet)", []
    doc = (ast.get_docstring(tree) or "").strip().splitlines()
    items = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("__")]
            items.append(f"class {node.name}" + (f" ({', '.join(methods[:8])})" if methods else ""))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args][:5]
            items.append(f"def {node.name}({', '.join(args)})")
    return (doc[0] if doc else ""), items


def _js_summary(text: str) -> list[str]:
    names = re.findall(r"(?:function\s+([A-Za-z_$][\w$]*)|class\s+([A-Za-z_$][\w$]*)|(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\()", text)
    out = []
    for f, c, a in names:
        out.append(f"class {c}" if c else f"{f or a}()")
    return out[:15]


def build_map(root: Path) -> str:
    try:
        planned = {f["path"]: f.get("purpose", "") for f in load_state(root).get("files") or []}
    except Exception:
        planned = {}
    lines = ["# PROJECT_MAP", "Each file: purpose, then key classes/functions. Refreshed by Ped Bot after every change.", ""]
    seen = set()
    for p in _files(root):
        if not _is_text(p) or p.name in ("PROJECT_MAP.md", "PROGRESS.md"):
            continue
        rel = _rel(root, p)
        seen.add(rel)
        text = p.read_text(encoding="utf-8", errors="replace")
        purpose, items = "", []
        if p.suffix in (".py", ".pyw"):
            purpose, items = _py_summary(text)
        elif p.suffix in (".js", ".mjs", ".ts", ".jsx", ".tsx"):
            items = _js_summary(text)
        elif p.suffix in (".html", ".htm"):
            title = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
            ids = re.findall(r'id="([^"]+)"', text)
            purpose = f"page: {title.group(1).strip()}" if title else "page"
            items = [f"#{i}" for i in ids[:12]]
        purpose = planned.get(rel) or purpose
        lines.append(f"- {rel} ({len(text.splitlines())} lines){' - ' + purpose if purpose else ''}")
        if items:
            lines.append("    " + "; ".join(items)[:400])
    missing = [f"- {k} (planned, not written yet) - {v}" for k, v in planned.items() if k not in seen]
    if missing:
        lines += ["", "Planned files not written yet:"] + missing
    return "\n".join(lines) + "\n"


def refresh_map(root: Path) -> str:
    text = build_map(root)
    (root / "PROJECT_MAP.md").write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------- checkpoints (git or snapshots)
def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "user.name=Ped Bot", "-c", "user.email=pedbot@localhost", "-c", "core.autocrlf=false",
                           *args], cwd=str(root), capture_output=True, text=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _use_git(root: Path) -> bool:
    if os.environ.get("PEDBOT_NO_GIT") == "1" or not shutil.which("git"):
        return False
    if not (root / ".git").is_dir():
        if _git(root, "init", "-q").returncode != 0:
            return False
    return True


GITIGNORE = ".venv/\nvenv/\n__pycache__/\n*.pyc\n.pedbot/\nnode_modules/\n.pytest_cache/\ndist/\nbuild/\n.env\n"


def checkpoint(root: Path, state: dict[str, Any], label: str) -> dict[str, Any]:
    gi = root / ".gitignore"
    if not gi.exists():
        gi.write_text(GITIGNORE, encoding="utf-8")
    cp: dict[str, Any] = {"id": len(state.get("checkpoints") or []) + 1, "label": label, "time": time.time()}
    if _use_git(root):
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "--allow-empty", "-m", label)
        ref = _git(root, "rev-parse", "HEAD").stdout.strip()
        cp.update(kind="git", ref=ref)
    else:
        snap = root / STATE_DIR / "snapshots" / str(cp["id"])
        if snap.exists():
            shutil.rmtree(snap)
        snap.mkdir(parents=True)
        for p in _files(root):
            dest = snap / p.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
        cp.update(kind="snapshot", ref=str(cp["id"]))
    state.setdefault("checkpoints", []).append(cp)
    return cp


def _restore(root: Path, cp: dict[str, Any]) -> None:
    if cp.get("kind") == "git":
        head = _git(root, "rev-parse", "HEAD").stdout.strip()
        added = _git(root, "diff", "--name-only", "--diff-filter=A", cp["ref"], head).stdout.split()
        r = _git(root, "checkout", cp["ref"], "--", ".")
        if r.returncode != 0:
            raise RuntimeError(f"git could not restore: {r.stderr.strip()[:200]}")
        for rel in added:
            (root / rel).unlink(missing_ok=True)
    else:
        snap = root / STATE_DIR / "snapshots" / str(cp["ref"])
        if not snap.is_dir():
            raise RuntimeError("That snapshot is missing.")
        for p in _files(root):
            p.unlink()
        for p in snap.rglob("*"):
            if p.is_file():
                dest = root / p.relative_to(snap)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest)


# ---------------------------------------------------------------- plan
PLAN_PROMPT = """You are a senior software architect. Plan a COMPLETE, polished app that will be built step by step by a
small free AI model, one milestone per reply. Free and open-source libraries only (no paid APIs, no billing).
App request: {goal}
App type: {kind}
{hints}
Return JSON only:
{{"title": "...", "summary": "2 sentences", "stack": ["python 3.12", "..."], "packages": ["pip or npm names, few"],
 "architecture": "one short paragraph: modules and how they talk", "files": [{{"path": "...", "purpose": "..."}}],
 "run": "command that starts the app", "test": "python -m pytest -q",
 "milestones": [{{"title": "...", "detail": "exactly what to build", "files": ["..."], "check": "command"}}]}}
Rules: 5-12 milestones, each small enough to write in ONE reply (at most 3 files). Milestone 1 = skeleton: folders,
requirements.txt (or package.json), README with run steps. Keep logic (data, storage, rules) separate from the UI so it
can be tested without a window. Add pytest tests for the logic. A check is "python -m pytest -q" once tests exist,
"python -m py_compile <files>" before that, or "smoke python main.py" to start a window/server/game for a few seconds.
The last milestone = polish, error handling, README. Files 4-25, paths relative, no absolute paths."""

REVISE_PROMPT = """Here is an app plan as JSON. Change it as Pedro asks and return the full updated JSON only (same keys).
Keep milestones that are already done (status done) unchanged and first.
Pedro's change: {request}
Plan: {plan}"""


def kind_hints(kind: str) -> str:
    if kind not in THREE_D:
        return ""
    return KIND_HINTS["3d"] + "\n" + KIND_HINTS.get(kind, "")


def _plan_md(state: dict[str, Any]) -> str:
    mark = {"done": "x", "stuck": "!", "doing": "~"}
    lines = [f"# {state['title']}", "", state.get("summary", ""), "", f"**Folder:** {state['path']}",
             f"**Status:** {state.get('status', 'planned')}", "", "## Stack"]
    lines += [f"- {s}" for s in state.get("stack") or []] or ["- (standard library)"]
    lines += ["", "## Packages (approved with this plan)"]
    lines += [f"- {p}" for p in state.get("packages") or []] or ["- none (standard library only)"]
    lines += ["", "## Architecture", state.get("architecture", ""), "", "## Files"]
    lines += [f"- {f['path']} - {f.get('purpose', '')}" for f in state.get("files") or []]
    lines += ["", "## Milestones"]
    for i, m in enumerate(state.get("milestones") or [], 1):
        extra = f" (files: {', '.join(m.get('files') or [])})" if m.get("files") else ""
        lines.append(f"- [{mark.get(m.get('status'), ' ')}] {i}. {m['title']} - {m.get('detail', '')}{extra}")
    lines += ["", "## Run", f"    {state.get('run') or ''}", "", "## Test", f"    {state.get('test') or ''}", ""]
    return "\n".join(lines)


def _normalise_plan(data: dict[str, Any], goal: str) -> dict[str, Any]:
    if not isinstance(data, dict) or not data.get("milestones"):
        raise ValueError("The plan came back without milestones.")
    ms = []
    for m in (data.get("milestones") or [])[:MAX_MILESTONES]:
        if isinstance(m, str):
            m = {"title": m}
        if not isinstance(m, dict) or not str(m.get("title") or "").strip():
            continue
        files = [str(f).replace("\\", "/").lstrip("/") for f in (m.get("files") or []) if str(f).strip()][:6]
        ms.append({"title": str(m["title"]).strip()[:120], "detail": str(m.get("detail") or "").strip()[:600], "files": files,
                   "check": str(m.get("check") or "").strip()[:200], "status": "pending", "attempts": 0, "note": ""})
    if not ms:
        raise ValueError("The plan came back without milestones.")
    files = []
    for f in data.get("files") or []:
        if isinstance(f, dict) and f.get("path"):
            files.append({"path": str(f["path"]).replace("\\", "/").lstrip("/"), "purpose": str(f.get("purpose") or "")[:160]})
    pk = []
    for p in data.get("packages") or []:
        p = str(p).strip()
        if p and _PKG.match(p) and p.lower() not in ("tkinter", "sqlite3", "json", "os", "sys"):
            pk.append(p)
    return {"title": str(data.get("title") or goal)[:80], "summary": str(data.get("summary") or "")[:400],
            "stack": [str(s)[:60] for s in data.get("stack") or []][:8], "packages": pk[:12],
            "architecture": str(data.get("architecture") or "")[:1200], "files": files[:40],
            "run": str(data.get("run") or "")[:200], "test": str(data.get("test") or "")[:200], "milestones": ms}


def create(name: str, goal: str = "", kind: str = "auto", location: str = "", template: str = "") -> dict[str, Any]:
    """Make the project folder and its plan. Nothing is built until Pedro approves (project_build)."""
    tpl = TEMPLATES.get(str(template or "").strip())
    if tpl:
        kind = tpl["kind"] if kind in ("", "auto", None) else kind
        name = name or tpl["name"]
        goal = f"{tpl['goal']} {goal or ''}".strip()
    goal = " ".join(str(goal or "").split())
    if len(goal) < 8:
        return _err("Say what the app should do (a sentence or two).")
    kind = str(kind or "auto").lower().strip()
    kind = kind if kind in KINDS else "auto"
    title = slug(name or goal[:40])
    base = Path(os.path.expandvars(os.path.expanduser(location))) if str(location or "").strip() else projects_root()
    root = base / title
    if (root / STATE_DIR / "state.json").is_file():
        return _err(f"A project called '{title}' already exists in {root}. Open it with project_status, or pick another name.")
    if root.exists() and any(root.iterdir()):
        return _err(f"{root} already has files. Pick another name or an empty folder.")
    try:
        text, model = ask(PLAN_PROMPT.format(goal=goal, kind=KINDS[kind], hints=kind_hints(kind)), "plan")
        import llm

        plan = _normalise_plan(llm.json_from(text), goal)
    except RateLimited:
        return _err("The free models are busy right now. Try again in a few minutes.")
    except Exception as exc:
        return _err(f"Could not make a plan: {exc}")
    root.mkdir(parents=True, exist_ok=True)
    state = {**plan, "name": title, "goal": goal, "kind": kind, "path": str(root), "status": "planned",
             "plan_approved": False, "created": time.time(), "log": [], "checkpoints": [], "planned_by": model}
    save_state(root, state)
    _register(title, root)
    (root / "PLAN.md").write_text(_plan_md(state), encoding="utf-8")
    (root / "PROGRESS.md").write_text(f"# Progress\n- {time.strftime('%Y-%m-%d %H:%M')} plan written ({model})\n", encoding="utf-8")
    refresh_map(root)
    checkpoint(root, state, "M0: plan")
    _log(root, state, f"Plan ready ({len(plan['milestones'])} milestones). Waiting for Pedro's OK.")
    return _ok(f"Plan saved in {root / 'PLAN.md'}. Show Pedro this plan and build only after he says yes (project_build).",
               project=title, path=str(root), plan=_plan_md(state), status="planned")


def revise_plan(project: str, request: str) -> dict[str, Any]:
    try:
        root = _project(project)
        st = load_state(root)
        if st.get("status") == "building":
            return _err("Stop the build first, then change the plan.")
        keep = {k: st[k] for k in ("title", "summary", "stack", "packages", "architecture", "files", "run", "test", "milestones")}
        text, _ = ask(REVISE_PROMPT.format(request=request, plan=json.dumps(keep, ensure_ascii=False)), "plan")
        import llm

        new = _normalise_plan(llm.json_from(text), st["goal"])
        done = [m for m in st["milestones"] if m.get("status") == "done"]
        titles = {m["title"] for m in done}
        new["milestones"] = done + [m for m in new["milestones"] if m["title"] not in titles]
        st.update(new)
        st["plan_approved"] = False
        st["status"] = "planned"
        save_state(root, st)
        (root / "PLAN.md").write_text(_plan_md(st), encoding="utf-8")
        refresh_map(root)
        _log(root, st, "Plan changed. Waiting for Pedro's OK.")
        return _ok("Plan updated. Show it to Pedro and build after his OK.", plan=_plan_md(st), path=str(root))
    except Exception as exc:
        return _err(str(exc))


# ---------------------------------------------------------------- the milestone loop
STEP_RULES = """RULES:
- Work ONLY on the CURRENT MILESTONE. Keep names consistent with PROJECT_MAP (imports, function and class names).
- Write COMPLETE runnable files: every import, no placeholders, no "...", no TODO.
- New file or small file: a FILE block with the whole content. Existing file over ~150 lines: EDIT blocks whose
  SEARCH text is copied exactly from the file shown below (enough lines to be unique).
- Keep logic separate from UI; add/extend pytest tests (test_*.py) for logic. Tests must not open windows or use the network.
- Only these packages may be installed: {packages}. Otherwise use the standard library.
- Paths are relative to the project folder. Never write outside it. No API keys in code.
Reply ONLY with blocks like these:
=== FILE: relative/path.py ===
<full file content>
=== END FILE ===
=== EDIT: relative/path.py ===
<<<<<<< SEARCH
exact old lines
=======
new lines
>>>>>>> REPLACE
=== END EDIT ===
=== COMMAND: pip install <approved package> ===
=== NOTE: one short line about what you did ==="""


def _checklist(st: dict[str, Any], current: int) -> str:
    out = []
    for i, m in enumerate(st["milestones"]):
        mark = "x" if m.get("status") == "done" else ("->" if i == current else " ")
        out.append(f"[{mark}] {i + 1}. {m['title']}")
    return "\n".join(out)


def _relevant(root: Path, st: dict[str, Any], m: dict[str, Any], feedback: str, budget: int) -> str:
    names: list[str] = []
    for f in m.get("files") or []:
        if f not in names:
            names.append(f)
    for hit in re.findall(r'File "([^"]+)"|([\w./\\-]+\.(?:py|js|html|css|json)):?\d*', feedback or ""):
        cand = (hit[0] or hit[1]).replace("\\", "/")
        for p in _files(root):
            rel = _rel(root, p)
            if cand.endswith(rel) and rel not in names:
                names.append(rel)
    words = {w for w in re.findall(r"[a-z_]{4,}", (m["title"] + " " + m.get("detail", "")).lower())}
    scored = []
    for p in _files(root):
        rel = _rel(root, p)
        if rel in names or not _is_text(p) or rel in ("PLAN.md", "PROJECT_MAP.md", "PROGRESS.md"):
            continue
        stem = set(re.findall(r"[a-z_]{4,}", rel.lower()))
        score = len(words & stem)
        if score:
            scored.append((score, rel))
    names += [rel for _s, rel in sorted(scored, reverse=True)[:3]]
    parts, used = [], 0
    for rel in names:
        p = root / rel
        if not p.is_file():
            parts.append(f"=== {rel} === (does not exist yet: write it with a FILE block)")
            continue
        body = p.read_text(encoding="utf-8", errors="replace")
        if used + len(body) > budget:
            room = max(0, budget - used)
            if room < 1500:
                parts.append(f"=== {rel} === (not shown: too big for this step; keep its names as in PROJECT_MAP)")
                continue
            body = body[:room] + "\n... TRUNCATED (only edit text shown above) ..."
        used += len(body)
        parts.append(f"=== {rel} ===\n{body}")
    return "\n".join(parts)


def step_prompt(root: Path, st: dict[str, Any], idx: int, feedback: str, tier: str) -> str:
    m = st["milestones"][idx]
    budget = BUDGET.get(tier, BUDGET["code"])
    progress = (root / "PROGRESS.md").read_text(encoding="utf-8", errors="replace").splitlines()[-12:] if (root / "PROGRESS.md").exists() else []
    pmap = (root / "PROJECT_MAP.md").read_text(encoding="utf-8", errors="replace") if (root / "PROJECT_MAP.md").exists() else ""
    try:
        import python_knowledge

        ref = python_knowledge.for_prompt(f"{st.get('kind', '')} {'3d' if st.get('kind') in THREE_D else ''} python {m['title']} {m.get('detail', '')}\n{feedback[-1200:]}",
                                          budget=2400 if tier != "quick" else 1200, compact=tier == "quick")
    except Exception:
        ref = ""
    files = _relevant(root, st, m, feedback, int(budget * 0.6))
    return "\n\n".join(x for x in [
        f"You are building the app \"{st['title']}\" step by step, like a careful senior engineer.",
        f"APP: {st.get('summary', '')}\nTYPE: {KINDS.get(st.get('kind', 'auto'))}\nARCHITECTURE: {st.get('architecture', '')}\n"
        f"STACK: {', '.join(st.get('stack') or [])}\nRUN: {st.get('run', '')}",
        kind_hints(st.get("kind", "")),
        "CHECKLIST:\n" + _checklist(st, idx),
        pmap[:6000],
        "RECENT PROGRESS:\n" + "\n".join(progress) if progress else "",
        f"CURRENT MILESTONE {idx + 1}: {m['title']}\n{m.get('detail', '')}\nFiles: {', '.join(m.get('files') or []) or '(choose)'}\n"
        f"Check that will run: {m.get('check') or _default_check(root) or 'compile every .py file'}",
        ("LAST ATTEMPT FAILED. Fix the ROOT CAUSE (one clear change), do not hide errors:\n" + feedback[-3500:]) if feedback else "",
        "RELEVANT FILES:\n" + files if files else "",
        ref,
        STEP_RULES.format(packages=", ".join(st.get("packages") or []) or "none"),
    ] if x)


def _apply(root: Path, reply: dict[str, Any]) -> tuple[list[str], list[str]]:
    changed, problems = [], []
    for f in reply["files"]:
        try:
            changed.append(_write(root, f["path"], f["content"]))
        except Exception as exc:
            problems.append(str(exc))
    for e in reply["edits"]:
        try:
            changed.append(_apply_edit(root, e["path"], e["search"], e["replace"]))
        except Exception as exc:
            problems.append(str(exc))
    return sorted(set(changed)), problems


def verify(root: Path, st: dict[str, Any], m: dict[str, Any], stop: threading.Event | None = None) -> tuple[bool, str]:
    errors = _compile_all(root)
    if errors:
        return False, "Compile errors:\n" + "\n".join(errors)
    checks = [c for c in [m.get("check") or "", _default_check(root)] if c]
    seen, outputs = set(), []
    for cmd in checks:
        if cmd in seen:
            continue
        seen.add(cmd)
        if re.match(r"^python3? -m py_compile\b", cmd):
            continue   # already compiled everything above
        if cmd.lower().startswith("shot "):
            idx = st["milestones"].index(m) + 1 if m in st["milestones"] else 0
            ok, msg, png = shot(root, cmd, f"m{idx}_try{m.get('attempts', 0)}", stop)
            if png:
                st.setdefault("shots", []).append(_rel(root, Path(png)))
                st["shots"] = st["shots"][-8:]
            if not ok:
                return False, msg
            outputs.append(f"$ {cmd}\n{msg}")
            continue
        try:
            argv, smoke = _build_command(root, cmd, COMMAND_TIMEOUT)
        except ValueError as exc:
            outputs.append(f"(skipped check '{cmd}': {exc})")
            continue
        res = _run(root, argv, COMMAND_TIMEOUT, smoke, stop)
        text = (res["stdout"] + "\n" + res["stderr"]).strip()
        if "pytest" in cmd and res["returncode"] == 5:
            outputs.append(f"$ {cmd}\n(no tests collected yet)")
            continue
        if res["returncode"] != 0:
            return False, f"$ {cmd}\n{text[-3500:]}"
        outputs.append(f"$ {cmd}\n{text[-600:]}")
    return True, "\n".join(outputs) or "Every Python file compiles."


def _progress(root: Path, line: str) -> None:
    with open(root / "PROGRESS.md", "a", encoding="utf-8") as f:
        f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {line}\n")


def _tier_for(attempt: int, feedback: str) -> str:
    if attempt >= 3:
        return "plan"                       # hard fix: best free model
    if attempt == 2 and re.search(r"SyntaxError|IndentationError|NameError|ImportError|ModuleNotFound|SEARCH text", feedback or ""):
        return "quick"                      # small mechanical fix
    return "code"


def _explain_stuck(m: dict[str, Any], feedback: str) -> str:
    last = [ln for ln in (feedback or "").strip().splitlines() if ln.strip()]
    tail = last[-1][:300] if last else "no error text"
    try:
        text, _ = ask_once("In 2 short plain sentences for a beginner, say why this step keeps failing and what would "
                           f"unblock it.\nStep: {m['title']}\nLast error:\n{(feedback or '')[-2000:]}", "quick")
        if text.strip() and "===" not in text:
            return text.strip()[:500]
    except Exception:
        pass
    return f"It kept failing with: {tail}"


def run_build(root: Path, stop: threading.Event | None = None) -> dict[str, Any]:
    """Do pending milestones one by one until done, stuck or stopped. Safe to call again to resume."""
    st = load_state(root)
    if not st.get("plan_approved"):
        return _err("The plan has not been approved yet.")
    st["status"] = "building"
    st["stop_requested"] = False
    _log(root, st, "Building.")
    try:
        for idx, m in enumerate(st["milestones"]):
            if m.get("status") == "done":
                continue
            m["status"] = "doing"
            save_state(root, st)
            feedback = ""
            while m.get("attempts", 0) < MAX_ATTEMPTS:
                if _stopped(root, stop):
                    raise Stopped()
                attempt = m.get("attempts", 0) + 1
                tier = _tier_for(attempt, feedback)
                prompt = step_prompt(root, st, idx, feedback, tier)

                def waiting(msg: str) -> None:
                    if _stop_file(root).exists():
                        raise Stopped()
                    st["status"] = "waiting"
                    _log(root, st, msg)

                text, model = ask(prompt, tier, stop=stop, on_wait=waiting)
                st["status"] = "building"
                m["attempts"] = attempt
                reply = parse_reply(text)
                if not reply["files"] and not reply["edits"]:
                    feedback = "Your reply had no FILE or EDIT blocks. Reply only with the blocks described in RULES."
                    _log(root, st, f"M{idx + 1} try {attempt} ({model}): no file blocks")
                    continue
                changed, problems = _apply(root, reply)
                if "requirements.txt" in changed and os.environ.get("PEDBOT_NO_PIP") != "1":
                    try:   # install what the approved plan needs, into the project's own .venv
                        argv, _s = _build_command(root, "pip install -r requirements.txt", 600)
                        _log(root, st, "Installing the packages in requirements.txt (approved with the plan)...")
                        res = _run(root, argv, 900, False, stop)
                        if res["returncode"]:
                            problems.append("pip install -r requirements.txt failed: " + (res["stderr"] or res["stdout"])[-800:])
                    except ValueError as exc:
                        problems.append(f"requirements.txt: {exc}")
                for cmd in reply["commands"]:
                    try:
                        argv, smoke = _build_command(root, cmd, COMMAND_TIMEOUT)
                        res = _run(root, argv, 600, smoke, stop)
                        if res["returncode"]:
                            problems.append(f"$ {cmd} failed: {(res['stderr'] or res['stdout'])[-600:]}")
                    except ValueError as exc:
                        problems.append(f"$ {cmd} refused: {exc}")
                refresh_map(root)
                ok, out = verify(root, st, m, stop)
                if ok and not problems:
                    m["status"] = "done"
                    m["note"] = reply["notes"] or ", ".join(changed)
                    cp = checkpoint(root, st, f"M{idx + 1}: {m['title']}")
                    m["checkpoint"] = cp["id"]
                    _progress(root, f"M{idx + 1} done: {m['title']} - {m['note'][:160]} (try {attempt}, {model})")
                    (root / "PLAN.md").write_text(_plan_md(st), encoding="utf-8")
                    _log(root, st, f"✓ M{idx + 1} {m['title']} (try {attempt}, {model}; changed {', '.join(changed)[:160]})")
                    break
                feedback = ("\n".join(problems) + "\n" + ("" if ok else out)).strip()
                _log(root, st, f"M{idx + 1} try {attempt} ({model}) failed: {feedback.strip().splitlines()[-1][:160] if feedback.strip() else '?'}")
            if m.get("status") != "done":
                m["status"] = "stuck"
                why = _explain_stuck(m, feedback)
                m["note"] = why
                st["status"] = "stuck"
                st["last_error"] = feedback[-2000:]
                _progress(root, f"M{idx + 1} STUCK after {m['attempts']} tries: {why}")
                (root / "PLAN.md").write_text(_plan_md(st), encoding="utf-8")
                _log(root, st, f"Stuck on M{idx + 1}: {why}")
                _notify(f"Project Builder is stuck on '{st['title']}' step {idx + 1}: {why}")
                return _ok("Stuck.", status="stuck", why=why, path=str(root))
        st["status"] = "done"
        (root / "PLAN.md").write_text(_plan_md(st), encoding="utf-8")
        _progress(root, "All milestones done.")
        _log(root, st, f"Done. Run it with: {st.get('run') or 'see README'}")
        _notify(f"Project Builder finished '{st['title']}'. It is in {root}.")
        return _ok(f"Built. Everything is in {root}.", status="done", path=str(root))
    except Stopped:
        st = load_state(root) if _state_path(root).exists() else st
        for m in st["milestones"]:
            if m.get("status") == "doing":
                m["status"] = "pending"
        st["status"] = "paused"
        _log(root, st, "Stopped. Press Resume to carry on from this step.")
        return _ok("Stopped.", status="paused", path=str(root))
    except Exception as exc:
        st["status"] = "error"
        st["last_error"] = str(exc)[:1000]
        _log(root, st, f"Error: {exc}")
        return _err(f"Build error: {exc}", path=str(root))


def _notify(text: str) -> None:
    try:
        import remote_bridge

        remote_bridge.notify(text)
    except Exception:
        pass


# ---------------------------------------------------------------- start / stop / resume / undo / status
def _start_thread(name: str, root: Path) -> bool:
    with _lock:
        t = _threads.get(name)
        if t is not None and t.is_alive():
            return False
        running = sum(1 for th in _threads.values() if th.is_alive())
        if running >= MAX_PARALLEL:
            raise RuntimeError(f"{running} projects are already building (free model limits). Stop one first.")
        stop = threading.Event()
        _stops[name] = stop
        t = threading.Thread(target=run_build, args=(root, stop), name=f"project-{name}", daemon=True)
        _threads[name] = t
        t.start()
        return True


def build(project: str, approve: bool = True) -> dict[str, Any]:
    try:
        root = _project(project)
        st = load_state(root)
        if st.get("status") == "done":
            return _ok("This project is already built.", path=str(root), status="done")
        if not st.get("plan_approved"):
            if not approve:
                return _err("Pedro has to approve the plan first.")
            st["plan_approved"] = True
            _log(root, st, "Plan approved.")
        st["stop_requested"] = False
        _stop_file(root).unlink(missing_ok=True)
        st["status"] = "building"
        for m in st["milestones"]:
            if m.get("status") == "stuck":
                m["status"], m["attempts"] = "pending", 0
        save_state(root, st)
        started = _start_thread(st["name"], root)
        return _ok(("Building in the background, one milestone at a time. " if started else "Already building. ") +
                   f"Files go to {root}. project_status shows progress.", path=str(root), status="building")
    except Exception as exc:
        return _err(str(exc))


def resume(project: str) -> dict[str, Any]:
    return build(project, approve=False)


def stop(project: str) -> dict[str, Any]:
    try:
        root = _project(project)
        st = load_state(root)
        st["stop_requested"] = True
        _stop_file(root).parent.mkdir(parents=True, exist_ok=True)
        _stop_file(root).write_text(time.ctime(), encoding="utf-8")
        if st.get("status") in ("building", "waiting"):
            st["status"] = "paused"
        save_state(root, st)
        ev = _stops.get(st["name"])
        if ev is not None:
            ev.set()
        _log(root, st, "Stop pressed.")
        return _ok("Stopping after the current call. Resume carries on from the same step (even after a restart).",
                   status="paused", path=str(root))
    except Exception as exc:
        return _err(str(exc))


def undo(project: str, checkpoint_id: int = 0) -> dict[str, Any]:
    """Roll the files back to a checkpoint (default: the one before the last). The current files are checkpointed
    first, so an undo can itself be undone."""
    try:
        root = _project(project)
        st = load_state(root)
        t = _threads.get(st["name"])
        if t is not None and t.is_alive():
            return _err("Stop the build first, then undo.")
        cps = [c for c in st.get("checkpoints") or [] if not str(c.get("label", "")).startswith(("Before undo", "Undo to"))]
        if not cps:
            return _err("There is no checkpoint yet.")
        if checkpoint_id:
            target = next((c for c in st["checkpoints"] if int(c["id"]) == int(checkpoint_id)), None)
        else:
            target = cps[-2] if len(cps) >= 2 else cps[0]
        if target is None:
            return _err("No checkpoint with that number.")
        checkpoint(root, st, f"Before undo to {target['label']}")
        _restore(root, target)
        kept = {m.get("checkpoint") for m in st["milestones"] if m.get("checkpoint") and int(m["checkpoint"]) <= int(target["id"])}
        for m in st["milestones"]:
            if m.get("checkpoint") not in kept:
                m["status"], m["attempts"], m["note"] = "pending", 0, ""
                m.pop("checkpoint", None)
        st["status"] = "paused" if st.get("plan_approved") else "planned"
        checkpoint(root, st, f"Undo to {target['label']}")
        save_state(root, st)
        (root / "PLAN.md").write_text(_plan_md(st), encoding="utf-8")
        refresh_map(root)
        _progress(root, f"Undo: files are back at '{target['label']}'.")
        _log(root, st, f"Undo to '{target['label']}'.")
        return _ok(f"Files are back at '{target['label']}'. Resume rebuilds the later steps.", path=str(root),
                   checkpoint=target["label"])
    except Exception as exc:
        return _err(str(exc))


def _summary(root: Path) -> dict[str, Any]:
    st = load_state(root)
    t = _threads.get(st["name"])
    shown = st.get("status")
    if shown in ("building", "waiting") and _stop_file(root).exists():
        shown = "stopping" if (t and t.is_alive()) else "paused"
    return {"name": st["name"], "title": st.get("title"), "path": str(root), "status": shown,
            "running": bool(t and t.is_alive()), "goal": st.get("goal"), "kind": st.get("kind"),
            "done": sum(1 for m in st["milestones"] if m.get("status") == "done"), "total": len(st["milestones"]),
            "milestones": [{"n": i + 1, "title": m["title"], "status": m.get("status"), "attempts": m.get("attempts", 0),
                            "note": m.get("note", "")} for i, m in enumerate(st["milestones"])],
            "checkpoints": [{"id": c["id"], "label": c["label"], "time": c.get("time")} for c in st.get("checkpoints") or []][-12:],
            "log": st.get("log", [])[-14:], "run": st.get("run"), "plan_approved": st.get("plan_approved", False),
            "packages": st.get("packages") or [], "shots": st.get("shots") or []}


def status(project: str = "") -> dict[str, Any]:
    try:
        if project:
            root = _project(project)
            s = _summary(root)
            return _ok(f"{s['title']}: {s['status']} ({s['done']}/{s['total']} milestones) in {root}", project=s,
                       plan=(root / "PLAN.md").read_text(encoding="utf-8") if (root / "PLAN.md").exists() else "")
        items = []
        for name, path in _registry().items():
            p = Path(path)
            if (p / STATE_DIR / "state.json").is_file():
                s = _summary(p)
                items.append({k: s[k] for k in ("name", "title", "path", "status", "running", "done", "total")})
        return _ok(f"{len(items)} project(s). New projects go to {projects_root()}.", projects=items, root=str(projects_root()))
    except Exception as exc:
        return _err(str(exc))


def start() -> list[str]:
    """On app start: carry on with builds that were running when Ped Bot closed (Stop is remembered)."""
    resumed = []
    for name, path in _registry().items():
        root = Path(path)
        try:
            st = load_state(root)
        except Exception:
            continue
        if st.get("status") in ("building", "waiting") and st.get("plan_approved") and not _stop_file(root).exists():
            try:
                _log(root, st, "Ped Bot restarted: carrying on.")
                if _start_thread(st["name"], root):
                    resumed.append(name)
            except Exception:
                pass
    return resumed


def open_folder(project: str) -> dict[str, Any]:
    try:
        root = _project(project)
        if os.name == "nt":
            os.startfile(str(root))   # type: ignore[attr-defined]
        return _ok(f"Opened {root}", path=str(root))
    except Exception as exc:
        return _err(str(exc))


def _safe_state_file(root: Path, rel: str) -> Path:
    p = (root / rel).resolve()
    shots = (root / STATE_DIR / "shots").resolve()
    if shots not in p.parents or p.suffix.lower() != ".png" or not p.is_file():
        raise ValueError("Not a project screenshot.")
    return p


def dispatch(data: dict[str, Any]) -> dict[str, Any]:
    """/api/project_builder (the Project Builder page)."""
    a = str(data.get("action") or "list")
    p = str(data.get("project") or "")
    if a == "list":
        return status("")
    if a == "status":
        return status(p)
    if a == "create":
        return create(str(data.get("name") or ""), str(data.get("goal") or ""), str(data.get("kind") or "auto"),
                      str(data.get("location") or ""), str(data.get("template") or ""))
    if a in ("approve", "build"):
        return build(p, approve=True)
    if a == "resume":
        return resume(p)
    if a == "stop":
        return stop(p)
    if a == "undo":
        return undo(p, int(data.get("checkpoint") or 0))
    if a == "revise":
        return revise_plan(p, str(data.get("request") or ""))
    if a == "open":
        return open_folder(p)
    if a == "templates":
        return _ok("Templates", templates=[{"id": k, **v} for k, v in TEMPLATES.items()], kinds=KINDS)
    if a == "image":
        try:
            import base64

            root = _project(p)
            img = _safe_state_file(root, str(data.get("path") or ""))
            return _ok("image", data="data:image/png;base64," + base64.b64encode(img.read_bytes()).decode())
        except Exception as exc:
            return _err(str(exc))
    return _err("Unknown action.")


# ---------------------------------------------------------------- tool declarations
def _decl(name: str, desc: str, props: dict[str, Any], req: list[str]) -> dict[str, Any]:
    return {"name": name, "description": desc, "parameters": {"type": "object", "properties": props, "required": req}}


S = {"type": "string"}
I = {"type": "integer"}
P = {"project": {"type": "string", "description": "Project name (project_status lists them)."}}
DECLARATIONS = [
    _decl("project_create", "Project Builder step 1 for a BIG app (many files: desktop Tkinter/PySide, Flask/FastAPI, Electron, static web, "
          "Pygame, CLI, 3D games with Ursina/Panda3D/ModernGL, three.js 3D web, Blender scripts). Makes the folder (default Documents\\PedBot Projects\\<name>) and a PLAN.md checklist. Show the plan to Pedro "
          "and wait for his yes before project_build.",
          {"name": S, "goal": S, "kind": {"type": "string", "enum": list(KINDS)}, "location": {"type": "string", "description": "Optional parent folder."},
           "template": {"type": "string", "enum": list(TEMPLATES), "description": "Optional starting template, e.g. 3d-game (Ursina)."}},
          ["name"]),
    _decl("project_build", "Start (after Pedro approved the plan) or continue building a project in the background, milestone by milestone "
          "with run/test/fix and a checkpoint per milestone.", {**P}, ["project"]),
    _decl("project_status", "List projects, or show one project's checklist, live status, checkpoints and log.", {**P}, []),
    _decl("project_stop", "Stop a project build (it can be resumed later, even after a restart).", {**P}, ["project"]),
    _decl("project_resume", "Resume a stopped or stuck project build from the current milestone.", {**P}, ["project"]),
    _decl("project_undo", "Roll a project's files back to a checkpoint (default: before the last milestone).",
          {**P, "checkpoint_id": I}, ["project"]),
    _decl("project_revise_plan", "Change a project's plan as Pedro asks (then show it again for his OK).", {**P, "request": S}, ["project", "request"]),
    _decl("project_list_tree", "List the files in a project.", {**P, "sub": S, "depth": I}, ["project"]),
    _decl("project_read_file", "Read part of a project file with line numbers (start/end lines, max 400 lines).",
          {**P, "path": S, "start": I, "end": I}, ["project", "path"]),
    _decl("project_search_code", "Search a project's files for text (or a regex).", {**P, "pattern": S, "glob": S, "regex": {"type": "boolean"}},
          ["project", "pattern"]),
    _decl("project_write_file", "Write a whole file inside a project (complete content, no placeholders).", {**P, "path": S, "content": S},
          ["project", "path", "content"]),
    _decl("project_apply_edit", "Patch a project file: replace an exact SEARCH text with REPLACE text.",
          {**P, "path": S, "search": S, "replace": S, "count": I}, ["project", "path", "search", "replace"]),
    _decl("project_run_command", "Run python / pip install (approved packages) / pytest / npm / node inside the project's .venv with a "
          "timeout. Prefix with 'smoke ' to start a window, game or server for a few seconds and check it does not crash; "
          "'shot python main.py' (or 'shot index.html') saves and checks a screenshot of a 3D/visual app.",
          {**P, "command": S, "timeout_seconds": I}, ["project", "command"]),
    _decl("project_run_tests", "Compile every Python file and run the project's tests (pytest or npm test).", {**P, "command": S}, ["project"]),
]
TOOLS = {
    "project_create": create, "project_build": build, "project_status": status, "project_stop": stop,
    "project_resume": resume, "project_undo": lambda project, checkpoint_id=0: undo(project, checkpoint_id),
    "project_revise_plan": revise_plan, "project_list_tree": list_tree, "project_read_file": read_file,
    "project_search_code": search_code, "project_write_file": write_file, "project_apply_edit": apply_edit,
    "project_run_command": run_command, "project_run_tests": run_tests,
}
