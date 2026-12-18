"""Pedro_Agent desktop chat app.

    python main.py --app            (opens a window / browser tab)

A small local web server (127.0.0.1 only, standard library) serves a chat
window with streaming replies, live tool activity, saved history, a Stop
button that also cuts off speech, optional spoken replies, and a Settings
page that edits rules.yaml. If pywebview is installed the chat opens in its
own desktop window; otherwise it opens in the default browser.
"""

from __future__ import annotations

import os
import sys
import json
import time
import tempfile
import re
import queue
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import bots
import groups
import chat_store
import rules

STATIC = Path(__file__).resolve().parent / "app_static"
STATIC_FILES = {
    "app.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
    "phone_layout.css": "text/css; charset=utf-8",
    "phone_layout.js": "application/javascript; charset=utf-8",
    "bot_menu.js": "application/javascript; charset=utf-8",
    "bot_menu.css": "text/css; charset=utf-8",
    "ui_guard.css": "text/css; charset=utf-8",
    "settings_page.css": "text/css; charset=utf-8",
    "settings_page.js": "application/javascript; charset=utf-8",
    "freebuff197.js": "application/javascript; charset=utf-8",
    "batch180.js": "application/javascript; charset=utf-8",
    "batch180.css": "text/css; charset=utf-8",
    "studio182.js": "application/javascript; charset=utf-8",
    "studio182.css": "text/css; charset=utf-8",
    "projbuilder196.js": "application/javascript; charset=utf-8",
    "projbuilder196.css": "text/css; charset=utf-8",
    "lab183.js": "application/javascript; charset=utf-8",
    "menu184.js": "application/javascript; charset=utf-8",
    "lab183.css": "text/css; charset=utf-8",
    "pro190.js": "application/javascript; charset=utf-8",
    "pro190.css": "text/css; charset=utf-8",
    "plan191.js": "application/javascript; charset=utf-8",
    "plan191.css": "text/css; charset=utf-8",
    "avatar3d/index.html": "text/html; charset=utf-8",
    "avatar3d/stage.js": "application/javascript; charset=utf-8",
    "avatar3d/three.module.min.js": "application/javascript; charset=utf-8",
    "avatar3d/GLTFLoader.js": "application/javascript; charset=utf-8",
    "avatar3d/BufferGeometryUtils.js": "application/javascript; charset=utf-8",
    "avatar3d/RobotExpressive.glb": "model/gltf-binary",
    "pc_layout.css": "text/css; charset=utf-8",
    "pc_layout.js": "application/javascript; charset=utf-8",
    "bubbles.css": "text/css; charset=utf-8",
    "routines_ui.js": "application/javascript; charset=utf-8",
    "tasks_ui.js": "application/javascript; charset=utf-8",
    "navtabs.js": "application/javascript; charset=utf-8",
    "lite.js": "application/javascript; charset=utf-8",
    "avatars/round.png": "image/png",
    "avatars/robot.png": "image/png",
    "avatars/cat.png": "image/png",
    "avatars/ghost.png": "image/png",
    "avatars/square.png": "image/png",
    "avatars/bunny.png": "image/png",
    "avatars/spark.png": "image/png",
    "avatars/fox.png": "image/png",
    "avatars/bear.png": "image/png",
    "avatars/owl.png": "image/png",
    "avatars/alien.png": "image/png",
    "avatars/dino.png": "image/png",
    "avatars/panda.png": "image/png",
    "avatars/frog.png": "image/png",
    "avatars/chick.png": "image/png",
    "avatars/octopus.png": "image/png",
    "avatars/star.png": "image/png",
    "reactions.js": "application/javascript; charset=utf-8",
    "markdown.js": "application/javascript; charset=utf-8",
    "avatar.js": "application/javascript; charset=utf-8",
    "avatars.css": "text/css; charset=utf-8",
    "newbot_ui.js": "application/javascript; charset=utf-8",
    "glass.css": "text/css; charset=utf-8",
    "pedbot-avatars.js": "application/javascript; charset=utf-8",
    "glass.js": "application/javascript; charset=utf-8",
    "themes.js": "application/javascript; charset=utf-8",
    "avatar_mode.js": "application/javascript; charset=utf-8",
    "handsfree.js": "application/javascript; charset=utf-8",
    "bots_ui.js": "application/javascript; charset=utf-8",
    "groups_ui.js": "application/javascript; charset=utf-8",
    "mention_pick.js": "application/javascript; charset=utf-8",
    "titlebar.js": "application/javascript; charset=utf-8",
    "phone_ui.js": "application/javascript; charset=utf-8",
    "auth.js": "application/javascript; charset=utf-8",
    "favicon.ico": "image/x-icon",
    "live_ui.js": "application/javascript; charset=utf-8",
    "connectors_ui.js": "application/javascript; charset=utf-8",
    "maintenance_ui.js": "application/javascript; charset=utf-8",
    "sw.js": "application/javascript; charset=utf-8",
    "manifest.webmanifest": "application/manifest+json",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg"}
_MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".mp4", ".webm"}
_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


def _stored_file(raw: str, suffixes: set[str]) -> Path | None:
    """A file under the agent workspace or storage folder, or None."""
    import agent_config

    try:
        target = Path(raw).expanduser().resolve()
    except (OSError, ValueError):
        return None
    if target.suffix.casefold() not in suffixes or not target.is_file():
        return None
    roots = [(Path(__file__).resolve().parent / "workspace").resolve(), agent_config.storage_dir().resolve()]
    if any(root == target.parent or root in target.parents for root in roots):
        return target
    return None


def safe_image_path(raw: str) -> Path | None:
    """Only images inside the agent workspace / storage folder are served."""
    return _stored_file(raw, _IMAGE_EXTS)


def safe_media_path(raw: str) -> Path | None:
    """Images and camera videos inside the workspace or storage folder."""
    return _stored_file(raw, _MEDIA_EXTS)


def remote_control_allowed() -> bool:
    try:
        import remote_access
        return remote_access.phone_control_on()
    except Exception:
        return bool(rules.section("remote", {"allow_control": False}).get("allow_control"))


def level_payload() -> dict[str, Any]:
    try:
        import speech_level

        return {"level": speech_level.current(), "mic": speech_level.mic()}
    except Exception:
        return {"level": None, "mic": None}


def status_payload(state: "AppState") -> dict[str, Any]:
    try:
        import remote_bridge

        telegram = remote_bridge.bridge_running()
    except Exception:
        telegram = False
    try:
        import speech_level

        level = speech_level.current()
        mic_level = speech_level.mic()
    except Exception:
        level = None
        mic_level = None
    try:
        import safe_mode

        _paused = safe_mode.paused()
    except Exception:
        _paused = False
    return {
        "paused": _paused,
        "busy": state.any_busy(),
        "listening": state.mic_lock.locked(),
        "speaking": state.is_speaking(),
        "speech_level": level if isinstance(level, (int, float)) else None,
        "mic_level": mic_level if isinstance(mic_level, (int, float)) else None,
        "telegram": telegram,
        "model": state.model,
        "active_model": str(getattr(state, "active_model", "") or ""),
        "quota_note": _quota_note(state.model),
        "speak": state.speak,
        "speak_mode": state.speak_mode,
    }


def _quota_note(selected: str) -> str:
    try:
        import extras148

        return extras148.quota_line(selected)
    except Exception:
        return ""


SPEAK_MODES = ("voice", "always", "never")
TTS_DIR = Path(tempfile.gettempdir()) / "pedro-agent-tts"
_TTS_ID = re.compile(r"^[0-9a-f]{32}$")


def default_speak_mode() -> str:
    mode = str(rules.voice_setting("speak_replies", "") or "").strip().casefold()
    if mode in SPEAK_MODES:
        return mode
    return "always" if rules.voice_setting("auto_speak", False) else "voice"


def should_speak(mode: str, from_voice: bool) -> bool:
    """voice = speak only replies to spoken messages; always; never."""
    if mode == "always":
        return True
    if mode == "never":
        return False
    return bool(from_voice)


def synth_client_audio(text: str) -> str:
    """Write the reply as an mp3 for the browser/phone. Returns the clip id."""
    agent = _agent()
    TTS_DIR.mkdir(parents=True, exist_ok=True)
    for old in TTS_DIR.glob("*.mp3"):  # keep the folder small
        try:
            if time.time() - old.stat().st_mtime > 900:
                old.unlink()
        except OSError:
            pass
    clip = uuid.uuid4().hex
    agent._synthesize_reply(text, TTS_DIR / f"{clip}.mp3", agent._neural_voice())
    return clip


def tts_file(clip: str) -> Path | None:
    if not _TTS_ID.match(clip or ""):
        return None
    path = TTS_DIR / f"{clip}.mp3"
    return path if path.is_file() else None




SETUP_KEYS = ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GROQ_API_KEY",
              "OPENROUTER_API_KEY", "CEREBRAS_API_KEY", "NVIDIA_API_KEY")


def _env_path() -> Path:
    return Path(__file__).resolve().parent / ".env"


def setup_status() -> dict:
    seen: list[str] = []
    primary = os.environ.get("GEMINI_API_KEY", "").strip()
    if primary:
        seen.append(primary)
    for part in os.environ.get("GEMINI_API_KEYS", "").split(","):
        part = part.strip()
        if part and part not in seen:
            seen.append(part)
    return {"needs_setup": not primary,
            "telegram": bool(os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()),
            "backup_model": bool(os.environ.get("GROQ_API_KEY", "").strip()),
            "gemini_keys": len(seen),
            "openrouter": bool(os.environ.get("OPENROUTER_API_KEY", "").strip()),
            "cerebras": bool(os.environ.get("CEREBRAS_API_KEY", "").strip()),
            "nvidia": bool(os.environ.get("NVIDIA_API_KEY", "").strip())}


def save_setup(data: dict) -> dict:
    """First-run setup: write the user's own keys into .env (never sent anywhere)."""
    import re as _re

    values = {k: str(data.get(k.lower()) or "").strip() for k in SETUP_KEYS}
    raw_list = str(data.get("gemini_api_keys") or "").strip()
    if raw_list:
        extra: list[str] = []
        for piece in _re.split(r"[\s,;]+", raw_list):
            piece = piece.strip()
            if not piece:
                continue
            if len(piece) > 200 or _re.search(r"[=\s\"']", piece):
                return {"ok": False, "error": "A Gemini key doesn't look right."}
            if piece not in extra:
                extra.append(piece)
        if len(extra) > 8:
            return {"ok": False, "error": "Save up to 8 extra Gemini keys."}
        values["GEMINI_API_KEYS"] = ",".join(extra)
    if not values["GEMINI_API_KEY"] and setup_status()["needs_setup"]:
        return {"ok": False, "error": "Paste your Gemini API key (free at aistudio.google.com/apikey)."}
    for k, v in values.items():
        if k == "GEMINI_API_KEYS":
            continue
        if v and (len(v) > 300 or _re.search(r"[\s\r\n=\"']", v)):
            return {"ok": False, "error": f"{k} doesn't look right."}
    path = _env_path()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for k, v in values.items():
        if not v:
            continue
        os.environ[k] = v
        for n, line in enumerate(lines):
            if line.split("=", 1)[0].strip() == k:
                lines[n] = f"{k}={v}"
                break
        else:
            lines.append(f"{k}={v}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"ok": True, **setup_status()}


def side_message(state: Any, session: str, text: str) -> dict[str, Any]:
    """1.4.15: a message sent while this chat's task runs. Saved, answered at once, and handed to the task."""
    import live_steer
    import live_sync
    if not session or not text:
        return {"ok": False, "error": "empty"}
    if not live_steer.running(session):
        return {"ok": False, "not_running": True}
    kind = live_steer.kind_of(text)
    uid = chat_store.add(session, "user", text)
    if kind == "stop":
        state.cancel_session(session)
        try:
            import stop_token
            stop_token.fire_async(state.session_cancel(session))
        except Exception:
            pass
    elif kind == "steer":
        live_steer.add(session, text)
    reply = live_steer.respond(session, text, kind)
    mid = chat_store.add(session, "assistant", reply)
    for ev in ({"event": "side", "role": "user", "id": uid, "text": text},
               {"event": "side", "role": "assistant", "id": mid, "text": reply, "kind": kind}):
        try:
            live_sync.publish(session, ev)
        except Exception:
            pass
    return {"ok": True, "side": True, "kind": kind, "reply": reply, "user_id": uid, "id": mid}


def normal_chats() -> list[str]:
    """Normal chats only. Bot and group rooms are not counted or deleted."""
    return [sid for sid in (str(r.get("session") or "") for r in chat_store.sessions())
            if sid and not sid.startswith((bots.SESSION_PREFIX, groups.SESSION_PREFIX))]


_LAST_CLEAR: dict[str, Any] = {}
UNDO_SECONDS = 15   # the window shows Undo for 10 s; a little slack for a slow phone link


def clear_chats(state, backup: bool = True) -> int:
    """Delete every normal chat. Bot and group rooms (and the bots/groups, routines, settings) stay.

    1.4.15: chat_history.db is first copied to storage/backups/chat_history-<time>.db, so Undo can put them back.
    """
    gone = normal_chats()
    if backup and gone:
        dest = chat_store.backup_db()
        _LAST_CLEAR.clear()
        _LAST_CLEAR.update({"backup": dest, "sessions": list(gone), "at": time.time()})
    for sid in gone:
        chat_store.delete_session(sid)
        state.histories.pop(sid, None)
    return len(gone)


def undo_clear_chats() -> dict[str, Any]:
    info = dict(_LAST_CLEAR)
    if not info or time.time() - float(info.get("at") or 0) > UNDO_SECONDS:
        return {"ok": False, "error": "Undo has expired. The backup file is still in storage/backups."}
    _LAST_CLEAR.clear()
    n = chat_store.restore_sessions(info["backup"], info["sessions"])
    return {"ok": True, "restored": n}

def _ui_settings_path():
    import agent_config

    return agent_config.storage_dir() / "ui_settings.json"


def _saved_model() -> str:
    try:
        return str(json.loads(_ui_settings_path().read_text(encoding="utf-8")).get("model") or "")
    except Exception:
        return ""


VOICE_STYLES = {
    "andrew": "en-US-AndrewNeural",
    "brian": "en-US-BrianNeural",
    "guy": "en-US-GuyNeural",
    "jenny": "en-US-JennyNeural",
    "aria": "en-US-AriaNeural",
}


def _ui_load() -> dict:
    try:
        data = json.loads(_ui_settings_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _ui_save(data: dict) -> None:
    try:
        path = _ui_settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass


def _save_model(model: str) -> None:
    data = _ui_load()
    data["model"] = model
    _ui_save(data)


def current_voice_style() -> str:
    saved = str(_ui_load().get("voice_style") or "").strip().casefold()
    if saved in VOICE_STYLES:
        return saved
    env = os.environ.get("EDGE_TTS_VOICE", "").strip()
    for key, name in VOICE_STYLES.items():
        if name == env:
            return key
    return "andrew"


def apply_voice_style(key: str) -> str:
    """Save one allowlisted neural voice. An unknown name changes nothing."""
    name = str(key or "").strip().casefold()
    if name not in VOICE_STYLES:
        return ""
    os.environ["EDGE_TTS_VOICE"] = VOICE_STYLES[name]
    data = _ui_load()
    data["voice_style"] = name
    _ui_save(data)
    return name


def apply_saved_voice() -> None:
    saved = str(_ui_load().get("voice_style") or "").strip().casefold()
    if saved in VOICE_STYLES:
        os.environ["EDGE_TTS_VOICE"] = VOICE_STYLES[saved]

class AppState:
    @property
    def speak(self) -> bool:
        return self.speak_mode == "always"

    @speak.setter
    def speak(self, value: bool) -> None:
        self.speak_mode = "always" if value else "voice"

    def __init__(self, model: str) -> None:
        self.model = _saved_model() or model
        self.histories: dict[str, list[Any]] = {}
        self.cancel = threading.Event()
        self.busy = threading.Lock()
        self._session_guard = threading.Lock()
        self._session_locks: dict[str, threading.Lock] = {}
        self._session_cancels: dict[str, threading.Event] = {}
        self._session_pipes: dict[str, Any] = {}
        self.speak_mode = default_speak_mode()
        self.pipeline: Any = None
        self.pipeline_factory: Any = None  # tests inject a fake speech pipeline
        self.mic_lock = threading.Lock()
        self.wake_on = False

    def history_for(self, session: str) -> list[Any]:
        if session not in self.histories:
            self.histories[session] = _rebuild_history(session)
        return self.histories[session]

    def session_lock(self, session: str) -> threading.Lock:
        with self._session_guard:
            lock = self._session_locks.get(session)
            if lock is None:
                lock = threading.Lock()
                self._session_locks[session] = lock
            return lock

    def session_cancel(self, session: str) -> threading.Event:
        with self._session_guard:
            ev = self._session_cancels.get(session)
            if ev is None:
                ev = threading.Event()
                self._session_cancels[session] = ev
            return ev

    def any_busy(self) -> bool:
        with self._session_guard:
            return any(lock.locked() for lock in self._session_locks.values())

    def is_speaking(self) -> bool:
        with self._session_guard:
            for sess, pipe in self._session_pipes.items():
                lock = self._session_locks.get(sess)
                if pipe is not None and (lock is None or not lock.locked()):
                    return True
        return False

    def remember_pipe(self, session: str, pipe: Any) -> None:
        with self._session_guard:
            if pipe is None:
                self._session_pipes.pop(session, None)
            else:
                self._session_pipes[session] = pipe

    def cancel_session(self, session: str) -> None:
        self.session_cancel(session).set()
        with self._session_guard:
            pipe = self._session_pipes.get(session)
        if pipe is not None:
            try:
                pipe.abort()
            except Exception:
                pass

    def cancel_all(self) -> None:
        self.cancel.set()
        with self._session_guard:
            events = list(self._session_cancels.values())
            pipes = list(self._session_pipes.values())
        for ev in events:
            ev.set()
        for pipe in pipes:
            try:
                pipe.abort()
            except Exception:
                pass


def _clip_saved_line(text: str) -> str:
    flat = " ".join(str(text or "").split())
    if not flat:
        return ""
    try:
        import agent_core

        if agent_core._memory_is_secret(flat):
            return "[hidden]"
    except Exception:
        pass
    return flat[:160]


def _rebuild_history(session: str) -> list[Any]:
    """Restore the model context from saved text after a restart.

    A bot chat keeps the last 80 turns, plus up to 30 older lines in one note.
    Other chats stay at the last 40 turns.
    """
    try:
        from google.genai import types
    except ImportError:
        return []
    bot_chat = str(session or "").startswith("bot-")
    rows = chat_store.history(session, limit=200 if bot_chat else 120)   # 1.6.0: longer memory
    earlier: list[dict[str, Any]] = []
    recent = rows
    if bot_chat and len(rows) > 140:
        earlier, recent = rows[:-140][-60:], rows[-140:]
    out: list[Any] = []
    if earlier:
        lines = []
        for row in earlier:
            who = "User" if row.get("role") == "user" else "You"
            shown = _clip_saved_line(str(row.get("text") or ""))
            if shown:
                lines.append(f"{who}: {shown}")
        if lines:
            note = "Earlier turns you still remember:\n" + "\n".join(lines)
            out.append(types.Content(role="user", parts=[types.Part.from_text(text=note)]))
    for row in recent:
        role = "user" if row["role"] == "user" else "model"
        out.append(types.Content(role=role, parts=[types.Part.from_text(text=row["text"])]))
    return out


def _agent() -> Any:
    import agent_core

    return agent_core


def _new_pipeline(state: AppState) -> Any:
    factory = state.pipeline_factory or _agent()._SpeechPipeline
    return factory()


SPEECH_FINISH_TIMEOUT = 120.0  # no playback progress for this long means the device is stuck
SPEECH_MAX_SECONDS = 20 * 60  # a reply that keeps playing is not cut before this


def speech_deadline(now: float, deadline: float, cursor: int, last: int | None) -> tuple[float, int]:
    """Extend the deadline while the voice is still moving forward."""
    if last is None or cursor != last:
        return now + SPEECH_FINISH_TIMEOUT, cursor
    return deadline, last if last is not None else cursor


def _wait_for_speech(worker: threading.Thread, pipeline: Any) -> str:
    """Wait until playback ends. A moving voice is not stopped for being long."""
    import speech_level

    started = time.monotonic()
    deadline = started + SPEECH_FINISH_TIMEOUT
    last: int | None = speech_level.cursor()
    while worker.is_alive():
        now = time.monotonic()
        if now - started > SPEECH_MAX_SECONDS or now >= deadline:
            try:
                pipeline.abort()
            except Exception:
                pass
            return "timeout"
        worker.join(min(0.2, max(0.01, deadline - now)))
        if not worker.is_alive():
            return "done"
        deadline, last = speech_deadline(time.monotonic(), deadline, speech_level.cursor(), last)
    return "done"


def _finish_speech(state: AppState, pipeline: Any, reply: str, spoke_any: bool, emit: Any) -> None:
    """Play what is left, then ALWAYS emit speech_end (ok, error, skipped, stuck)."""
    status, detail = "ok", ""
    try:
        if state.cancel.is_set():
            status = "stopped"
            pipeline.abort()
            return
        if reply and not spoke_any:
            pipeline.submit(reply)  # non-streamed answer: speak it whole
        box: dict[str, Any] = {}

        def run() -> None:
            try:
                box["result"] = pipeline.finish() or {}
            except BaseException as exc:  # noqa: BLE001
                box["error"] = exc

        worker = threading.Thread(target=run, name="speech-finish", daemon=True)
        worker.start()
        if _wait_for_speech(worker, pipeline) == "timeout":
            status, detail = "timeout", "Speech playback did not finish; stopped it."
            return
        if "error" in box:
            status, detail = "error", f"Voice: {box['error']}"
            return
        result = box.get("result") or {}
        if result.get("interrupted") and result.get("transcript"):
            status = "barge"
            emit({"event": "barge", "text": str(result["transcript"])})
        elif not result.get("ok", True):
            status, detail = "error", "Voice: " + str(result.get("error"))
    except Exception as exc:
        status, detail = "error", f"Voice: {exc}"
    finally:
        if detail:
            emit({"event": "error", "text": detail})
        emit({"event": "speech_end", "status": status})


def state_hidden() -> bool:
    """True while the window is closed to the tray (updates also go to notifications)."""
    try:
        import win_chrome

        return bool(getattr(win_chrome, "HIDDEN", False))
    except Exception:
        return False



def _user_or_none(sa: Any, handler: Any) -> Any:
    try:
        return sa.user_from_request(handler)
    except sa.AuthUnavailable:
        return None


BUSY_WAITS = (3, 8, 15)   # 1.9.3: seconds between whole-turn retries when Gemini says 503 / busy


def _is_busy_reply(reply: Any) -> bool:
    low = str(reply or "").lower()
    return low.startswith("gemini is busy right now") or low.startswith("all gemini models are busy")


def _is_busy_error(exc: BaseException) -> bool:
    low = str(exc).lower()
    return any(k in low for k in ("503", "unavailable", "high demand", "overloaded", "gemini is busy"))


def _retry_busy(run: Any, history: list, emit: Any, cancel: Any, speech_buf: Any = None) -> str:
    """1.9.3: retry the whole turn with backoff before showing a busy error. Partial text from a failed
    attempt is cleared in the window (reset_text), so it never shows 'PONG' and then 'busy'."""
    mark = len(history)
    attempt = 0
    while True:
        try:
            reply = run()
            if not _is_busy_reply(reply) or attempt >= len(BUSY_WAITS):
                return reply
        except RuntimeError as exc:
            if not _is_busy_error(exc) or attempt >= len(BUSY_WAITS):
                raise
        wait = BUSY_WAITS[attempt]; attempt += 1
        del history[mark:]   # drop the failed attempt so the retry does not see the question twice
        if speech_buf is not None:
            try:
                speech_buf.flush()
            except Exception:
                pass
        emit({"event": "reset_text"})
        emit({"event": "step", "label": f"Gemini is busy. Trying again in {wait} s ({attempt}/{len(BUSY_WAITS)})…", "name": ""})
        if cancel is not None and cancel.wait(wait):
            return ""


def stream_turn(state: AppState, session: str, text: str, emit: Any, speak: bool | None = None,
                from_voice: bool = False, client_audio: bool = False, files: list[str] | None = None,
                origin: str = "") -> str:
    """Run one turn and push events through emit(dict). Returns the reply.

    With speech on, each streamed sentence is synthesized and played while
    the rest is still arriving (the console voice pipeline). Talking over it
    (barge-in) or Stop cuts it off; a barge-in transcript is sent back as a
    "barge" event so the window can submit it as the next message.
    Every turn ends with a "speech_end" event, even when speech is off or
    failed, so hands-free mode always knows when to listen again.
    """
    agent = _agent()
    try:   # 1.6.9: the reply is spoken in this bot's Gemini voice with a tone that fits
        import gemini_tts
        gemini_tts.set_context(bots.bot_for_session(session), text)
    except Exception:
        pass
    if from_voice or client_audio:
        try:
            agent.prewarm_voice()
        except Exception:
            pass
    import step_labels, team_agent
    wrote: list[str] = []
    raw_emit = emit

    import progress_notes
    import background as _bg
    import bg_progress
    bg_progress.SESSION.set(session)     # 1.5.2: background jobs started in this turn report back here

    def _post_update(kind: str, note: str) -> None:
        try:
            mid = chat_store.add(session, "assistant", note)
        except Exception:
            mid = 0
        ev = {"event": "update", "kind": kind, "text": note, "id": mid}
        try:
            import live_sync

            live_sync.publish(session, ev)       # every window and the phone, not just this one
        except Exception:
            pass
        raw_emit(ev)
        if kind in {"opening", "blocker", "final"} or state_hidden():
            _bg.notify("Ped Bot", note)

    narrator = progress_notes.Narrator(text, _post_update)
    task_id = _bg.task_started(session, text, files) if not text.startswith("[Resumed") else ""

    def watch(ev: dict) -> None:
        try:
            narrator.feed(ev)
        except Exception:
            pass
        if ev.get("event") == "model_switch":
            shown = str(ev.get("model") or "")
            state.active_model = shown.split(":", 1)[-1] if shown.startswith("backup:") else shown
        if ev.get("event") == "tool_end" and ev.get("ok") and ev.get("path"):
            wrote.append(str(ev["path"]))
        try:
            import live_sync

            live_sync.publish(session, ev, origin=origin)
        except Exception:
            pass
        raw_emit(ev)

    emit = step_labels.wrap_emit(watch)
    import live_steer
    _labelled = emit

    def emit(ev: dict) -> None:   # 1.4.15: keep the live state for mid-task messages
        live_steer.note(session, ev)
        _labelled(ev)
    import confirm_action as _confirm
    chat_token = _confirm.bind_chat(session)
    import desktop_share
    desk_token = desktop_share.bind(session)
    team_agent.bind_live_emit(emit)
    agent.bind_turn_view(emit, [])
    emit({"event": "step", "label": "Thinking…", "name": ""})
    import bot_mind
    bot_mind.hear(text)
    say_token = bot_mind.bind_announce(lambda label: emit({"event": "step", "label": label[:180], "name": "mind"}))
    cancel = state.session_cancel(session)
    cancel.clear()
    state.cancel = cancel
    live_steer.begin(session, text)
    turn_t0 = time.time()
    turn_failed = {"yes": False}
    pipeline = None
    reply = ""
    spoke = {"any": False}
    try:
        import polls
        import confirm_action as _ca
        polls.begin_turn()
        waiting_before = (_ca.pending() or {}).get("label")
        import attachments
        files = [f for f in (files or []) if attachments.get(f)][:10]
        user_id = chat_store.add(session, "user", attachments.message_with_marker(text, files))
        emit({"event": "saved", "role": "user", "id": user_id, "ts": chat_store.message_time(user_id)})
        turn_parts: list = []
        if files:   # pictures/PDFs go to the model as parts; other files as their text
            text, turn_parts = attachments.build_turn(text, files)
            emit({"event": "step", "label": f"Reading {len(files)} attachment(s)", "name": ""})

        def save_reply(sess: str, role: str, said: str) -> int:   # store + tell the window the id and reactions
            if role == "assistant" and "[[card:" not in said:
                import reply_clean

                guarded = reply_clean.guard_loop(sess, said)
                if guarded != said:
                    emit({"event": "step", "label": "Stopped a repeating answer.", "name": "reason"})
                    said = guarded
            mid = chat_store.add(sess, role, said)
            if wrote:
                chat_store.remember_writes(mid, wrote)
                emit({"event": "writes", "id": mid, "paths": list(wrote)})
                wrote.clear()
            emit({"event": "saved", "role": role, "id": mid, "ts": chat_store.message_time(mid)})
            emit({"event": "reactions", "id": user_id,
                  "reactions": chat_store.reactions_for([user_id]).get(user_id, [])})
            return mid

        history = state.history_for(session)
        want = should_speak(state.speak_mode, from_voice) if speak is None else bool(speak)
        # PC window: play on the PC speakers. Phone/remote: send an mp3 to the client.
        pipeline = _new_pipeline(state) if (want and not client_audio) else None
        state.pipeline = pipeline
        state.remember_pipe(session, pipeline)

        speech_buf = agent._SentenceBuffer()

        def to_voice(pieces: list) -> None:
            for piece in pieces:
                if pipeline is not None and not cancel.is_set():
                    spoke["any"] = True
                    try:
                        pipeline.submit(piece)
                    except Exception as exc:
                        emit({"event": "error", "text": f"Voice: {exc}"})

        def on_text(chunk: str) -> None:   # 1.4.15: raw token deltas straight to the window
            emit({"event": "token", "text": chunk, "raw": True})
            if pipeline is not None:
                to_voice(speech_buf.push(chunk))
                if chunk.rstrip().endswith((".", "!", "?")):   # a whole sentence: speak it now
                    to_voice(speech_buf.flush())

        on_text.raw_tokens = True  # type: ignore[attr-defined]

        if pipeline is not None:
            _pause_wake()
        with state.session_lock(session):
            try:
                agent.bind_turn_view(emit, turn_parts)
            except Exception:
                pass
            try:
                bot = bots.bot_for_session(session)
                group = groups.group_for_session(session)
                import confirm_action
                waiting = confirm_action.pending()
                import stop_token
                stop_token.bind(cancel)   # 1.4.15: a quick-yes command is stoppable too
                agent._turn_local.cancel_event = cancel
                quick = confirm_action.answer_pending(text, agent.invoke_tool)   # one yes runs it once
                if quick is not None and waiting and waiting.get("name") == "place_order" and quick.startswith("Cancelled"):
                    import order_flow
                    order_flow.deny_order(str((waiting.get("arguments") or {}).get("order_id") or ""))
                    quick = "Order cancelled. Nothing was placed (the cart is left as it is)."

                if quick is not None:
                    reply = quick
                    if group is not None:
                        emit({"event": "speaker", **groups.display(groups.MAIN)})
                        emit({"event": "done", "text": reply, "speaker": groups.MAIN})
                        save_reply(session, "assistant", f"[[@{groups.MAIN}]] {reply}")
                elif group is not None:
                    def group_emit(e: dict) -> None:   # speak each member's finished reply in turn
                        emit(e)
                        if pipeline is not None and e.get("event") == "done" and e.get("text") and not cancel.is_set():
                            spoke["any"] = True
                            try:
                                pipeline.submit(str(e["text"]))
                            except Exception as exc:
                                emit({"event": "error", "text": f"Voice: {exc}"})

                    with confirm_action.user_turn(text):
                        said = groups.run_group(group, text, history, group_emit, model=state.model,
                                                store=save_reply, react=lambda sess, e, who: (
                                                    chat_store.react_last_user(sess, e, who),
                                                    emit({"event": "reactions", "id": user_id,
                                                          "reactions": chat_store.reactions_for([user_id]).get(user_id, [])})),
                                                cancel_event=cancel, on_event=group_emit)
                    reply = said[-1][1] if said else ""
                elif bot is not None:
                    with confirm_action.user_turn(text):
                        reply = _retry_busy(lambda: bots.run_bot(
                            bot, text, history, model=state.model,
                            cancel_event=cancel, on_text=on_text, on_event=emit,
                        ), history, emit, cancel, speech_buf)
                else:
                    reply = _retry_busy(lambda: agent.run_agent(
                        text, history, state.model,
                        cancel_event=cancel, on_text=on_text, on_event=emit,
                        voice=bool(from_voice or pipeline is not None or client_audio),
                    ) or "", history, emit, cancel, speech_buf)
                if pipeline is not None and quick is None and group is None:
                    to_voice(speech_buf.flush())
            except Exception as exc:  # RuntimeError for quota, key, network
                print(f"[turn] {type(exc).__name__}: {agent._scrub(str(exc))[:300]}", flush=True)
                if not isinstance(exc, RuntimeError):
                    try:
                        import crash_reports
                        crash_reports.record(exc, where="chat turn")
                    except Exception:
                        pass
                emit({"event": "error", "text": agent.friendly_model_error(agent._scrub(str(exc)))})
                reply = ""
                turn_failed["yes"] = True
        spoken_reply = reply   # 1.4.17: the voice keeps its [laughs]; the written reply drops stage directions
        try:
            import emotion
            reply = emotion.strip_stage(reply) if reply else reply
        except Exception:
            pass
        try:
            import checkins
            if not cancel.is_set():
                checkins.task_finished(session, text, reply, time.time() - turn_t0, failed=turn_failed["yes"])
        except Exception:
            pass
        if reply and not session.startswith(groups.SESSION_PREFIX):
            save_reply(session, "assistant", reply)
            reply = chat_store.extract_reactions(reply)[0]
        _post_cards(session, emit, waiting_before)
        emit({"event": "group_done"} if session.startswith(groups.SESSION_PREFIX) else {"event": "done", "text": reply})
        try:
            narrator.finish(reply, cancelled=cancel.is_set())
        except Exception:
            pass
        if task_id:
            _bg.task_finished(task_id)
        if pipeline is not None:
            _finish_speech(state, pipeline, spoken_reply, spoke["any"], emit)
        elif want and client_audio and reply and not cancel.is_set():
            try:
                emit({"event": "step", "label": "Getting my voice ready…", "name": ""})
                clip = synth_client_audio(spoken_reply)
                import gemini_tts
                emit({"event": "audio", "url": f"/api/tts?id={clip}", "note": gemini_tts.last_note})
                emit({"event": "speech_end", "status": "client"})
            except Exception as exc:
                emit({"event": "error", "text": f"Voice: {agent._scrub(str(exc))}"})
                emit({"event": "speech_end", "status": "error"})
        else:
            emit({"event": "speech_end", "status": "skipped"})
        return reply
    except Exception as exc:
        try:
            if task_id:
                import background as _bg2
                _bg2.task_finished(task_id)
        except Exception:
            pass
        try:
            import crash_reports
            crash_reports.record(exc, "chat turn")
        except Exception:
            pass
        emit({"event": "error", "text": f"Turn failed: {exc}"})
        emit({"event": "speech_end", "status": "error"})
        return reply
    finally:
        try:
            import team_agent
            team_agent.clear_live_emit()
            agent.clear_turn_view()
            _confirm.unbind_chat(chat_token)
            desktop_share.unbind(desk_token)
            bot_mind.unbind_announce(say_token)
        except Exception:
            pass
        live_steer.end(session)
        state.remember_pipe(session, None)
        if state.pipeline is pipeline:
            state.pipeline = None
        if pipeline is not None:
            _resume_wake()


def _post_cards(session: str, emit: Any, waiting_before: str | None) -> None:
    """1.4.10: question cards from ask_user, and an Approve/Deny card for a new waiting action."""
    try:
        import confirm_action
        import polls
        cards = polls.take_turn_cards()
        p = confirm_action.pending()
        if p is None:
            polls.expire_open_approvals()
        elif p.get("label") != waiting_before:
            order = None
            if p.get("name") == "place_order":
                import order_flow
                order = order_flow.pending_card()
            cards.append(polls.approval_card(str(p.get("label") or p.get("name")), str(p.get("name")), order))
        for c in cards:
            mid = chat_store.add(session, "assistant", f"[[card:{c['id']}]]")
            emit({"event": "card", "id": mid, "card": polls.view(c["id"], confirm_action.pending())})
    except Exception as exc:
        emit({"event": "error", "text": f"Card: {exc}"})


def _pause_wake() -> None:
    try:
        import wake_word

        wake_word.pause_wake_listener()
    except Exception:
        pass


def _resume_wake() -> None:
    try:
        import wake_word

        wake_word.resume_wake_listener()
    except Exception:
        pass


_SILENCE_MARKERS = ("no speech", "timed out")


def listen_once(state: AppState, timeout: float = 8.0) -> dict[str, Any]:
    """Record one phrase with the same local recogniser as console voice mode.

    Returns {"ok", "text", "error", "kind"}. kind is "speech", "silence"
    (nothing heard: hands-free just listens again) or "error" (shown in the
    window). The mic lock and the wake-listener pause are released on every
    path.
    """
    agent = _agent()
    try:   # 1.4.18: open the connections for speech-to-text, the reply and the voice while he is still talking
        agent.prewarm_voice()
    except Exception:
        pass
    if not state.mic_lock.acquire(timeout=3):
        return {"ok": False, "text": "", "error": "The microphone is busy.", "kind": "busy"}
    heard: Any = None
    try:
        _pause_wake()
        try:
            heard = agent.listen_to_microphone(timeout=timeout, phrase_time_limit=None, announce=False)
        except Exception as exc:
            heard = {"ok": False, "error": f"Microphone error: {exc}"}
    finally:
        _resume_wake()
        state.mic_lock.release()
    if not isinstance(heard, dict):
        return {"ok": False, "text": "", "error": "", "kind": "silence"}
    text = str(heard.get("text") or "").strip()
    if heard.get("ok") and text:
        return {"ok": True, "text": text, "error": "", "kind": "speech"}
    error = str(heard.get("error") or "")
    if not error or any(m in error.casefold() for m in _SILENCE_MARKERS):
        return {"ok": False, "text": "", "error": error, "kind": "silence"}
    return {"ok": False, "text": "", "error": error, "kind": "error"}


_GZ: dict[int, tuple[bytes, bytes]] = {}


def _gzip_cached(body: bytes) -> bytes:
    import gzip, hashlib
    key = hash(body)
    hit = _GZ.get(key)
    if hit and hit[0] == hashlib.sha1(body).digest():
        return hit[1]
    out = gzip.compress(body, compresslevel=6, mtime=0)
    if len(body) > 8000:   # static files repeat; small JSON answers do not
        if len(_GZ) > 64:
            _GZ.clear()
        _GZ[key] = (hashlib.sha1(body).digest(), out)
    return out


def make_handler(state: AppState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:  # quiet console
            return

        def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
            gz = (len(body) > 1400 and ("javascript" in kind or "css" in kind or "html" in kind or "json" in kind)
                  and "gzip" in (self.headers.get("Accept-Encoding") or ""))
            if gz:   # 1.4.18: about 4x less to send to the phone over the tunnel
                body = _gzip_cached(body)
            self.send_response(code)
            self.send_header("Content-Type", kind)
            if gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_saved(self, body: bytes, kind: str, name: str, download: bool) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "private, max-age=3600")
            if download:
                from urllib.parse import quote
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Any, kind: str, download: bool) -> None:
            """1.6.6: stream big photos/videos in 256 KB chunks (no whole-file read), with byte ranges for video seeking."""
            size = path.stat().st_size
            start, end = 0, size - 1
            rng = self.headers.get("Range", "")
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip()) if rng else None
            if m and size:
                a, b = m.group(1), m.group(2)
                if a:
                    start = int(a); end = min(size - 1, int(b)) if b else size - 1
                elif b:
                    start = max(0, size - int(b))
                if start > end or start >= size:
                    self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
                self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "private, max-age=3600")
            if download:
                from urllib.parse import quote
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(path.name))
            self.end_headers()
            left = end - start + 1
            with open(path, "rb") as fh:
                fh.seek(start)
                while left > 0:
                    chunk = fh.read(min(262144, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionError, OSError):
                        return
                    left -= len(chunk)

        def _json(self, data: Any, code: int = 200) -> None:
            self._send(code, json.dumps(data, default=str).encode("utf-8"))

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                return json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return {}

        def _same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            return origin is None or urlparse(origin).netloc == host

        remote = False

        def _gate(self) -> bool:
            """Local app: only for this PC. Blocks other Host names (DNS
            rebinding, or a tunnel pointed at this port by mistake)."""
            host = self.headers.get("Host", "").rsplit(":", 1)[0].casefold()
            if host in LOCAL_HOSTS:
                return True
            self._send(403, b'{"error":"local only - use the remote port"}')
            return False

        def _auth_ok(self, admin: bool = False) -> bool:
            """Supabase JWT on the local window and on the phone remote.

            1.5.10: remote cookie sessions (token/PIN login) stay valid even when
            Supabase is configured. Local PC can use a single-user bypass until
            Supabase is fully set up (H6).
            """
            import supabase_auth

            if not supabase_auth.configured():
                if self.remote:
                    return True
                # H6: allow the local desktop while auth is still being set up.
                if supabase_auth.local_bypass_allowed():
                    self.auth_user = {"id": "local", "email": "", "role": "admin", "is_admin": True, "bypass": True}
                    return True
                self._json({
                    "ok": False,
                    "code": "auth_not_configured",
                    "error": "Sign-in is not set up yet. Add SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY to .env, then restart Ped Bot. Or set PEDBOT_LOCAL_BYPASS=1 for single-user mode on this PC.",
                    "missing": supabase_auth.missing_env(),
                }, 503)
                return False
            # C2: phone already passed RemoteHandler._gate with a valid cookie.
            if self.remote:
                try:
                    import remote_access
                    if remote_access.session_valid(self.headers.get("Cookie", "")):
                        if not getattr(self, "auth_user", None):
                            self.auth_user = {"id": "remote-cookie", "email": "", "role": "user", "is_admin": False, "cookie": True}
                        if admin and not supabase_auth.is_admin(getattr(self, "auth_user", None)):
                            # Cookie sessions are never admin.
                            self._json({"ok": False, "error": "Admin only.", "code": "admin_required"}, 403)
                            return False
                        return True
                except Exception as exc:
                    print(f"[auth] remote cookie check failed: {exc}", flush=True)
            try:
                user = supabase_auth.user_from_request(self)
            except supabase_auth.AuthUnavailable:
                # 1.9.4: slow / offline network is NOT "signed out". The window keeps the session and retries.
                self._json({"ok": False, "code": "auth_unreachable", "retry": True,
                            "error": "Slow connection. Can't reach the sign-in server right now, retrying…"}, 503)
                return False
            if not user:
                # 403 on the phone so an older APK does not treat this as "reconnect".
                self._json(
                    {"ok": False, "error": "Please sign in.", "code": "auth_required"},
                    403 if self.remote else 401,
                )
                return False
            if admin and not supabase_auth.is_admin(user):
                self._json({"ok": False, "error": "Admin only.", "code": "admin_required"}, 403)
                return False
            self.auth_user = user
            return True

        def _live_get(self, url: Any, query: dict[str, list[str]]) -> bool:
            import live_pc

            if url.path == "/live/frame.jpg":
                blob = live_pc.frame()
                if blob:
                    self._send(200, blob, "image/jpeg")
                else:
                    self._send(503, b'{"error":"no screen capture"}')
            elif url.path == "/live/stream.mjpg":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                live_pc.mjpeg(lambda b: (self.wfile.write(b), self.wfile.flush()),
                              query.get("fps", [""])[0] or live_pc.settings()["default_fps"])
            elif url.path == "/live/activity":
                try:
                    after = int(query.get("after", ["0"])[0])
                except ValueError:
                    after = 0
                self._json({"items": live_pc.activity(after), "busy": state.any_busy(),
                            "now": live_pc.busy_text(), "remote": self.remote,
                            "local": not self.remote,
                            "control": remote_control_allowed()})
            else:
                return False
            return True

        def do_GET(self) -> None:
            if not self._gate():
                return
            url = urlparse(self.path)
            query = parse_qs(url.query)
            path = url.path
            public_get = (
                path in {"/", "/index.html", "/api/auth/config", "/api/status"}
                or path.lstrip("/") in STATIC_FILES
            )
            if not public_get and (path.startswith("/api/") or path.startswith("/live/")):
                if not self._auth_ok(admin=path == "/api/admin/users"):
                    return
            if url.path.startswith("/live/") and self._live_get(url, query):
                return
            if url.path == "/api/live":
                self._live_feed(query)
                return
            if url.path in {"/", "/index.html"}:
                self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path.lstrip("/") in STATIC_FILES:
                name = url.path.lstrip("/")
                self._send(200, (STATIC / name).read_bytes(), STATIC_FILES[name])
            elif url.path.startswith("/studio/app/"):   # 1.8.2 photo-to-app previews
                import studio182
                f = studio182.app_file(url.path.rsplit("/", 1)[-1])
                if f:
                    self._send(200, f.read_bytes(), "text/html; charset=utf-8")
                else:
                    self._send(404, b"not found", "text/plain")
            elif url.path.startswith("/builds/"):   # 1.9.3 App factory: open the built app
                import studio182, mimetypes
                parts = url.path.split("/", 3)
                f = studio182.build_file(parts[2] if len(parts) > 2 else "", parts[3] if len(parts) > 3 else "index.html")
                if f:
                    self._send(200, f.read_bytes(), (mimetypes.guess_type(f.name)[0] or "application/octet-stream") + ("; charset=utf-8" if f.suffix in (".html", ".js", ".css", ".json") else ""))
                else:
                    self._send(404, b"not found", "text/plain")
            elif url.path.startswith("/avatar3d/") and _avatar_file(url.path):   # 1.8.1 avatar engine + models
                f, mime = _avatar_file(url.path)
                self._send(200, f.read_bytes(), mime)
            elif url.path == "/api/auth/config":
                import supabase_auth
                origin = self.headers.get("Origin") or self.headers.get("Referer")
                if origin and "://" in origin:
                    # Keep scheme://host[:port] only.
                    from urllib.parse import urlparse as _up
                    parts = _up(origin)
                    origin = f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else None
                else:
                    origin = None
                self._json(supabase_auth.public_config(origin))
            elif url.path == "/api/auth/me":
                import supabase_auth
                try:
                    user = getattr(self, "auth_user", None) or supabase_auth.user_from_request(self)
                except supabase_auth.AuthUnavailable:
                    self._json({"ok": False, "code": "auth_unreachable", "retry": True,
                                "error": "Slow connection, retrying…"}, 503)
                    return
                self.auth_user = user
                supabase_auth.touch_login(user)
                self._json(supabase_auth.public_user(user))
            elif url.path == "/api/admin/users":
                import supabase_auth
                self._json(supabase_auth.list_profiles())
            elif url.path == "/api/level":
                self._json(level_payload())
            elif url.path == "/api/setup":
                self._json(setup_status())
            elif url.path == "/api/phone":
                import remote_access
                self._json(remote_access.phone_status() if not self.remote else {"error": "PC only"}, 200 if not self.remote else 403)
            elif url.path == "/api/groups":
                self._json({"groups": groups.list_groups(), "main": groups.display(groups.MAIN)})
            elif url.path == "/api/pending":  # phone/PC Approve-Deny bar for a waiting send/delete
                import confirm_action
                p = confirm_action.pending()
                card = None
                if p and p.get("name") == "place_order":
                    import order_flow
                    card = order_flow.pending_card()
                if not p:   # 1.4.19: the bar is global; show the request of any chat, with its id and chat
                    rows = confirm_action.all_pending()
                    p = rows[0] if rows else None
                    if p and p.get("name") == "place_order":
                        import order_flow
                        card = order_flow.pending_card()
                self._json({"pending": {"label": str((p or {}).get("label") or ""), "order": card,
                                        "id": str((p or {}).get("id") or ""), "session": str((p or {}).get("bucket") or "")}
                            if p else None})
            elif url.path == "/api/checklist":
                import extras149
                self._json(extras149.setup_checklist())
            elif url.path == "/api/background":
                import background
                self._json(background.settings())
            elif url.path == "/api/shorts":
                import quiet_brain_shorts
                self._json(quiet_brain_shorts.settings())
            elif url.path == "/api/theme":
                import themes
                self._json(themes.get())
            elif url.path == "/api/plan":   # 1.9.1 Ped Bot Pro status (no secrets)
                import plan191
                self._json({"ok": True, **plan191.status(), "config": plan191.config()})
            elif url.path == "/api/update":
                import updater
                self._json(updater.last() or {"current": updater.VERSION, "update_available": False})
            elif url.path == "/api/freebuff_mcp":   # 1.9.7 Freebuff MCP bridge setup card
                import pedbot_mcp
                self._json(pedbot_mcp.setup_info())
            elif url.path == "/api/connections":
                import google_connections
                self._json(google_connections.status())
            elif url.path == "/api/crashes":
                import crash_reports
                name = query.get("name", [""])[0]
                self._json({"text": crash_reports.read(name)} if name else {"reports": crash_reports.listing(),
                                                                             "folder": str(crash_reports.folder())})
            elif url.path == "/api/status":
                self._json(status_payload(state))
            elif url.path in {"/api/health", "/api/search", "/api/usage", "/api/sidebar"}:
                import fusion_api
                if url.path == "/api/health":
                    self._json(fusion_api.health(status_payload(state)))
                elif url.path == "/api/search":
                    self._json(fusion_api.search(query.get("q", [""])[0]))
                elif url.path == "/api/usage":
                    self._json(fusion_api.usage(status_payload(state)))
                else:
                    self._json(fusion_api.get_sidebar())
            elif url.path == "/api/image":
                found = safe_image_path(query.get("path", [""])[0])
                if found is None:
                    self._send(404, b"{}")
                else:
                    kind = "image/png" if found.suffix.casefold() == ".png" else "image/jpeg"
                    self._send_file(found, kind, query.get("download", ["0"])[0] == "1")
            elif url.path == "/api/media":
                found = safe_media_path(query.get("path", [""])[0])
                if found is None:
                    self._send(404, b"{}")
                else:
                    kind = _MEDIA_TYPES.get(found.suffix.casefold(), "application/octet-stream")
                    self._send_file(found, kind, query.get("download", ["0"])[0] == "1")
            elif url.path == "/api/memory":   # 1.6.6: Ped Bot's lasting facts
                self._json({"ok": True, "memories": _agent().list_memories()})
            elif url.path == "/api/bots":
                self._json({"bots": bots.list_bots(), "tools": sorted(_agent().TOOLS)})
            elif url.path == "/api/bot_home":
                import bot_home
                self._json(bot_home.load())
            elif url.path == "/api/voices":   # 1.6.9
                import gemini_tts
                self._json({"voices": gemini_tts.VOICES, "default": gemini_tts.DEFAULT, "gemini": gemini_tts.available()})
            elif url.path == "/api/bots/template":   # 1.6.8: share as template (download on phone)
                import bot_home
                try:
                    t = bot_home.template(parse_qs(url.query).get("id", [""])[0])
                    body = json.dumps(t, indent=2).encode("utf-8")
                    name = bots._slug(t["bot"]["name"]) or "bot"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Disposition", f'attachment; filename="{name}-template.json"')
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers(); self.wfile.write(body)
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 404)
            elif url.path == "/api/checkins":
                import checkins
                self._json(checkins.settings())
            elif url.path == "/api/chats_count":
                self._json({"count": len(normal_chats())})
            elif url.path == "/api/sessions":
                import attachments
                rows = chat_store.sessions()
                for r in rows:
                    t, ids = attachments.split_marker(str(r.get("title") or ""))
                    if ids:
                        r["title"] = (t if t and t != "(sent attachments)" else "\U0001F4CE " + ", ".join(
                            f["name"] for f in attachments.info(ids)) or "Attachment")
                self._json(rows)
            elif url.path == "/api/history":
                sid = query.get("session", [""])[0]
                rows = chat_store.history(sid)
                if sid.startswith(groups.SESSION_PREFIX):
                    rows = [groups.clean_row(r) for r in rows]
                import reply_clean

                rows = [reply_clean.clean_row(r) for r in rows]
                import attachments
                import confirm_action
                import polls
                waiting = confirm_action.pending()
                for r in rows:
                    m = polls.MARK.match(str(r.get("text") or ""))
                    if m:
                        r["card"] = polls.view(m.group(1), waiting)
                    if r.get("role") == "user" and "[[files:" in str(r.get("text") or ""):
                        r["text"], ids = attachments.split_marker(str(r["text"]))
                        r["files"] = attachments.info(ids)
                self._json(rows)
            elif url.path == "/api/tasks":   # 1.4.18: task board (PC and phone)
                import task_board, model_pool
                self._json({**task_board.snapshot(), "models": model_pool.snapshot()})
            elif url.path == "/api/routines":
                import routines
                self._json(routines.list_routines())
            elif url.path == "/api/routines/feed":
                import routines
                try:
                    since = float(query.get("since", ["0"])[0])
                except ValueError:
                    since = 0.0
                self._json({"feed": routines.feed(since)})
            elif url.path == "/api/card":
                import confirm_action
                import polls
                card = polls.view(query.get("id", [""])[0], confirm_action.pending())
                self._json({"card": card} if card else {"error": "not found"}, 200 if card else 404)
            elif url.path == "/api/upload":
                import attachments
                item = attachments.get(query.get("id", [""])[0])
                if item is None:
                    self._send(404, b"{}")
                else:
                    blob = Path(item["path"]).read_bytes()
                    kind = attachments.mime_for(item["name"])
                    self.send_response(200)
                    self.send_header("Content-Type", kind if item["kind"] == "image" else "application/octet-stream")
                    self.send_header("Content-Length", str(len(blob)))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Content-Security-Policy", "sandbox")
                    self.send_header("Cache-Control", "private, max-age=86400")
                    if item["kind"] != "image":
                        from urllib.parse import quote
                        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(item["name"]))
                    self.end_headers()
                    self.wfile.write(blob)
            elif url.path == "/api/rules":
                self._json(rules.editor_payload())
            elif url.path == "/api/wake":
                import wake_word

                item = wake_word.poll_wake_command() if state.wake_on else None
                self._json({"text": str(item.get("text")) if item else ""})
            elif url.path == "/api/tts":
                found = tts_file(query.get("id", [""])[0])
                if found is None:
                    self._send(404, b"{}")
                else:
                    data_ = found.read_bytes()
                    self._send(200, data_, "audio/wav" if data_[:4] == b"RIFF" else "audio/mpeg")
            elif url.path == "/api/whatsapp/status":   # 1.6.1
                import whatsapp_link
                self._json(whatsapp_link.status() if not self.remote else {"state": "hidden"})
            elif url.path == "/api/connectors":
                import connectors
                self._json({"connectors": connectors.catalog()})
            elif url.path == "/api/settings":
                self._json({"model": state.model, "speak": state.speak, "speak_mode": state.speak_mode,
                            "wake": state.wake_on,
                            "wake_phrase": _wake_phrase(),
                            "models": _agent().model_candidates(state.model),
                            "voice_style": current_voice_style(),
                            "voice_styles": list(VOICE_STYLES)})
            else:
                self._send(404, b"{}")

        _SYNC_PATHS = {"/api/card/answer", "/api/react", "/api/rename", "/api/delete_session", "/api/clear_chats", "/api/clear_chats/undo",
                       "/api/pin", "/api/routines/update", "/api/bot_home", "/api/bots/duplicate", "/api/bots", "/api/bots/delete", "/api/groups",
                       "/api/groups/delete", "/api/undo", "/api/stop", "/api/pause_all", "/api/resume_all", "/api/tasks", "/api/pending/answer"}

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                self._do_post()
            finally:
                if path in self._SYNC_PATHS:
                    try:
                        import live_sync

                        live_sync.notify("changed", what=path.rsplit("/", 1)[-1])
                    except Exception:
                        pass

        def _do_post(self) -> None:
            if not self._gate():
                return
            if not self._same_origin():
                self._send(403, b'{"error":"cross-origin"}')
                return
            if not self._auth_ok():
                return
            url = urlparse(self.path)
            if url.path == "/api/upload":   # raw file bytes; name in X-File-Name (URL-encoded)
                import attachments
                from urllib.parse import unquote
                self._body_read = True
                try:
                    size = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    size = 0
                if size <= 0 or size > attachments.MAX_UPLOAD:
                    self.close_connection = True
                    mb = attachments.MAX_UPLOAD // (1024 * 1024)
                    self._json({"ok": False, "error": f"Files can be up to {mb} MB."}, 413)
                    return
                blob = self.rfile.read(size)
                self._json(attachments.save_upload(unquote(self.headers.get("X-File-Name") or "file"), blob))
                return
            data = self._body()
            if url.path.startswith("/api/whatsapp/"):   # 1.6.1
                import whatsapp_link
                if self.remote:
                    self._json({"ok": False, "error": "WhatsApp linking is only available on the PC."}, 403)
                    return
                act = url.path.rsplit("/", 1)[-1]
                if act == "connect":
                    self._json(whatsapp_link.connect())
                elif act == "disconnect":
                    self._json(whatsapp_link.disconnect(logout=False))
                elif act == "logout" and data.get("confirm"):
                    self._json(whatsapp_link.disconnect(logout=True))
                elif act == "settings":
                    vals = {k: data[k] for k in ("ask_before_sending", "allowlist") if k in data}
                    self._json({"ok": True, **whatsapp_link.save_settings(**vals)})
                else:
                    self._json({"ok": False, "error": "Unknown or unconfirmed action."}, 400)
                return
            if url.path.startswith("/api/phone/"):
                import remote_access
                if self.remote:
                    self._json({"ok": False, "error": "Pairing is only available on the PC."}, 403)
                else:
                    act = url.path.rsplit("/", 1)[-1]
                    if act == "enable":
                        self._json(remote_access.phone_enable(state, bool(data.get("consent"))))
                    elif act == "disable":
                        self._json(remote_access.phone_disable())
                    elif act == "pair":
                        self._json(remote_access.phone_pair())
                    elif act == "control":
                        uid = str((getattr(self, "auth_user", None) or {}).get("id") or "")
                        self._json(remote_access.set_phone_control(bool(data.get("on")), uid))
                    elif act == "unpair" and data.get("confirm"):
                        self._json(remote_access.unpair_all())
                    else:
                        self._json({"ok": False, "error": "Unknown or unconfirmed action."}, 400)
            elif url.path == "/api/setup":
                if self.remote:
                    self._json({"ok": False, "error": "Run setup on the PC itself."}, 403)
                else:
                    self._json(save_setup(data))
            elif url.path == "/live/control":
                if self.remote:
                    self._json({"ok": False, "error": "Phone control stays behind Allow control."}, 403)
                else:
                    import live_pc
                    self._json(live_pc.local_control(data))
            elif url.path == "/api/pin":
                try:
                    on = chat_store.set_pin(str(data.get("session") or ""), bool(data.get("on")))
                    self._json({"ok": True, "pinned": on})
                except (ValueError, KeyError) as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/undo":
                if self.remote:
                    self._json({"ok": False, "error": "Undo is only available on the PC."}, 403)
                else:
                    import undo_store
                    paths = data.get("paths") if isinstance(data.get("paths"), list) else []
                    if paths:
                        self._json(undo_store.undo_paths([str(p) for p in paths[:40]]))
                    else:
                        self._json(undo_store.undo_last_change())
            elif url.path == "/api/chat":
                self._chat(data)
            elif url.path == "/api/avatar/plan" and __import__("plan191").gate("avatar3d"):   # 1.9.1 Pro
                self._json(__import__("plan191").gate("avatar3d"))
            elif url.path == "/api/avatar/plan":   # 1.8.0 3D avatar commands
                import batch180
                self._json(batch180.avatar_plan(str(data.get("command") or ""), str(data.get("gender") or "male")))
            elif url.path == "/api/translate":   # 1.8.0 live Hindi -> English
                import batch180
                self._json(batch180.translate(str(data.get("text") or "")))
            elif url.path == "/api/tutor":   # 1.8.0 screen tutor
                import batch180
                self._json(batch180.tutor(str(data.get("question") or "")))
            elif url.path == "/api/lab":   # 1.8.3 Lab tools
                import lab183
                import plan191
                self._json(plan191.gate("lab") or lab_call(lab183, data))
            elif url.path == "/api/project_builder":   # 1.9.6 Project Builder
                import project_builder
                self._json(project_builder.dispatch(data))
            elif url.path == "/api/learned_skills":   # 1.9.6 Learn from YouTube
                import learned_skills
                self._json(learned_skills.dispatch(data))
            elif url.path == "/api/studio":   # 1.8.2 Studio tools
                import studio182
                import plan191
                self._json(plan191.gate("studio") or studio_call(studio182, data))
            elif url.path == "/api/offline":   # 1.8.0 offline mode (local Ollama)
                import batch180
                self._json(batch180.offline(None if "on" not in data else bool(data.get("on"))))
            elif url.path == "/api/pro":   # 1.9.0 Batch 2 Pro tools (1.9.1: Pro plan)
                import pro190, plan191
                self._json(plan191.gate("batch2") or pro190.dispatch(data))
            elif url.path == "/api/plan":   # 1.9.1 Ped Bot Pro: status / order / verify / simulate / restore
                import plan191, supabase_auth
                self._json(plan191.dispatch(data, supabase_auth._bearer_from(self),
                                            getattr(self, "auth_user", None) or _user_or_none(supabase_auth, self)))
            elif url.path == "/api/chat_side":
                self._json(side_message(state, str(data.get("session") or ""), " ".join(str(data.get("text") or "").split())))
            elif url.path == "/api/checkins":
                import checkins
                self._json(checkins.save_settings(**{k: data[k] for k in ("enabled", "frequency") if k in data}))
            elif url.path == "/api/tasks":   # 1.4.18: add / split / pause / resume / stop / up / down / approve / decline
                self._json(task_action(data))
            elif url.path == "/api/routines/update":   # Routines page buttons
                self._json(routine_action(data))
            elif url.path == "/api/card/answer":   # tap on a question / approval card; the page then sends r.text
                import polls
                choices = data.get("choices") if isinstance(data.get("choices"), list) else []
                self._json(polls.answer(str(data.get("id") or ""), [str(c) for c in choices],
                                        str(data.get("other") or ""), str(data.get("decision") or "")))
            elif url.path == "/api/pending/answer":   # 1.4.19: Approve/Deny resolve this exact request id
                import confirm_action
                out = confirm_action.resolve(str(data.get("id") or ""), bool(data.get("approve")), _agent().invoke_tool)
                if out.get("resolved") and out.get("session"):
                    try:
                        import live_sync  # chat_store is module-level (a local import broke /api/react)
                        chat_store.add(out["session"], "assistant", out["text"])
                        live_sync.notify("changed", what="pending", session=out["session"])
                    except Exception:
                        pass
                self._json(out)
            elif url.path == "/api/listen":
                self._json(listen_once(state, float(data.get("timeout") or 8)))
            elif url.path == "/api/wake":
                import wake_word

                state.wake_on = bool(data.get("on"))
                if state.wake_on:
                    wake_word.drain_commands()
                    wake_word.start_wake_word_listener()
                else:
                    wake_word.stop_wake_word_listener()
                self._json({"ok": True, "wake": state.wake_on, "phrase": _wake_phrase()})
            elif url.path in {"/api/update/check", "/api/update/download", "/api/update/install"}:
                import updater
                if self.remote and url.path != "/api/update/check":
                    self._json({"ok": False, "error": "Update from the PC."}, 403)
                elif url.path.endswith("check"):
                    self._json(updater.check())
                elif url.path.endswith("download"):
                    self._json(updater.download())
                else:
                    result = updater.install(str(data.get("confirm") or ""))
                    self._json(result)
                    if result.get("ok"):
                        threading.Timer(2.0, lambda: os._exit(0)).start()
            elif url.path == "/api/connections/connect":
                import google_connections
                if self.remote:
                    self._json({"ok": False, "error": "Sign in on the PC; the Google page opens there."}, 403)
                else:
                    self._json(google_connections.connect(str(data.get("service") or "")))
            elif url.path == "/api/connections/disconnect":
                import google_connections
                self._json(google_connections.disconnect(str(data.get("service") or "")))
            elif url.path == "/api/crashes/open":
                import crash_reports
                if self.remote:
                    self._json({"ok": False, "error": "Open the folder on the PC."}, 403)
                else:
                    self._json(crash_reports.open_folder())
            elif url.path == "/api/theme":   # the phone may change it too: it is only colours
                import themes, plan191
                self._json(plan191.theme_ok(data) or themes.save(data))
            elif url.path in {"/api/shorts", "/api/shorts/token"} and __import__("plan191").gate("autopilot"):
                self._json(__import__("plan191").gate("autopilot"), 402)
            elif url.path in {"/api/shorts", "/api/shorts/token", "/api/shorts/dry_run"}:
                import quiet_brain_shorts as qbs
                if self.remote and url.path != "/api/shorts/dry_run":
                    self._json({"ok": False, "error": "Change this on the PC."}, 403)
                elif url.path.endswith("token"):
                    self._json(qbs.set_token(str(data.get("token") or "")))
                elif url.path.endswith("dry_run"):
                    try:
                        self._json(qbs.run_day(dry_run=True))
                    except Exception as exc:
                        self._json({"ok": False, "error": str(exc)})
                else:
                    keys = {"enabled", "per_day", "vts_dir", "start_time", "youtube_channel", "tiktok_channel", "mark_ai_generated"}
                    self._json(qbs.save_settings(**{k: v for k, v in data.items() if k in keys}))
            elif url.path == "/api/background":
                import background
                if self.remote:
                    self._json({"ok": False, "error": "Change this on the PC."}, 403)
                else:
                    keys = {"keep_running", "notifications", "start_with_windows"}
                    self._json(background.save_settings(**{k: v for k, v in data.items() if k in keys}))
            elif url.path == "/api/freebuff_mcp":   # 1.9.7 MCP stop switch: {"stop": true|false}
                import pedbot_mcp
                self._json(pedbot_mcp.set_local_stop(bool(data.get("stop"))))
            elif url.path == "/api/pause_all":
                import safe_mode
                self._json(safe_mode.pause_all(state, by="phone" if self.remote else "pc"))
            elif url.path == "/api/resume_all":
                import safe_mode
                self._json(safe_mode.resume_all(state, by="phone" if self.remote else "pc"))
            elif url.path == "/api/stop":
                stopped = str(data.get("session") or "")
                import stop_token
                if stopped:
                    state.cancel_session(stopped)
                    stop_token.fire_async(state.session_cancel(stopped))   # kill its commands, let go of keys
                else:
                    state.cancel_all()
                    stop_token.fire_async(None)
                try:
                    _agent().stop_agent_speech()
                except Exception:
                    pass
                self._json({"ok": True})
            elif url.path == "/api/rules":
                try:
                    if isinstance(data.get("patch"), dict):
                        path = rules.apply_patch(data["patch"])
                    else:
                        path = rules.save_text(str(data.get("text") or ""))
                    self._json({"ok": True, "path": str(path)})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/connectors":
                import connectors
                action = str(data.get("action") or "")
                if action in {"connect", "disconnect", "gmail_default"} and self.remote:
                    self._json({"ok": False, "error": "Connect on the PC."}, 403)
                elif action == "connect":
                    self._json(connectors.connect(str(data.get("id") or ""), data))
                elif action == "disconnect":
                    self._json(connectors.disconnect(str(data.get("id") or ""), str(data.get("account") or "")))
                elif action == "gmail_default":
                    self._json(connectors.gmail_set_default(str(data.get("account") or "")))
                else:
                    self._json({"ok": False, "error": "Unknown connector action."}, 400)
            elif url.path == "/api/settings":
                if "voice_style" in data and not apply_voice_style(str(data.get("voice_style") or "")):
                    self._json({"ok": False, "error": "Pick one of the saved voice styles."}, 400)
                    return
                if data.get("model"):
                    state.model = str(data["model"]).strip()
                    _save_model(state.model)
                if "speak" in data:
                    state.speak = bool(data["speak"])
                if str(data.get("speak_mode") or "") in SPEAK_MODES:
                    state.speak_mode = str(data["speak_mode"])
                self._json({"ok": True, "model": state.model, "speak": state.speak,
                            "speak_mode": state.speak_mode,
                            "voice_style": current_voice_style()})
            elif url.path == "/api/bot_home":
                import bot_home
                try:
                    self._json({"ok": True, "home": bot_home.apply(str(data.get("op") or ""), data)})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path in ("/api/speak_text", "/api/voice/preview"):   # 1.6.9: read aloud / voice preview
                import gemini_tts
                try:
                    if url.path == "/api/voice/preview":
                        bot = {"voice": {"gender": str(data.get("gender") or ""), "name": str(data.get("name") or "")}}
                        g = gemini_tts.voice_for(bot)["gender"]
                        words = ("Hi Pedro! I'm so happy you picked me. Honestly? I think we're going to make something amazing together."
                                 if g == "female" else "Hey Pedro. Good to finally talk. I've got your back, so let's go make something great.")
                        tone, user = "excited", ""
                    else:
                        bot = bots.bot_for_session(str(data.get("session") or ""))
                        if data.get("gender") in ("male", "female"):   # 1.8.0 avatar / translator voice
                            bot = {"voice": {"gender": data["gender"], "name": str(data.get("name") or ("Sulafat" if data["gender"] == "female" else "Puck"))}}
                        words, tone, user = str(data.get("text") or "")[:3000], str(data.get("tone") or ""), str(data.get("user") or "")
                    TTS_DIR.mkdir(parents=True, exist_ok=True)
                    clip = uuid.uuid4().hex
                    dest = TTS_DIR / f"{clip}.mp3"
                    note, info = "", {}
                    if gemini_tts.available():
                        try:
                            info = gemini_tts.speak_to_file(words, dest, bot if bot is not None else {}, user, tone)
                        except gemini_tts.Quota:
                            note = "Gemini voice is out of free quota for now - using the standard voice."
                        except Exception as exc:
                            note = "Gemini voice failed - using the standard voice."
                            print(f"Voice: Gemini speech failed ({_agent()._scrub(str(exc))}).", flush=True)
                    else:
                        note = "Add your free Gemini key in Settings for the emotional voice - using the standard voice."
                    if not info:
                        agent = _agent()
                        prev = os.environ.get("PEDBOT_TEST_NO_GEMINI_VOICE")
                        os.environ["PEDBOT_TEST_NO_GEMINI_VOICE"] = "1"   # skip Gemini inside the old chain
                        try:
                            agent._synthesize_reply(agent.clean_text_for_tts(words), dest, agent._neural_voice())
                        finally:
                            if prev is None:
                                os.environ.pop("PEDBOT_TEST_NO_GEMINI_VOICE", None)
                    self._json({"ok": True, "url": f"/api/tts?id={clip}", "note": note,
                                "tone": info.get("tone", ""), "voice": info.get("voice", "standard")})
                except Exception as exc:
                    self._json({"ok": False, "error": _agent()._scrub(str(exc))}, 400)
            elif url.path == "/api/bots/duplicate" and __import__("plan191").can_add_bot():   # 1.9.2 Free limit
                self._json(__import__("plan191").can_add_bot(), 402)
            elif url.path == "/api/bots/duplicate":
                import bot_home
                try:
                    self._json({"ok": True, "bot": bot_home.duplicate(str(data.get("id") or ""))})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/bots/template_save":   # 1.6.8: PC window - save the template into Downloads
                import bot_home
                try:
                    t = bot_home.template(str(data.get("id") or ""))
                    dl = Path.home() / "Downloads"; dl.mkdir(parents=True, exist_ok=True)
                    base = (bots._slug(t["bot"]["name"]) or "bot") + "-template"
                    dest, n = dl / f"{base}.json", 1
                    while dest.exists():
                        dest = dl / f"{base} ({n}).json"; n += 1
                    dest.write_text(json.dumps(t, indent=2), encoding="utf-8")
                    self._json({"ok": True, "saved": str(dest), "message": "Template saved to Downloads: " + dest.name})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/save_download":   # 1.6.6: PC window - copy a chat photo/video into Downloads
                if self.remote:
                    self._json({"ok": False, "error": "Use the phone's own download."}, 403)
                else:
                    raw = str(data.get("path") or "")
                    found = safe_image_path(raw) if data.get("kind") == "image" else safe_media_path(raw)
                    if found is None:
                        self._json({"ok": False, "error": "That file is no longer there."}, 404)
                    else:
                        import shutil
                        dl = Path.home() / "Downloads"
                        dl.mkdir(parents=True, exist_ok=True)
                        dest = dl / found.name
                        n = 1
                        while dest.exists():
                            dest = dl / f"{found.stem} ({n}){found.suffix}"; n += 1
                        shutil.copyfile(found, dest)
                        self._json({"ok": True, "saved": str(dest), "message": "Saved to Downloads: " + dest.name})
            elif url.path == "/api/memory/forget":
                try:
                    self._json({"ok": _agent().forget_memory(int(data.get("id")))})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/memory/add":
                self._json(_agent().remember_fact(str(data.get("text") or ""), "fact"))
            elif url.path == "/api/bots" and not data.get("id") and __import__("plan191").can_add_bot():
                self._json(__import__("plan191").can_add_bot(), 402)
            elif url.path == "/api/bots":
                try:
                    bot = bots.save_bot(data)
                    self._json({"ok": True, "bot": bot, "session": bots.session_for(bot)})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/groups" and not data.get("id") and __import__("plan191").can_add_group():
                self._json(__import__("plan191").can_add_group(), 402)
            elif url.path == "/api/groups":
                try:
                    g = groups.save_group(data)
                    self._json({"ok": True, "group": g, "session": groups.SESSION_PREFIX + g["id"]})
                except Exception as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/groups/delete":
                gid = str(data.get("id") or "")
                if not data.get("confirm"):
                    self._json({"ok": False, "error": "Confirm the delete."}, 400)
                else:
                    state.histories.pop(groups.SESSION_PREFIX + gid, None)
                    ok = groups.delete_group(gid)
                    if ok:
                        try:
                            import bot_home
                            bot_home.apply("forget", {"id": "g:" + gid})
                        except Exception:
                            pass
                    self._json({"ok": ok})
            elif url.path == "/api/bots/delete":
                bot_id = str(data.get("id") or "")
                if not data.get("confirm"):
                    self._json({"ok": False, "error": "Confirm the delete."}, 400)
                else:
                    state.histories.pop(bots.SESSION_PREFIX + bot_id, None)
                    ok = bots.delete_bot(bot_id)
                    cleaned = bots.cleanup_after_delete(bot_id) if ok else {}
                    if ok:
                        try:
                            import bot_home
                            bot_home.apply("forget", {"id": bot_id})
                        except Exception:
                            pass
                    self._json({"ok": ok, "groups_updated": groups.remove_bot(bot_id) if ok else 0, "cleaned": cleaned})
            elif url.path == "/api/bots/run_task":
                bot_id, task_id = str(data.get("id") or ""), str(data.get("task") or "")
                threading.Thread(target=bots.run_task, args=(bot_id, task_id),
                                 kwargs={"unattended": False}, daemon=True).start()
                self._json({"ok": True, "started": True})
            elif url.path == "/api/bots/teach":
                import demo_skills
                found = bots.get_bot(str(data.get("id") or ""))
                if found is None:
                    self._json({"ok": False, "error": "Save the bot first."}, 400)
                else:
                    self._json(demo_skills.record_demonstration(str(data.get("name") or "lesson"), bot=found["id"]))
            elif url.path == "/api/bots/teach_stop":
                import demo_skills
                result = demo_skills.stop_demonstration()
                saved = bots.get_bot(str(result.get("bot") or "")) if result.get("ok") else None
                self._json({**result, "saved": saved})
            elif url.path == "/api/react":   # tap an emoji on a message; tapping yours again removes it
                try:
                    found = chat_store.toggle_reaction(int(data.get("id") or 0), str(data.get("emoji") or ""), "you")
                    self._json({"ok": True, "id": int(data.get("id") or 0), "reactions": found})
                except (ValueError, KeyError) as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/rename":
                try:
                    title = chat_store.rename_session(str(data.get("session") or ""), str(data.get("title") or ""))
                    self._json({"ok": True, "title": title})
                except (ValueError, KeyError) as exc:
                    self._json({"ok": False, "error": str(exc)}, 400)
            elif url.path == "/api/delete_session":
                if not data.get("confirm"):
                    self._json({"ok": False, "error": "Confirm the delete."}, 400)
                else:
                    chat_store.delete_session(str(data.get("session") or ""))
                    state.histories.pop(str(data.get("session") or ""), None)
                    self._json({"ok": True})
            elif url.path == "/api/clear_chats":
                if data.get("confirm") != "clear":
                    self._json({"ok": False, "error": "Confirm clearing all chats."}, 400)
                else:
                    n = clear_chats(state)
                    info = _LAST_CLEAR
                    self._json({"ok": True, "deleted": n, "undo_seconds": 10,
                                "backup": info["backup"].name if n and info.get("backup") else ""})
            elif url.path == "/api/clear_chats/undo":
                self._json(undo_clear_chats())
            elif url.path == "/api/sidebar":
                import fusion_api
                self._json(fusion_api.save_sidebar(data))
            elif url.path == "/api/message/delete":
                import fusion_api
                self._json(fusion_api.delete_message(data.get("id"), bool(data.get("confirm"))))
            elif url.path == "/api/backup":
                import fusion_api
                self._json(fusion_api.backup_chats())
            else:
                self._send(404, b"{}")

        def _chat(self, data: dict[str, Any]) -> None:
            text = " ".join(str(data.get("text") or "").split())
            files = [str(f) for f in (data.get("files") or []) if isinstance(f, str)][:10]
            if not text and files:
                text = "(sent attachments)"
            session = str(data.get("session") or uuid.uuid4().hex[:12])
            from_voice = bool(data.get("voice"))
            force_speak = True if data.get("speak") is True else None
            # Remote (phone) always plays on the client; the PC window may ask for it too.
            client_audio = bool(self.remote or data.get("play_here"))
            if not text:
                self._json({"error": "empty"}, 400)
                return
            try:
                import bot_ltm, bots as _bots
                cur = _bots.current_bot() if hasattr(_bots, "current_bot") else {}
                bot_ltm.ingest(str((cur or {}).get("id") or "default"), text)
            except Exception:
                pass
            try:
                import pro190, hey_home
                if not files and pro190.flag("hey_home"):
                    hit = hey_home.try_handle(text)
                    if hit and hit.get("ok"):
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream")
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self._write({"event": "session", "session": session})
                        self._write({"event": "done", "text": str(hit.get("message") or "Done.")})
                        return
            except Exception:
                pass
            import live_steer
            import confirm_action as _ca
            if live_steer.running(session) and not data.get("queue") and not _ca.is_short_yes(text):
                self._json(side_message(state, session, text))   # 1.4.15: answered now; the task keeps running
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            events: queue.Queue = queue.Queue()
            worker = threading.Thread(
                target=lambda: (stream_turn(state, session, text, events.put, speak=force_speak,
                                           from_voice=from_voice, client_audio=client_audio, files=files,
                                           origin=str(data.get("client") or "")), events.put(None)),
                daemon=True,
            )
            worker.start()
            self._write({"event": "session", "session": session})
            while True:
                item = events.get()
                if item is None:
                    break
                if not self._write(item):
                    state.cancel_session(session)
                    break

        def _live_feed(self, query: dict[str, list[str]]) -> None:
            """Server push for every window (PC and phone): same chats, live, with catch-up."""
            import live_sync

            raw = (query.get("since", [""])[0] or self.headers.get("Last-Event-ID") or "").strip()
            try:
                seq = int(raw) if raw else live_sync.current()
            except ValueError:
                seq = live_sync.current()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            if not self._write({"event": "hello", "seq": live_sync.current()}):
                return
            started = time.monotonic()
            while time.monotonic() - started < 600:   # the client reconnects with ?since=
                items, gap = live_sync.wait(seq, timeout=15)
                if gap:
                    if not self._write({"event": "resync", "seq": live_sync.current()}):
                        return
                    items = items[-200:]
                if not items:
                    try:   # comment line keeps the tunnel and proxies from closing an idle stream
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                    except OSError:
                        return
                    continue
                for item in items:
                    try:
                        self.wfile.write(f"id: {item['seq']}\n".encode())
                    except OSError:
                        return
                    if not self._write(item):
                        return
                    seq = item["seq"]

        def _write(self, item: dict[str, Any]) -> bool:
            try:
                self.wfile.write(f"data: {json.dumps(item, default=str)}\n\n".encode("utf-8"))
                self.wfile.flush()
                return True
            except (BrokenPipeError, ConnectionResetError, OSError):
                return False

    return Handler


TELEGRAM_SESSION = "telegram"


def telegram_turn(state: AppState, text: str) -> str:
    """Answer a Telegram message with the app's agent, history and rules.

    It is saved in the "telegram" chat so it shows in the window, and it is
    never spoken aloud on the PC.
    """
    events: list[dict[str, Any]] = []
    reply = stream_turn(state, TELEGRAM_SESSION, text, events.append, speak=False)
    if not reply:
        errors = [e.get("text", "") for e in events if e.get("event") == "error"]
        reply = errors[-1] if errors else "Done."
    return reply


def attach_telegram(state: AppState) -> bool:
    """Route Telegram through this app and start polling. False if not set up
    or another Pedro_Agent window already polls."""
    import remote_bridge

    remote_bridge.answer_handler = lambda text: telegram_turn(state, text)

    def log(role: str, text: str) -> None:
        chat_store.add(TELEGRAM_SESSION, role, text)
        history = state.histories.get(TELEGRAM_SESSION)
        if history is not None:
            try:
                from google.genai import types

                history.append(types.Content(role="user" if role == "user" else "model",
                                             parts=[types.Part.from_text(text=text)]))
            except Exception:
                pass

    remote_bridge.history_hook = log
    remote_bridge.start_remote_bridge()
    return remote_bridge.bridge_running()


WHATSAPP_SESSION = "whatsapp"


def attach_whatsapp(state: AppState) -> None:
    """1.6.1: Pedro's self-chat / allowlist messages are answered by the app agent and saved in the 'whatsapp' chat."""
    import whatsapp_link

    def turn(text: str) -> str:
        events: list[dict[str, Any]] = []
        reply = stream_turn(state, WHATSAPP_SESSION, text, events.append, speak=False)
        if not reply:
            errors = [e.get("text", "") for e in events if e.get("event") == "error"]
            reply = errors[-1] if errors else "Done."
        return reply

    whatsapp_link.answer_handler = turn
    whatsapp_link.autostart()


def detach_telegram() -> None:
    import remote_bridge

    remote_bridge.stop_remote_bridge()
    remote_bridge.answer_handler = None
    remote_bridge.history_hook = None


def _wake_phrase() -> str:
    try:
        import wake_word

        return wake_word.wake_phrase()
    except Exception:
        return "hey agent"


def routine_action(data: dict) -> dict:
    import routines
    r = routines.find(str(data.get("id") or ""))
    if not r:
        return {"ok": False, "error": "No such routine."}
    a = str(data.get("action") or "")
    if a == "pause":
        return routines.pause_routine(r["id"])
    if a == "resume":
        return routines.resume_routine(r["id"])
    if a == "edit":
        return routines.update_routine(r["id"], name=str(data.get("name") or ""), prompt=str(data.get("prompt") or ""),
                                       when=str(data.get("when") or ""))
    if a == "delete":   # the page asks "Delete ...?" first and only then sends confirm: true
        if data.get("confirm") is not True:
            return {"ok": False, "error": "Confirm first."}
        return routines._remove(r["id"])
    if a == "run":
        threading.Thread(target=routines.run_routine, args=(r, True), daemon=True).start()
        return {"ok": True, "message": f"Running '{r['name']}' now; the result will appear in its chat."}
    return {"ok": False, "error": "Unknown action."}


NO_TOOL_REPLY = "No tool ran, so nothing was opened"


def start_routines(state: "AppState") -> None:
    import routines

    def run(r: dict) -> str:
        out: list[str] = []

        def emit(ev: dict) -> None:
            if ev.get("type") in ("done", "final") and ev.get("text"):
                out.append(str(ev["text"]))

        # 1.6.7: a routine is an unattended job on this PC: it must DO the work with tools, not describe it.
        # The bot's chat was full of earlier "completed successfully" replies, and the model copied them with
        # no tool call (the grounding check then answered "No tool ran").
        brief = (f"[Routine: {r['name']} - scheduled run on this PC, unattended. Do the work now with your tools; "
                 "do not describe it or copy an earlier reply. First make a short step plan, then run each step with "
                 "tools and check it on screen. For a named lesson or workflow, call list_bot_skills, then replay_skill "
                 "with its name; if it says it is a written lesson, do its steps yourself with the screen tools. "
                 "Only say a step is done when a tool result shows it. If a step needs Pedro (login, yes card), stop and say so.] ")
        reply = stream_turn(state, routines.session_for(r), brief + str(r["prompt"]), emit, speak=False)
        if isinstance(reply, str) and NO_TOOL_REPLY in reply:
            out.clear()
            reply = stream_turn(state, routines.session_for(r),
                                "[Routine retry] Your last reply ran no tools, so nothing happened. Start now: call the "
                                "first tool for step 1 of: " + str(r["prompt"]), emit, speak=False)
        if isinstance(reply, str) and reply:
            return reply
        return out[-1] if out else ""

    routines.runner = run
    routines.start()
    try:
        import checkins
        checkins.start()   # 1.4.15 proactive check-ins (Settings toggle + frequency)
    except Exception as exc:
        print(f"[checkins] {exc}", flush=True)
    try:
        import quiet_brain_shorts

        quiet_brain_shorts.start_routine()   # does nothing until switched on in Settings
        quiet_brain_shorts.ensure_bot_workflow()   # 1.5.4: Shorts Poster gets its own built-in workflow
    except Exception as exc:
        print(f"[quiet-brain] not started: {exc}", flush=True)
    try:
        import background

        def _resume(t: dict) -> None:
            events: list = []
            chat_store.add(t["session"], "assistant", "Picking this back up after a restart: " + str(t["text"])[:200])
            stream_turn(state, t["session"], "[Resumed after a restart] " + str(t["text"]), events.append, speak=False,
                        files=list(t.get("files") or []))

        got = background.resume_unfinished(_resume)
        if got:
            print(f"[background] resumed {len(got)} unfinished task(s)", flush=True)
    except Exception as exc:
        print(f"[background] resume failed: {exc}", flush=True)
    try:
        import updater

        if os.environ.get("PEDBOT_NO_UPDATE_CHECK") != "1":
            updater.start_background_check()
    except Exception:
        pass



_AV_MIME = {".js": "application/javascript; charset=utf-8", ".mjs": "application/javascript; charset=utf-8",
            ".html": "text/html; charset=utf-8", ".glb": "model/gltf-binary", ".fbx": "application/octet-stream"}


def _avatar_file(path: str):
    """1.8.1: serve files under app_static/avatar3d only (no ../ escapes)."""
    try:
        base = (STATIC / "avatar3d").resolve()
        f = (STATIC / path.lstrip("/")).resolve()
        if base not in f.parents or not f.is_file() or f.suffix not in _AV_MIME:
            return None
        return f, _AV_MIME[f.suffix]
    except (OSError, ValueError):
        return None

def lab_call(mod, data: dict[str, Any]) -> dict[str, Any]:
    """1.8.3: one endpoint for the Lab page; only named tools."""
    tool = str(data.get("tool") or "")
    g = lambda k, d="": data.get(k, d)
    try:
        if tool == "swarm":
            return mod.swarm(str(g("question")))
        if tool == "job":
            return mod.job(str(g("job")))
        if tool == "vision":
            return mod.vision(str(g("image")), str(g("question")))
        if tool == "improve":
            ap = g("apply", None)
            return mod.improve(str(g("bot")), ap if isinstance(ap, dict) else None)
        if tool == "improve_undo":
            return mod.improve_undo(str(g("bot")))
        if tool == "bots":
            import bots
            return {"ok": True, "bots": [{"id": b["id"], "name": b["name"]} for b in bots.list_bots()]}
        if tool == "predict":
            return mod.predict()
        if tool == "company":
            return mod.company(str(g("goal")))
        if tool == "autopilot":
            return mod.autopilot_plan(int(g("count", 3) or 3))
        if tool == "autopilot_queue":
            return mod.autopilot_queue(int(g("index", -1)))
        if tool == "os":
            return mod.osinfo()
        if tool == "voice":
            return mod.voice_clone(str(g("action", "status")), str(g("audio")), str(g("kind", "sample")))
        if tool == "twin":
            h = g("history", [])
            return mod.twin(str(g("text")), h if isinstance(h, list) else [], str(g("gender", "male")))
    except Exception as exc:
        return {"ok": False, "error": "That tool hit a problem.", "detail": str(exc)[:200]}
    return {"ok": False, "error": "Unknown tool."}


def studio_call(mod, data: dict[str, Any]) -> dict[str, Any]:
    """1.8.2: one endpoint for the Studio page; only named tools, keyword args filtered."""
    tool = str(data.get("tool") or "")
    g = lambda k, d="": data.get(k, d)
    try:
        if tool == "wa":
            return mod.wa_draft(str(g("to")), str(g("intent")), str(g("tone", "casual")))
        if tool == "trends":
            return mod.trend_radar(str(g("geo", "IN")))
        if tool == "trend_use":
            return mod.trend_use(str(g("title")))
        if tool == "video":
            return mod.video_edit(str(g("path")), str(g("instruction")))
        if tool in ("shortcuts", "calls", "prices"):
            fn = {"shortcuts": mod.shortcuts, "calls": mod.calls, "prices": mod.price_watch}[tool]
            kw = {k: v for k, v in data.items() if k in ("label", "command", "at", "id", "about", "repeat", "bot", "url", "target", "name")}
            return fn(str(g("action", "list")), **kw)
        if tool == "pending_call":
            return mod.pending_call()
        if tool == "notes":
            return mod.meeting_notes(str(g("audio")), str(g("mime", "audio/webm")), str(g("title")))
        if tool == "photo_app":
            return mod.photo_app(str(g("image")), str(g("notes")))
        if tool == "factory":
            return mod.app_factory(str(g("goal")))
        if tool == "factory_job":
            return mod.app_job(str(g("job")))
        if tool == "mood":
            return mod.mood(str(g("action", "list")), str(g("text")))
    except Exception as exc:
        return {"ok": False, "error": "That tool hit a problem.", "detail": str(exc)[:200]}
    return {"ok": False, "error": "Unknown tool."}


def serve(model: str, port: int = 8765) -> tuple[ThreadingHTTPServer, AppState]:
    try:   # 1.8.0: restore offline mode (local Ollama) without slowing start-up
        import batch180, threading as _th
        _th.Thread(target=batch180.offline, daemon=True).start()
    except Exception:
        pass
    try:   # 1.8.2 Studio: call-me alarms, timed shortcuts, price checks
        import studio182
        studio182.start()
    except Exception:
        pass
    try:   # 1.9.6 Project Builder: carry on with builds that were running when Ped Bot closed
        import project_builder
        project_builder.start()
    except Exception as exc:
        print(f"[project-builder] resume failed: {exc}", flush=True)
    apply_saved_voice()
    state = AppState(model)
    import bot_mind
    bot_mind.live_read = True
    bot_mind.busy_hook = state.any_busy
    bot_mind.freeze_hook = state.cancel_all
    bots.lock_for = state.session_lock
    _wire_task_board(state)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    server.daemon_threads = True
    if port:   # 1.5.12: bots + chats to Supabase for phone-only mode (no-op without Supabase)
        try:
            import cloud_sync
            cloud_sync.start()
        except Exception as exc:
            print(f"[cloud-sync] not started: {exc}", flush=True)
    return server, state


def _wire_task_board(state: AppState) -> None:
    """1.4.18: board tasks run as ordinary turns in their own session, each on its own worker thread."""
    import task_board

    def run(session: str, text: str, emit: Any) -> str:
        return stream_turn(state, session, text, emit, speak=False, origin="board")

    def stop(session: str) -> None:
        import stop_token
        state.cancel_session(session)
        stop_token.fire_async(state.session_cancel(session))

    def post(session: str, text: str) -> None:
        mid = chat_store.add(session, "assistant", text)
        try:
            import live_sync
            live_sync.publish(session, {"event": "update", "kind": "final", "text": text, "id": mid})
            live_sync.notify("changed", what="task")
        except Exception:
            pass
        try:   # 1.5.2: a finished (or failed) board task also notifies
            import background as _bg
            _bg.notify("Ped Bot", text[:250])
        except Exception:
            pass

    task_board.runner, task_board.stopper, task_board.poster = run, stop, post
    _wire_bg_progress()


def _wire_bg_progress() -> None:
    """1.5.2: long background jobs post milestones into their chat; final and failures also notify."""
    import bg_progress, shutil, agent_config

    def post(session: str, text: str, kind: str, image: str = "") -> None:
        mid = chat_store.add(session, "assistant", text)
        if image:
            try:
                src = Path(image)
                if src.is_file():
                    dest_dir = agent_config.storage_dir() / "progress"
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    dest = dest_dir / f"progress-{int(time.time())}-{src.name}"
                    shutil.copy2(src, dest)
                    chat_store.remember_writes(mid, [str(dest)])
            except Exception:
                pass
        try:
            import live_sync
            live_sync.publish(session, {"event": "update", "kind": "final" if kind != "progress" else "milestone",
                                        "text": text, "id": mid})
            live_sync.notify("changed", what="chat")
        except Exception:
            pass
        if kind in ("final", "failed"):
            try:
                import background as _bg
                _bg.notify("Ped Bot", text[:250])
            except Exception:
                pass

    bg_progress.poster = post


def task_action(data: dict[str, Any]) -> dict[str, Any]:
    import task_board
    action = str(data.get("action") or "").strip().casefold()
    if action == "add":
        return task_board.add(str(data.get("goal") or ""), bot=str(data.get("bot") or ""),
                              origin=str(data.get("session") or ""))
    if action == "split":
        return task_board.split(str(data.get("goal") or ""), origin=str(data.get("session") or ""))
    return task_board.control(str(data.get("id") or ""), action)


def shutdown(server: Any) -> None:
    """Stop everything the app started (also used by tests)."""
    bots.lock_for = None
    try:
        import remote_access

        remote_access.stop()
    except Exception:
        pass
    def _wa_stop() -> None:
        import whatsapp_link
        b = whatsapp_link._bridge
        if b is not None:
            whatsapp_link._stop.set(); b.stop()
    for step in (server.shutdown, server.server_close, detach_telegram, _wa_stop, chat_store.close):
        try:
            step()
        except Exception:
            pass
    try:
        import wake_word

        wake_word.stop_wake_word_listener()
    except Exception:
        pass


def run(model: str, port: int = 8765) -> int:
    try:
        import win_chrome
        win_chrome.set_app_id()   # 1.4.17: notifications and the tray say 'Ped Bot', not 'Python'

        if not win_chrome.single_instance():
            win_chrome.focus_existing()
            print("Ped Bot is already running; switched to its window.", flush=True)
            return 0
    except Exception:
        pass
    if sys.stdout is None or sys.stderr is None:   # started with pythonw (no console): log to a file
        log = open(Path(__file__).resolve().parent / "app_out.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    server, state = serve(model, port)
    url = f"http://127.0.0.1:{server.server_address[1]}/?ui=grokskin"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Ped Bot chat app: {url}  (Ctrl+C to quit)", flush=True)
    bots.Scheduler().start()  # scheduled bot tasks
    start_routines(state)  # Routines scheduler (includes the 7 PM Wingz scan + report in the "daily-report" chat)
    try:
        import live_pc
        import remote_access

        live_pc.attach()
        if remote_access.settings()["enabled"]:
            info = remote_access.start(state)
            print(info.get("message") or info.get("error"), flush=True)
    except Exception as exc:
        print(f"Remote access did not start: {exc}", flush=True)
    try:
        import autopilot

        if autopilot.load_config()["enabled"]:
            autopilot.instance().start()
            print("Autopilot: watching (see autopilot.yaml).", flush=True)
    except Exception as exc:
        print(f"Autopilot did not start: {exc}", flush=True)
    try:
        try:
            attach_whatsapp(state)
        except Exception as exc:
            print(f"WhatsApp did not start: {exc}", flush=True)
        try:
            if attach_telegram(state):
                print("Telegram: messages to your bot are answered here and saved in the 'telegram' chat.", flush=True)
        except Exception as exc:
            print(f"Telegram bridge did not start: {exc}", flush=True)
        try:
            import win_chrome

            win_chrome.open_window(url)  # frameless dark window, our icon; returns when closed
            return 0
        except ImportError:
            webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        return 0
    finally:
        shutdown(server)
