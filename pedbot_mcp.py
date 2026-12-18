r"""Ped Bot MCP bridge (1.9.7): lets Freebuff Desktop / Buffy (or any MCP client) use this PC.

A local stdio MCP server (JSON-RPC 2.0, one JSON message per line). Freebuff starts it
with Ped Bot's own Python:

    python.exe  <Ped Bot folder>\main.py --mcp
    python.exe  <Ped Bot folder>\pedbot_mcp.py

stdout carries only JSON-RPC messages; logs go to stderr.

Tools: take_screenshot, click, double_click, right_click, move_mouse, drag, scroll,
type_text, press_key, hotkey, list_windows, focus_window, open_app, list_directory,
read_file, write_file, get_pc_status.

Coordinates are physical screen pixels, the same pixels as take_screenshot reports in
screen_width/screen_height. When the returned image was shrunk, multiply image pixels by
screen_width / image_width.

Safety:
- Ped Bot's "Pause all" (safe mode) blocks every action (mouse, keyboard, apps, windows,
  file writes). It is read from disk on every call, so pressing Pause all in Ped Bot
  stops Freebuff at once.
- A local stop switch: create the file <storage>\mcp_stop.flag (or set PEDBOT_MCP_STOP=1)
  and every action is refused until the file is removed.
- PyAutoGUI's corner failsafe stays on: slamming the pointer into a screen corner aborts.
- Ped Bot's own rules still apply: secret text (passwords, keys) and card numbers are
  never typed, files follow rules.yaml paths, .exe writes are refused, and Ped Bot's
  secret files (.env, tokens, keys) cannot be read.
"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

SERVER_NAME = "ped-bot"
try:
    from updater import VERSION as SERVER_VERSION
except Exception:  # pragma: no cover
    SERVER_VERSION = "1.9.7"
SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05", "2024-10-07")
DEFAULT_PROTOCOL = "2025-06-18"
MAX_IMAGE_WIDTH = 1280
READ_FILE_LIMIT = 200_000
WRITE_FILE_LIMIT = 2_000_000
SECRET_FILE_NAMES = {".env", "remote_token.txt", "youtube_token.json", "contacts.json", "credentials.json",
                     "token.json", "supabase_public.py"}
SECRET_SUFFIXES = {".pem", ".key", ".pfx", ".p12", ".jks", ".keystore"}

_real_stdout = None  # the JSON-RPC output stream; everything else goes to stderr


def log(message: str) -> None:
    try:
        sys.stderr.write(f"[pedbot-mcp] {message}\n")
        sys.stderr.flush()
    except Exception:
        pass


class ToolError(Exception):
    """A tool failed; reported as an isError tool result."""


# ---------------------------------------------------------------- safety


def _storage_dir() -> Path:
    try:
        import agent_config

        return Path(agent_config.storage_dir())
    except Exception:
        return APP_DIR / "workspace"


def safe_mode_on() -> bool:
    """Ped Bot Pause all, read fresh from disk (another process sets it)."""
    try:
        data = json.loads((_storage_dir() / "safe_mode.json").read_text(encoding="utf-8"))
        return bool(isinstance(data, dict) and data.get("paused"))
    except (OSError, ValueError):
        return False


def stop_file() -> Path:
    return _storage_dir() / "mcp_stop.flag"


def local_stop_on() -> bool:
    if os.environ.get("PEDBOT_MCP_STOP", "").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    try:
        return stop_file().exists()
    except OSError:
        return False


def blocked_reason() -> str | None:
    if safe_mode_on():
        return ("Blocked: Ped Bot safe mode (Pause all) is on, so Freebuff cannot control this PC. "
                "Press Resume in Ped Bot to allow it again.")
    if local_stop_on():
        return ("Blocked: the Ped Bot MCP stop switch is on. Remove " + str(stop_file()) +
                " (or unset PEDBOT_MCP_STOP) to allow PC control again.")
    return None


def _failsafe(exc: BaseException) -> str | None:
    if type(exc).__name__ == "FailSafeException":
        return "Stopped by the corner failsafe: the mouse pointer is in a screen corner. Move it away and try again."
    return None


# ---------------------------------------------------------------- desktop helpers


def _agent() -> Any:
    import agent_core

    return agent_core


def _desktop() -> Any:
    return _agent()._desktop()  # pyautogui with FAILSAFE on


def screen_size() -> tuple[int, int]:
    try:
        return _agent()._screen_size()
    except Exception:
        return 0, 0


def _point(args: dict[str, Any], xk: str = "x", yk: str = "y", required: bool = True) -> tuple[int, int] | None:
    x, y = args.get(xk), args.get(yk)
    if x is None and y is None and not required:
        return None
    if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        raise ToolError(f"{xk} and {yk} must be numbers (screen pixels).")
    w, h = screen_size()
    px, py = int(round(x)), int(round(y))
    if w > 0 and h > 0 and not (0 <= px < w and 0 <= py < h):
        raise ToolError(f"({px}, {py}) is outside the screen ({w}x{h}). Coordinates are screen pixels.")
    return px, py


def _hold():
    import desktop_share

    return desktop_share.hold(claim=False)


def _active_window_title() -> str:
    if os.name != "nt":
        return ""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        n = int(user32.GetWindowTextLengthW(hwnd))
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value
    except Exception:
        return ""


def _windows() -> list[dict[str, Any]]:
    agent = _agent()
    rows: list[dict[str, Any]] = []
    if getattr(agent, "window_list_override", None) is not None:
        return list(agent.window_list_override())
    if os.name != "nt":
        raise ToolError("Listing windows is only available on Windows.")
    import ctypes

    user32 = ctypes.windll.user32
    fg = int(user32.GetForegroundWindow() or 0)
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def callback(hwnd: int, _l: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        n = int(user32.GetWindowTextLengthW(hwnd))
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        if title and title not in {"Program Manager", "Windows Input Experience"}:
            rows.append({"title": title, "minimized": bool(user32.IsIconic(hwnd)), "active": int(hwnd) == fg})
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return rows


# ---------------------------------------------------------------- tools

_MODS = {"ctrl", "control", "alt", "shift", "win", "windows", "cmd", "command", "meta", "super", "option"}
_MOD_MAP = {"control": "ctrl", "windows": "win", "cmd": "win", "command": "win", "meta": "win", "super": "win",
            "option": "alt"}
_KEY_MAP = {"return": "enter", "escape": "esc", "del": "delete", "pgup": "pageup", "pgdn": "pagedown",
            "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right", " ": "space",
            "spacebar": "space", "ins": "insert", "caps": "capslock"}


def _key_name(token: str) -> str:
    t = token.strip().casefold()
    t = _MOD_MAP.get(t, t)
    t = _KEY_MAP.get(t, t)
    if not t:
        raise ToolError("Empty key name.")
    if len(t) == 1 or t in _MODS or t in {
        "enter", "esc", "tab", "backspace", "delete", "up", "down", "left", "right", "home", "end", "space",
        "pageup", "pagedown", "insert", "capslock", "printscreen", "numlock", "scrolllock", "pause",
        "volumeup", "volumedown", "volumemute", "playpause", "win",
    } or (t.startswith("f") and t[1:].isdigit() and 1 <= int(t[1:]) <= 24):
        return t
    raise ToolError(f'Unknown key "{token}".')


def _parse_combo(keys: Any) -> list[str]:
    if isinstance(keys, list):
        parts = [str(k) for k in keys]
    else:
        text = str(keys or "").strip()
        if not text:
            raise ToolError("keys is required, e.g. \"ctrl+c\" or \"enter\".")
        parts = [p for p in text.replace(" ", "+").split("+") if p] if text != "+" else ["+"]
    combo = [_key_name(p) for p in parts]
    if len(combo) > 5:
        raise ToolError("Too many keys in one shortcut.")
    return combo


def t_take_screenshot(args: dict[str, Any]) -> dict[str, Any]:
    agent = _agent()
    try:
        from PIL import Image
    except ImportError as exc:
        raise ToolError("Pillow is not installed in Ped Bot's Python.") from exc
    try:
        with _hold():
            if agent.screenshot_override is not None:
                raw, sw, sh = agent._capture_override()
                image = Image.open(io.BytesIO(raw))
                image.load()
            else:
                image, sw, sh = agent._grab_mss_image()
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Screenshot failed: {exc}") from exc
    import mouse_controller

    image = mouse_controller.align_to_screen(image, sw, sh)
    max_w = args.get("max_width", MAX_IMAGE_WIDTH)
    try:
        max_w = max(320, min(int(max_w), 3840))
    except (TypeError, ValueError):
        max_w = MAX_IMAGE_WIDTH
    if image.size[0] > max_w:
        image = image.resize((max_w, max(1, round(image.size[1] * max_w / image.size[0]))))
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="PNG", optimize=True)
    iw, ih = image.size
    info = {
        "screen_width": sw, "screen_height": sh, "image_width": iw, "image_height": ih,
        "scale": round(iw / sw, 4) if sw else 1.0,
        "coordinates": "Use physical screen pixels (screen_width x screen_height). "
                       "If you read a point on this image, multiply by screen_width / image_width.",
        "active_window": _active_window_title(),
    }
    return {"_image": (base64.b64encode(buf.getvalue()).decode("ascii"), "image/png"), "_json": info}


def _click(args: dict[str, Any], button: str, clicks: int) -> dict[str, Any]:
    pt = _point(args, required=False)
    try:
        with _hold():
            d = _desktop()
            if pt is None:
                d.click(clicks=clicks, button=button)
                pos = d.position()
                pt = (int(pos[0]), int(pos[1]))
            else:
                d.click(pt[0], pt[1], clicks=clicks, button=button)
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Click failed: {exc}") from exc
    name = {("left", 1): "Clicked", ("left", 2): "Double-clicked", ("right", 1): "Right-clicked"}.get(
        (button, clicks), f"{button}-clicked")
    return {"ok": True, "message": f"{name} at ({pt[0]}, {pt[1]}).", "x": pt[0], "y": pt[1]}


def t_click(args):
    button = str(args.get("button") or "left").casefold()
    if button not in {"left", "right", "middle"}:
        raise ToolError("button must be left, right, or middle.")
    return _click(args, button, 1)


def t_double_click(args):
    return _click(args, "left", 2)


def t_right_click(args):
    return _click(args, "right", 1)


def t_move_mouse(args):
    pt = _point(args)
    try:
        with _hold():
            _desktop().moveTo(pt[0], pt[1], duration=0)
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Move failed: {exc}") from exc
    return {"ok": True, "message": f"Moved the pointer to ({pt[0]}, {pt[1]}).", "x": pt[0], "y": pt[1]}


def t_drag(args):
    start = _point(args, "start_x", "start_y", required=False)
    end = _point(args, "end_x", "end_y")
    button = str(args.get("button") or "left").casefold()
    if button not in {"left", "right", "middle"}:
        raise ToolError("button must be left, right, or middle.")
    try:
        duration = float(args.get("duration", 0.6))
    except (TypeError, ValueError):
        duration = 0.6
    duration = max(0.1, min(duration, 5.0))
    try:
        with _hold():
            d = _desktop()
            if start is not None:
                d.moveTo(start[0], start[1], duration=0)
            else:
                pos = d.position()
                start = (int(pos[0]), int(pos[1]))
            d.mouseDown(button=button)
            try:
                steps = max(4, int(duration / 0.05))
                for i in range(1, steps + 1):
                    if blocked_reason():
                        break
                    x = start[0] + (end[0] - start[0]) * i / steps
                    y = start[1] + (end[1] - start[1]) * i / steps
                    d.moveTo(int(round(x)), int(round(y)), duration=0)
                    time.sleep(duration / steps)
            finally:
                d.mouseUp(button=button)
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Drag failed: {exc}") from exc
    return {"ok": True, "message": f"Dragged from ({start[0]}, {start[1]}) to ({end[0]}, {end[1]})."}


def t_scroll(args):
    direction = str(args.get("direction") or "down").casefold()
    if direction not in {"up", "down", "left", "right"}:
        raise ToolError("direction must be up, down, left, or right.")
    try:
        amount = int(args.get("amount", 3))
    except (TypeError, ValueError):
        raise ToolError("amount must be a whole number of wheel clicks (1-50).")
    if not 1 <= amount <= 50:
        raise ToolError("amount must be from 1 to 50.")
    pt = _point(args, required=False)
    import mouse_controller

    signed = amount if direction in {"up", "right"} else -amount
    try:
        with _hold():
            mouse_controller.scroll_wheel(_desktop(), signed, horizontal=direction in {"left", "right"},
                                          x=pt[0] if pt else None, y=pt[1] if pt else None)
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Scroll failed: {exc}") from exc
    where = f" at ({pt[0]}, {pt[1]})" if pt else ""
    return {"ok": True, "message": f"Scrolled {direction} {amount}{where}."}


def t_type_text(args):
    text = args.get("text")
    if not isinstance(text, str) or text == "":
        raise ToolError("text is required.")
    if len(text) > 5000:
        raise ToolError("type_text is limited to 5000 characters per call.")
    agent = _agent()
    try:
        import rules

        if rules.limit("refuse_secret_text") and agent._memory_is_secret(text):
            raise ToolError("Refusing to type a password, API key, or token.")
    except ToolError:
        raise
    except Exception:
        pass
    try:
        import order_flow

        blocked = order_flow.blocked_typing(text)
        if blocked:
            raise ToolError(blocked)
    except ToolError:
        raise
    except Exception:
        pass
    press_enter = bool(args.get("press_enter"))
    try:
        with _hold():
            lines = text.replace("\r\n", "\n").split("\n")
            for i, line in enumerate(lines):
                if i:
                    _desktop().press("enter")
                for at in range(0, len(line), 8):
                    reason = blocked_reason()
                    if reason:
                        raise ToolError(reason + " (typing stopped part-way)")
                    chunk = line[at:at + 8]
                    if chunk.isascii():
                        _desktop().write(chunk, interval=0)
                    else:
                        agent._type_into_focused_window(chunk)
            if press_enter:
                _desktop().press("enter")
    except ToolError:
        raise
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Typing failed: {exc}") from exc
    return {"ok": True, "message": f"Typed {len(text)} character(s)." + (" Pressed Enter." if press_enter else "")}


def t_press_key(args):
    keys = args.get("key", args.get("keys"))
    combos_raw = keys if isinstance(keys, list) and keys and isinstance(keys[0], list) else None
    if combos_raw is None and isinstance(keys, str) and ("," in keys):
        combos = [_parse_combo(p) for p in keys.split(",") if p.strip()]
    elif combos_raw is not None:
        combos = [_parse_combo(p) for p in combos_raw]
    else:
        combos = [_parse_combo(keys)]
    try:
        presses = int(args.get("presses", 1))
    except (TypeError, ValueError):
        presses = 1
    presses = max(1, min(presses, 50))
    try:
        with _hold():
            d = _desktop()
            for _ in range(presses):
                for combo in combos:
                    if blocked_reason():
                        raise ToolError(blocked_reason())
                    if len(combo) == 1:
                        d.press(combo[0])
                    else:
                        d.hotkey(*combo)
    except ToolError:
        raise
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Key press failed: {exc}") from exc
    shown = ", ".join("+".join(c) for c in combos)
    return {"ok": True, "message": f"Pressed {shown}" + (f" x{presses}." if presses > 1 else ".")}


def t_hotkey(args):
    combo = _parse_combo(args.get("keys", args.get("key")))
    try:
        with _hold():
            d = _desktop()
            if len(combo) == 1:
                d.press(combo[0])
            else:
                d.hotkey(*combo)
    except Exception as exc:
        raise ToolError(_failsafe(exc) or f"Hotkey failed: {exc}") from exc
    return {"ok": True, "message": f"Pressed {'+'.join(combo)}."}


def t_list_windows(args):
    rows = _windows()
    text = "\n".join(("- " + r["title"] + (" (active)" if r.get("active") else "") +
                      (" (minimized)" if r.get("minimized") else "")) for r in rows) or "No open windows found."
    return {"ok": True, "windows": rows, "message": f"{len(rows)} open window(s):\n{text}"}


def t_focus_window(args):
    title = str(args.get("title") or args.get("window_title") or "").strip()
    if not title:
        raise ToolError("title is required (part of the window title).")
    import window_control

    result = window_control.focus_window(title)
    if not result.get("ok"):
        raise ToolError(str(result.get("error") or "Could not focus that window."))
    return {"ok": True, "message": str(result.get("message") or f"Focused {title}.")}


def t_open_app(args):
    name = str(args.get("name") or args.get("app_name") or "").strip()
    if not name:
        raise ToolError("name is required, e.g. \"notepad\", \"chrome\", \"calculator\".")
    if len(name) > 80:
        raise ToolError("name is too long.")
    result = _agent().launch_application(name)
    if not result.get("ok"):
        raise ToolError(str(result.get("error") or f"Could not open {name}."))
    time.sleep(min(float(args.get("wait", 1.0) or 0), 10.0))
    return {"ok": True, "message": str(result.get("message") or f"Opened {name}."), "target": result.get("target", "")}


def _path(raw: Any) -> Path:
    import pc_fast_tools

    text = str(raw or "").strip().strip('"')
    if not text:
        raise ToolError("path is required.")
    p = pc_fast_tools._folder(text)
    if not p.is_absolute():
        p = Path.home() / p
    return p.resolve()


def _is_secret_file(p: Path) -> bool:
    name = p.name.casefold()
    if name in SECRET_FILE_NAMES or name.startswith(".env"):
        return True
    if p.suffix.casefold() in SECRET_SUFFIXES:
        return True
    return False


def t_list_directory(args):
    import pc_fast_tools

    folder = _path(args.get("path") or "~")
    if not folder.is_dir():
        raise ToolError(f"Folder not found: {folder}")
    result = pc_fast_tools.list_files(str(folder), sort=str(args.get("sort") or "name"),
                                      limit=int(args.get("limit") or 100), pattern=str(args.get("pattern") or "*"))
    if not result.get("ok"):
        raise ToolError(str(result.get("error")))
    return result


def t_read_file(args):
    p = _path(args.get("path"))
    if _is_secret_file(p):
        raise ToolError(f"Refusing to read {p.name}: it can hold passwords or keys.")
    agent = _agent()
    try:
        if agent._is_blocked_system_path(p):
            raise ToolError(f"That path is blocked by Ped Bot's rules: {p}")
    except ToolError:
        raise
    except Exception:
        pass
    if not p.is_file():
        raise ToolError(f"File not found: {p}")
    size = p.stat().st_size
    raw = p.read_bytes()[:READ_FILE_LIMIT + 1]
    if b"\x00" in raw[:4096]:
        return {"ok": True, "path": str(p), "bytes": size, "binary": True,
                "message": f"{p} is a binary file ({size} bytes); not shown as text."}
    text = raw.decode("utf-8", errors="replace")
    truncated = len(raw) > READ_FILE_LIMIT
    if truncated:
        text = text[:READ_FILE_LIMIT]
    return {"ok": True, "path": str(p), "bytes": size, "truncated": truncated, "content": text,
            "message": f"Read {p} ({size} bytes)." + (" Truncated." if truncated else "")}


def t_write_file(args):
    p = _path(args.get("path"))
    content = args.get("content")
    if not isinstance(content, str):
        raise ToolError("content must be a string.")
    if len(content.encode("utf-8")) > WRITE_FILE_LIMIT:
        raise ToolError("write_file is limited to 2 MB.")
    if _is_secret_file(p):
        raise ToolError(f"Refusing to write {p.name}: it can hold passwords or keys.")
    import file_tools

    result = file_tools.write_text_file(str(p), content, overwrite=bool(args.get("overwrite")))
    if not result.get("ok"):
        raise ToolError(str(result.get("error") or "Could not write the file."))
    return {"ok": True, "message": str(result.get("message") or f"Saved {p}."), "path": str(p)}


def t_get_pc_status(args):
    w, h = screen_size()
    pos = None
    try:
        p = _desktop().position()
        pos = {"x": int(p[0]), "y": int(p[1])}
    except Exception:
        pos = None
    safe = safe_mode_on()
    stop = local_stop_on()
    return {
        "ok": True, "platform": sys.platform, "ped_bot_version": SERVER_VERSION,
        "screen_width": w, "screen_height": h, "mouse": pos,
        "active_window": _active_window_title(),
        "safe_mode_paused": safe, "mcp_stop_switch": stop, "actions_allowed": not (safe or stop),
        "stop_switch_file": str(stop_file()),
        "message": ("PC control is paused (safe mode or stop switch)." if (safe or stop)
                    else "PC control is allowed."),
    }

# ---------------------------------------------------------------- 1.9.7 scope addition: Ped Bot bots, groups, memory, skills, routines, Telegram, terminal

def _clean(obj: Any) -> Any:
    """Drop private/binary fields and make a result JSON-safe."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items() if not str(k).startswith("_") and not isinstance(v, (bytes, bytearray))}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def _need(args: dict[str, Any], key: str, *alts: str) -> str:
    for k in (key, *alts):
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    raise ToolError(f"{key} is required.")


def t_list_bots(args):
    import bots

    return _clean(bots.list_bots_tool())


def t_ask_bot(args):
    import bots

    name = _need(args, "bot", "name")
    message = _need(args, "message", "task")
    if bots.get_bot(name) is None:
        raise ToolError(f"No bot named '{name}'. Bots: " + ", ".join(b["name"] for b in bots.list_bots()))
    result = bots.ask_bot(name, "[from Freebuff] " + message)
    if not result.get("ok"):
        raise ToolError(str(result.get("error") or f"{name} did not answer."))
    out = _clean(result)
    out["reply"] = str(result.get("message") or "")
    try:
        import confirm_action

        p = confirm_action.pending()
        if p:
            out["waiting_for_pedro_approval"] = p.get("label", "")
    except Exception:
        pass
    return out


def _find_group(name: str) -> dict[str, Any]:
    import groups

    key = groups._slug(name)
    for g in groups.list_groups():
        if g.get("id") == key or groups._slug(str(g.get("name") or "")) == key:
            return g
    raise ToolError(f"No group named '{name}'. Groups: " + ", ".join(str(g.get("name")) for g in groups.list_groups()))


def t_list_groups(args):
    import bots
    import groups

    names = {b["id"]: b["name"] for b in bots.list_bots()}
    rows = [{"id": g.get("id"), "name": g.get("name"), "purpose": g.get("purpose", ""),
             "members": [names.get(m, m) for m in g.get("members") or []],
             "coordinator": names.get(g.get("coordinator"), g.get("coordinator"))} for g in groups.list_groups()]
    return {"ok": True, "groups": rows, "message": f"{len(rows)} group(s)."}


def t_send_group_message(args):
    import chat_store
    import groups

    group = _find_group(_need(args, "group", "name"))
    message = _need(args, "message", "text")
    session = groups.SESSION_PREFIX + str(group["id"])
    try:
        history = chat_store.history(session, limit=30)
    except Exception:
        history = []
    said: list[tuple[str, str]] = []

    def store(sess: str, role: str, text: str) -> None:
        try:
            chat_store.add(sess, role, text)
        except Exception:
            pass
        if role == "assistant":
            said.append((sess, text))

    store(session, "user", "[from Freebuff] " + message)
    replies = groups.run_group(group, message, history, lambda e: None, store=store)
    out = []
    for item in replies or []:
        try:
            speaker, text = item[0], item[1]
            shown, _chips = groups.for_display(str(text), group)
            out.append({"from": groups.display(speaker).get("name", speaker), "text": shown})
        except Exception:
            out.append({"from": "group", "text": str(item)})
    return {"ok": True, "group": group.get("name"), "replies": out,
            "message": "\n".join(f"{r['from']}: {r['text']}" for r in out) or "The group did not reply."}


def t_read_chat_history(args):
    import bots
    import chat_store
    import groups

    try:
        limit = max(1, min(int(args.get("limit") or 20), 200))
    except (TypeError, ValueError):
        limit = 20
    target = str(args.get("bot") or args.get("group") or args.get("session") or "").strip()
    if not target:
        rows = chat_store.sessions()[:50]
        return {"ok": True, "sessions": [{"session": r.get("session"), "messages": r.get("n"),
                                          "title": str(r.get("title") or "")[:120]} for r in rows],
                "message": f"{len(rows)} chat(s). Pass bot, group or session to read one."}
    session = target
    bot = bots.get_bot(target) if not args.get("group") else None
    if bot is not None and not args.get("session"):
        session = bots.session_for(bot)
    elif not args.get("session"):
        try:
            session = groups.SESSION_PREFIX + str(_find_group(target)["id"])
        except ToolError:
            session = target
    rows = chat_store.history(session, limit=limit)
    lines = [{"role": r.get("role"), "text": bots._public_line(str(r.get("text") or ""), 2000)} for r in rows]
    return {"ok": True, "session": session, "lines": lines,
            "message": "\n".join(f"{l['role']}: {l['text']}" for l in lines) or "No messages yet."}


def t_pedbot_memory(args):
    import bot_ltm
    import shared_memory

    action = str(args.get("action") or "list").casefold()
    bot = str(args.get("bot") or "").strip()
    if action == "list":
        if args.get("shared"):
            return _clean(shared_memory.read_shared(""))
        if bot:
            return _clean(bot_ltm.listing(bot))
        import bots

        out = {"main": bot_ltm.listing("")["items"][:50]}
        for b in bots.list_bots():
            items = bot_ltm.listing(b["id"])["items"]
            if items:
                out[b["name"]] = items[:50]
        shared = shared_memory.keys()[:30]
        return {"ok": True, "memory": _clean(out), "shared_keys": shared, "message": "Saved memories."}
    if action == "search":
        return _clean(bot_ltm.search(bot, _need(args, "query"), int(args.get("limit") or 5)))
    if action == "save":
        text = _need(args, "text")
        if args.get("shared"):
            res = shared_memory.put(_need(args, "key"), text, by="Freebuff")
        else:
            res = bot_ltm.add(bot, text, source="freebuff")
        if not res.get("ok"):
            raise ToolError(str(res.get("error")))
        return _clean(res)
    if action == "read_shared":
        return _clean(shared_memory.read_shared(str(args.get("key") or "")))
    raise ToolError("action must be list, search, save, or read_shared.")


_SKILL_READ = {("learned", "list"), ("learned", "read"), ("learned", "search"), ("learned", "status"),
               ("project_builder", "list"), ("project_builder", "status"), ("project_builder", "templates"),
               ("studio", "shortcuts"), ("studio", "calls"), ("studio", "prices"), ("lab", "job"), ("lab", "osinfo"),
               ("lab", "predict"), ("bot_skills", "list")}


def _skill_is_read(feature: str, action: str, params: dict[str, Any]) -> bool:
    if feature == "studio" and action in {"shortcuts", "calls", "prices"}:
        return str(params.get("studio_action") or "list") == "list"
    return (feature, action) in _SKILL_READ


def t_pedbot_skills(args):
    feature = str(args.get("feature") or "learned").casefold()
    action = str(args.get("action") or "list").casefold()
    params = args.get("params") if isinstance(args.get("params"), dict) else {}
    if not _skill_is_read(feature, action, params):
        reason = blocked_reason()
        if reason:
            raise ToolError(reason)
    if feature == "learned":
        import learned_skills

        data = dict(params, action="job" if action == "status" else action)
        for k in ("name", "query", "url"):
            if k in args and k not in data:
                data[k] = args[k]
        res = learned_skills.dispatch(data)
    elif feature == "project_builder":
        import project_builder

        res = project_builder.dispatch(dict(params, action=action))
    elif feature == "studio":
        import chat_app
        import studio182

        data = dict(params, tool=action)
        if "studio_action" in params:
            data["action"] = params["studio_action"]
        res = chat_app.studio_call(studio182, data)
    elif feature == "lab":
        import chat_app
        import lab183

        res = chat_app.lab_call(lab183, dict(params, tool=action))
    elif feature == "tutor":
        import batch180

        res = batch180.tutor(str(params.get("question") or args.get("question") or ""))
    elif feature == "bot_skills":
        import bots

        which = str(params.get("bot") or args.get("bot") or "")
        if which:
            res = bots.list_bot_skills(which)
        else:
            res = {"ok": True, "bots": {b["name"]: [{"name": sk.get("name"), "text": str(sk.get("text") or "")[:1500]}
                                             for sk in b.get("skills") or []] for b in bots.list_bots()}}
    else:
        raise ToolError("feature must be learned, project_builder, studio, lab, tutor, or bot_skills.")
    res = _clean(res)
    if isinstance(res, dict) and res.get("ok") is False:
        raise ToolError(str(res.get("error") or "That did not work."))
    return res


def _mcp_routine_runner(r: dict[str, Any]) -> str:
    """Run one routine from the MCP process (the app's scheduler runner lives in the Ped Bot app)."""
    brief = (f"[Routine: {r.get('name')} - started on this PC by Freebuff, unattended. Do the work now with your "
             "tools; do not describe it. Only say a step is done when a tool result shows it. If a step needs "
             "Pedro (login, approval), stop and say so.] ")
    prompt = brief + str(r.get("prompt") or "")
    target = r.get("target") or "main"
    if target == "bot":
        import bots

        bot = bots.get_bot(str(r.get("target_id") or ""))
        if bot is None:
            raise RuntimeError("The routine's bot was deleted.")
        return bots.run_bot(bot, prompt, [], unattended=True)
    if target == "group":
        import groups

        group = groups.get_group(str(r.get("target_id") or ""))
        if group is None:
            raise RuntimeError("The routine's group was deleted.")
        replies = groups.run_group(group, prompt, [], lambda e: None)
        return "\n".join(str(x[1]) for x in replies or [])
    import agent_core

    return agent_core.run_agent(prompt, [], agent_core.DEFAULT_MODEL)


def t_pedbot_routines(args):
    import routines

    action = str(args.get("action") or "list").casefold()
    if action == "list":
        return _clean(routines.list_routines())
    if action == "feed":
        return {"ok": True, "feed": _clean(routines.feed())}
    if action == "run":
        reason = blocked_reason()
        if reason:
            raise ToolError(reason)
    name = _need(args, "routine", "name")
    r = routines.find(name)
    if r is None:
        raise ToolError(f"No routine named '{name}'.")
    if action == "run":
        if routines.runner is None:
            routines.runner = _mcp_routine_runner
        return _clean(routines.run_routine(r, manual=True))
    raise ToolError("action must be list, feed, or run.")


def t_send_telegram(args):
    import remote_bridge

    message = _need(args, "message", "text")
    res = remote_bridge.send_remote_update(message)
    if not res.get("ok"):
        raise ToolError(str(res.get("error") or "Could not send."))
    return _clean(res)


def t_run_command(args):
    import terminal_tool

    command = _need(args, "command")
    shell_name = str(args.get("shell") or "powershell").casefold()
    if shell_name not in {"powershell", "cmd"}:
        raise ToolError("shell must be powershell or cmd.")
    why = terminal_tool.check(command)
    if why:
        raise ToolError(why)
    try:
        timeout = max(1, min(int(args.get("timeout_seconds") or 120), 600))
    except (TypeError, ValueError):
        timeout = 120
    res = terminal_tool.run_terminal_command(command, shell_name, str(args.get("cwd") or ""), timeout)
    return _clean(res)



XY = {"x": {"type": "integer", "description": "Screen pixel x (optional: omit x and y to use the current pointer)."},
      "y": {"type": "integer", "description": "Screen pixel y."}}

TOOLS: dict[str, dict[str, Any]] = {
    "take_screenshot": {"fn": t_take_screenshot, "action": False,
        "description": "See the PC screen: returns a PNG screenshot plus screen_width/screen_height, image size, scale and the active window. Coordinates for clicks are physical screen pixels.",
        "schema": {"type": "object", "properties": {"max_width": {"type": "integer", "description": "Max image width (default 1280)."}}}},
    "click": {"fn": t_click, "action": True, "description": "Click at screen pixel (x, y). Optional button: left (default), right, middle.",
        "schema": {"type": "object", "properties": {**XY, "button": {"type": "string", "enum": ["left", "right", "middle"]}}}},
    "double_click": {"fn": t_double_click, "action": True, "description": "Double-click the left button at screen pixel (x, y).",
        "schema": {"type": "object", "properties": XY}},
    "right_click": {"fn": t_right_click, "action": True, "description": "Right-click at screen pixel (x, y), e.g. to open a context menu.",
        "schema": {"type": "object", "properties": XY}},
    "move_mouse": {"fn": t_move_mouse, "action": True, "description": "Move the mouse pointer to screen pixel (x, y) without clicking (e.g. to hover).",
        "schema": {"type": "object", "properties": XY, "required": ["x", "y"]}},
    "drag": {"fn": t_drag, "action": True,
        "description": "Press, drag and release: from (start_x, start_y) (or the current pointer) to (end_x, end_y), in screen pixels.",
        "schema": {"type": "object", "properties": {
            "start_x": {"type": "integer"}, "start_y": {"type": "integer"},
            "end_x": {"type": "integer"}, "end_y": {"type": "integer"},
            "button": {"type": "string", "enum": ["left", "right", "middle"]},
            "duration": {"type": "number", "description": "Seconds for the drag (default 0.6)."}},
            "required": ["end_x", "end_y"]}},
    "scroll": {"fn": t_scroll, "action": True, "description": "Scroll the mouse wheel up, down, left or right by amount wheel clicks (default down 3), optionally at (x, y).",
        "schema": {"type": "object", "properties": {**XY, "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                                                     "amount": {"type": "integer", "description": "Wheel clicks, 1-50."}}}},
    "type_text": {"fn": t_type_text, "action": True, "description": "Type text into the focused window. Newlines press Enter. Optional press_enter at the end. Passwords, keys and card numbers are refused.",
        "schema": {"type": "object", "properties": {"text": {"type": "string"}, "press_enter": {"type": "boolean"}}, "required": ["text"]}},
    "press_key": {"fn": t_press_key, "action": True,
        "description": "Press a key or shortcut, e.g. \"enter\", \"tab\", \"escape\", \"ctrl+c\", \"alt+tab\", \"win+d\". Comma-separate several (\"tab, tab, enter\"). Optional presses count.",
        "schema": {"type": "object", "properties": {"key": {"type": "string"}, "presses": {"type": "integer"}}, "required": ["key"]}},
    "hotkey": {"fn": t_hotkey, "action": True, "description": "Press a keyboard shortcut such as \"ctrl+s\", \"ctrl+shift+esc\" or \"alt+f4\".",
        "schema": {"type": "object", "properties": {"keys": {"type": "string"}}, "required": ["keys"]}},
    "list_windows": {"fn": t_list_windows, "action": False, "description": "List the titles of open windows on the PC.",
        "schema": {"type": "object", "properties": {}}},
    "focus_window": {"fn": t_focus_window, "action": True, "description": "Bring the first window whose title contains the given text to the front.",
        "schema": {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}},
    "open_app": {"fn": t_open_app, "action": True, "description": "Open an app by name (notepad, calculator, chrome, edge, excel, word, file explorer, settings...). Never runs shell commands.",
        "schema": {"type": "object", "properties": {"name": {"type": "string"}, "wait": {"type": "number", "description": "Seconds to wait after opening (default 1)."}}, "required": ["name"]}},
    "list_directory": {"fn": t_list_directory, "action": False, "description": "List files and folders in a folder. path may be Desktop, Downloads, Documents or a full path.",
        "schema": {"type": "object", "properties": {"path": {"type": "string"}, "pattern": {"type": "string"}, "sort": {"type": "string", "enum": ["name", "newest", "oldest", "largest", "smallest"]}, "limit": {"type": "integer"}}}},
    "read_file": {"fn": t_read_file, "action": False, "description": "Read a text file (up to 200 KB). Secret files such as .env and key files are refused.",
        "schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    "write_file": {"fn": t_write_file, "action": True, "description": "Write a text file. Follows Ped Bot's file rules; existing files need overwrite=true. Nothing is ever deleted.",
        "schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}, "overwrite": {"type": "boolean"}}, "required": ["path", "content"]}},
    "get_pc_status": {"fn": t_get_pc_status, "action": False, "description": "Screen size, mouse position, active window, and whether safe mode (Pause all) or the MCP stop switch blocks PC control.",
        "schema": {"type": "object", "properties": {}}},
    "list_bots": {"fn": t_list_bots, "action": False, "description": "List Pedro's Ped Bot bots (name, role, tools).",
        "schema": {"type": "object", "properties": {}}},
    "ask_bot": {"fn": t_ask_bot, "action": True, "description": "Send a message to a named Ped Bot bot and return its reply. The bot uses its own Ped Bot tools, memory and skills. May take a while.",
        "schema": {"type": "object", "properties": {"bot": {"type": "string"}, "message": {"type": "string"}}, "required": ["bot", "message"]}},
    "list_groups": {"fn": t_list_groups, "action": False, "description": "List Ped Bot bot groups with members and purpose.",
        "schema": {"type": "object", "properties": {}}},
    "send_group_message": {"fn": t_send_group_message, "action": True, "description": "Post a message in a Ped Bot bot group and return what the bots replied. Use @name to address one member.",
        "schema": {"type": "object", "properties": {"group": {"type": "string"}, "message": {"type": "string"}}, "required": ["group", "message"]}},
    "read_chat_history": {"fn": t_read_chat_history, "action": False, "description": "Read recent messages of a bot chat, a group chat, or a session. With no target, lists chats.",
        "schema": {"type": "object", "properties": {"bot": {"type": "string"}, "group": {"type": "string"}, "session": {"type": "string"}, "limit": {"type": "integer"}}}},
    "pedbot_memory": {"fn": t_pedbot_memory, "action": False, "description": "Ped Bot memory. action: list (all or one bot), search (query), save (text; optional bot, or shared=true with key), read_shared (key). Saving is blocked while stopped.",
        "schema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["list", "search", "save", "read_shared"]}, "bot": {"type": "string"}, "query": {"type": "string"}, "text": {"type": "string"}, "shared": {"type": "boolean"}, "key": {"type": "string"}, "limit": {"type": "integer"}}}},
    "pedbot_skills": {"fn": t_pedbot_skills, "action": False, "description": "Ped Bot skills and features. feature: learned (action list/read/search/status/learn), project_builder (list/status/templates/create/build/resume/stop/undo/revise), studio (tool name such as trends, shortcuts, calls, prices, wa, video), lab (swarm, predict, company, osinfo, job...), tutor (Screen Tutor: params.question), bot_skills (a bot's saved skills). Extra arguments go in params. Actions that change things are blocked while stopped.",
        "schema": {"type": "object", "properties": {"feature": {"type": "string", "enum": ["learned", "project_builder", "studio", "lab", "tutor", "bot_skills"]}, "action": {"type": "string"}, "params": {"type": "object"}, "name": {"type": "string"}, "query": {"type": "string"}}}},
    "pedbot_routines": {"fn": t_pedbot_routines, "action": False, "description": "Ped Bot routines: action list, feed (recent runs), or run (routine name; runs through the open Ped Bot app).",
        "schema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["list", "feed", "run"]}, "routine": {"type": "string"}}}},
    "send_telegram": {"fn": t_send_telegram, "action": True, "description": "Send a message to Pedro's Telegram through Ped Bot's phone bridge (only if Telegram is configured in Ped Bot).",
        "schema": {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}},
    "run_command": {"fn": t_run_command, "action": True, "description": "Run a PowerShell (default) or cmd command on this PC through Ped Bot's terminal tool, which refuses dangerous commands. Returns output and exit code.",
        "schema": {"type": "object", "properties": {"command": {"type": "string"}, "shell": {"type": "string", "enum": ["powershell", "cmd"]}, "cwd": {"type": "string"}, "timeout_seconds": {"type": "integer"}}, "required": ["command"]}},
}


def call_tool(name: str, args: Any) -> dict[str, Any]:
    spec = TOOLS.get(name)
    if spec is None:
        return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return {"content": [{"type": "text", "text": "arguments must be an object."}], "isError": True}
    saving_memory = (name == "pedbot_memory" and isinstance(args, dict)
                     and str(args.get("action") or "").casefold() == "save")
    if spec["action"] or saving_memory:
        reason = blocked_reason()
        if reason:
            return {"content": [{"type": "text", "text": reason}], "isError": True}
    try:
        out = spec["fn"](dict(args))
    except ToolError as exc:
        return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    except Exception as exc:  # never crash the server on a tool error
        log(f"{name} crashed: {traceback.format_exc()}")
        return {"content": [{"type": "text", "text": _failsafe(exc) or f"{name} failed: {exc}"}], "isError": True}
    if "_image" in out:
        data, mime = out["_image"]
        info = out["_json"]
        return {"content": [{"type": "image", "data": data, "mimeType": mime},
                            {"type": "text", "text": json.dumps(info, ensure_ascii=False)}],
                "structuredContent": info, "isError": False}
    text = out.get("message") if isinstance(out, dict) else None
    body = json.dumps(out, ensure_ascii=False, default=str)
    content = [{"type": "text", "text": (str(text) + "\n" + body) if text else body}]
    result: dict[str, Any] = {"content": content, "isError": False}
    if isinstance(out, dict):
        result["structuredContent"] = json.loads(body)
    return result


# ---------------------------------------------------------------- JSON-RPC


def _resp(mid: Any, result: Any = None, error: dict[str, Any] | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {"jsonrpc": "2.0", "id": mid}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    return msg


def handle(msg: Any) -> dict[str, Any] | list[dict[str, Any]] | None:
    if isinstance(msg, list):
        out = [r for r in (handle(m) for m in msg) if r is not None]
        return out or None
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        mid = msg.get("id") if isinstance(msg, dict) else None
        return _resp(mid, error={"code": -32600, "message": "Invalid Request"})
    method = msg["method"]
    has_id = "id" in msg and msg.get("id") is not None
    mid = msg.get("id")
    params = msg.get("params") or {}
    if not has_id:  # notification
        return None
    if method == "initialize":
        want = str((params or {}).get("protocolVersion") or "")
        proto = want if want in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
        return _resp(mid, {"protocolVersion": proto, "capabilities": {"tools": {"listChanged": False}},
                           "serverInfo": {"name": SERVER_NAME, "title": "Ped Bot PC control", "version": SERVER_VERSION},
                           "instructions": ("Controls Pedro's Windows PC through Ped Bot. Coordinates are physical screen "
                                            "pixels. Take a screenshot to see the screen. Actions are blocked while Ped Bot "
                                            "safe mode (Pause all) or the MCP stop switch is on.")})
    if method == "ping":
        return _resp(mid, {})
    if method == "tools/list":
        return _resp(mid, {"tools": [{"name": n, "description": s["description"], "inputSchema": s["schema"],
                                      "annotations": {"readOnlyHint": not s["action"]}} for n, s in TOOLS.items()]})
    if method == "tools/call":
        if not isinstance(params, dict):
            return _resp(mid, error={"code": -32602, "message": "params must be an object"})
        name = params.get("name")
        if not isinstance(name, str):
            return _resp(mid, error={"code": -32602, "message": "params.name is required"})
        return _resp(mid, call_tool(name, params.get("arguments")))
    if method in {"resources/list", "prompts/list"}:
        return _resp(mid, {"resources": []} if method == "resources/list" else {"prompts": []})
    return _resp(mid, error={"code": -32601, "message": f"Method not found: {method}"})


def _write(obj: Any) -> None:
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    _real_stdout.write(data.encode("utf-8"))
    _real_stdout.flush()


def serve(stdin: Any = None, stdout: Any = None) -> int:
    """Run the stdio loop until stdin closes. Accepts newline-delimited JSON and Content-Length framing."""
    global _real_stdout
    inp = stdin if stdin is not None else sys.stdin.buffer
    _real_stdout = stdout if stdout is not None else sys.stdout.buffer
    # Keep stray prints (libraries, warnings) off the protocol stream.
    try:
        sys.stdout = sys.stderr
    except Exception:
        pass
    log(f"Ped Bot MCP bridge {SERVER_VERSION} ready")
    while True:
        line = inp.readline()
        if not line:
            break
        text = line.decode("utf-8", errors="replace").strip()
        if not text:
            continue
        if text.lower().startswith("content-length:"):
            try:
                length = int(text.split(":", 1)[1].strip())
            except ValueError:
                continue
            while True:  # skip remaining headers up to the blank line
                h = inp.readline()
                if not h or h.strip() == b"":
                    break
            text = inp.read(length).decode("utf-8", errors="replace")
        try:
            msg = json.loads(text)
        except ValueError:
            _write(_resp(None, error={"code": -32700, "message": "Parse error"}))
            continue
        try:
            reply = handle(msg)
        except Exception as exc:
            log(traceback.format_exc())
            mid = msg.get("id") if isinstance(msg, dict) else None
            reply = _resp(mid, error={"code": -32603, "message": f"Internal error: {exc}"})
        if reply is not None:
            _write(reply)
    return 0


def set_local_stop(on: bool) -> dict[str, Any]:
    """Create or remove the MCP stop switch file (used by the Ped Bot settings card)."""
    f = stop_file()
    try:
        if on:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("Freebuff / MCP PC control is stopped.\n", encoding="utf-8")
        elif f.exists():
            f.unlink()
    except OSError as exc:
        return {"ok": False, "error": f"Could not change the stop switch: {exc}"}
    return setup_info()


def setup_info() -> dict[str, Any]:
    """Paths and the ready-to-paste Freebuff Desktop config for this install."""
    py = APP_DIR / ".venv" / "Scripts" / "python.exe"
    if os.name == "nt" and not py.exists():
        alt = APP_DIR / "python" / "python.exe"
        py = alt if alt.exists() else py
    if os.name != "nt":
        py = Path(sys.executable)
    config = {"mcpServers": {"ped-bot": {"command": str(py), "args": [str(APP_DIR / "main.py"), "--mcp"]}}}
    safe, stop = safe_mode_on(), local_stop_on()
    return {"ok": True, "version": SERVER_VERSION, "folder": str(APP_DIR), "python": str(py),
            "config": config, "config_text": json.dumps(config, indent=2),
            "safe_mode_paused": safe, "mcp_stop_switch": stop, "actions_allowed": not (safe or stop),
            "stop_switch_file": str(stop_file()), "windows": os.name == "nt"}


# ---------------------------------------------------------------- test double (Linux tests only)

class _FakeDesktop:
    """Records calls instead of touching a real screen. Enabled only by PEDBOT_MCP_FAKE_DESKTOP=1."""

    FAILSAFE = True

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.pos = (10, 10)

    def size(self):
        return (1920, 1080)

    def position(self):
        return self.pos

    def click(self, x=None, y=None, clicks=1, button="left"):
        if x is not None:
            self.pos = (x, y)
        self.calls.append(("click", self.pos[0], self.pos[1], clicks, button))

    def moveTo(self, x, y, duration=0):
        self.pos = (int(x), int(y))
        self.calls.append(("move", int(x), int(y)))

    def mouseDown(self, button="left"):
        self.calls.append(("down", button))

    def mouseUp(self, button="left"):
        self.calls.append(("up", button))

    def write(self, text, interval=0):
        self.calls.append(("write", text))

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, *keys):
        self.calls.append(("hotkey",) + tuple(keys))

    def scroll(self, n):
        self.calls.append(("scroll", n))

    def hscroll(self, n):
        self.calls.append(("hscroll", n))


def _install_fake_desktop() -> None:
    import io as _io

    import agent_core
    from PIL import Image

    fake = _FakeDesktop()
    agent_core._desktop = lambda: fake
    agent_core.screen_size_override = (1920, 1080)

    def shot():
        buf = _io.BytesIO()
        Image.new("RGB", (1920, 1080), (30, 60, 90)).save(buf, format="PNG")
        return {"png": buf.getvalue(), "screen_width": 1920, "screen_height": 1080}

    agent_core.screenshot_override = shot
    agent_core.window_override = lambda *a, **k: None
    agent_core.window_list_override = lambda: [{"title": "Untitled - Notepad", "minimized": False, "active": True}]
    agent_core.launch_application = lambda name: {"ok": True, "message": f"Opened {name}.", "target": name}
    log("fake desktop installed (tests)")


if os.environ.get("PEDBOT_MCP_FAKE_DESKTOP") == "1":
    try:
        _install_fake_desktop()
    except Exception as _exc:  # pragma: no cover
        log(f"fake desktop failed: {_exc}")


def main() -> int:
    for s in (sys.stdin, sys.stdout, sys.stderr):
        try:
            if s is not None:
                s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        import mouse_controller  # noqa: F401  (sets per-monitor DPI awareness on Windows)
    except Exception:
        pass
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
