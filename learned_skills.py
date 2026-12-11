"""Learn a skill from a YouTube video or playlist (1.9.6).

Pipeline (free tools only):
  1. Transcript: youtube-transcript-api -> yt-dlp subtitles -> faster-whisper on the audio (installed on demand).
  2. Video: yt-dlp download (<=720p) and ffmpeg scene detection (select='gt(scene,0.3)') for keyframes.
  3. A free vision model (Gemini flash-lite) reads the on-screen settings, values, menus and hotkeys in the keyframes.
  4. A free text model writes a reusable SKILL.md (steps, exact settings, hotkeys, gotchas) into the skills folder:
     <Ped Bot data>/learned_skills/<slug>/SKILL.md  (+ meta.json, transcript.txt, a few keyframes).
Learned skills are searchable, auto-injected into bot prompts when a turn matches, and listed (with delete) in the app.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

FRAME_LIMIT = 24          # keyframes read per video
VISION_BATCH = 4          # keyframes per vision call
CHUNK = 12000             # transcript characters per note-taking call
PLAYLIST_LIMIT = 25
PROMPT_BUDGET = 2600

# test hooks: model_override(prompt, images, tier) -> str ; replaces every model call
model_override: Callable[[str, list[bytes], str], str] | None = None

_jobs: dict[str, dict[str, Any]] = {}
_jlock = threading.Lock()
_cache: dict[str, Any] = {"sig": None, "skills": []}


# ---------------------------------------------------------------- folders
def skills_dir() -> Path:
    env = os.environ.get("PEDBOT_SKILLS", "").strip()
    if env:
        p = Path(env)
    else:
        try:
            import agent_config

            p = agent_config.storage_dir() / "learned_skills"
        except Exception:
            p = Path.home() / ".pedbot" / "learned_skills"
    p.mkdir(parents=True, exist_ok=True)
    return p


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:60].strip("-") or "skill"


def _skill_path(name: str) -> Path | None:
    slug = slugify(name)
    root = skills_dir()
    p = (root / slug).resolve()
    if p.parent != root.resolve() or not (p / "SKILL.md").is_file():
        return None
    return p


# ---------------------------------------------------------------- URLs
_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})")


def video_id(url: str) -> str:
    url = (url or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    m = _ID.search(url)
    return m.group(1) if m else ""


def is_playlist(url: str) -> bool:
    return bool(re.search(r"[?&]list=[A-Za-z0-9_-]+", url or "")) and ("playlist" in url or not video_id(url))


def _ffmpeg() -> str:
    try:
        import stickman_anim

        return stickman_anim.ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or ""


def _python_exe() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").is_file():
        return str(exe.parent / "python.exe")
    return sys.executable


def _pip(*pkgs: str) -> None:
    r = subprocess.run([_python_exe(), "-m", "pip", "install", "--disable-pip-version-check", *pkgs], capture_output=True, text=True,
                       timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("Could not install " + ", ".join(pkgs) + ": " + (r.stderr or r.stdout)[-300:])
    import importlib

    importlib.invalidate_caches()


def _need(module: str, package: str) -> Any:
    import importlib

    try:
        return importlib.import_module(module)
    except ImportError:
        if os.environ.get("PEDBOT_NO_PIP") == "1":
            raise
        _pip(package)
        return importlib.import_module(module)


# ---------------------------------------------------------------- network steps (mocked in tests)
def _ydl_opts(**extra: Any) -> dict[str, Any]:
    o: dict[str, Any] = {"quiet": True, "no_warnings": True, "noprogress": True}
    ff = _ffmpeg()
    if ff:
        o["ffmpeg_location"] = ff
    node = Path(__file__).resolve().parent / "node" / ("node.exe" if os.name == "nt" else "bin/node")
    if node.is_file() or shutil.which("node"):
        # recent yt-dlp needs a JavaScript runtime for YouTube; Ped Bot ships node, so use it (no deno install needed)
        o["js_runtimes"] = {"node": {"path": str(node)} if node.is_file() and os.name == "nt" else {}}
    o.update(extra)
    return o


def video_info(url: str) -> dict[str, Any]:
    yt_dlp = _need("yt_dlp", "yt-dlp")
    with yt_dlp.YoutubeDL(_ydl_opts(skip_download=True)) as ydl:
        i = ydl.extract_info(url, download=False)
    return {"id": i.get("id") or video_id(url), "title": i.get("title") or "", "channel": i.get("channel") or i.get("uploader") or "",
            "duration": int(i.get("duration") or 0), "description": (i.get("description") or "")[:3000],
            "chapters": [{"start": int(c.get("start_time") or 0), "title": c.get("title") or ""} for c in (i.get("chapters") or [])],
            "url": i.get("webpage_url") or url}


def playlist_entries(url: str, limit: int = PLAYLIST_LIMIT) -> dict[str, Any]:
    yt_dlp = _need("yt_dlp", "yt-dlp")
    with yt_dlp.YoutubeDL(_ydl_opts(skip_download=True, extract_flat="in_playlist", playlistend=limit)) as ydl:
        i = ydl.extract_info(url, download=False)
    vids = []
    for e in (i.get("entries") or [])[:limit]:
        vid = e.get("id") or ""
        if vid:
            vids.append({"id": vid, "title": e.get("title") or "", "url": f"https://www.youtube.com/watch?v={vid}"})
    return {"title": i.get("title") or "Playlist", "channel": i.get("channel") or i.get("uploader") or "", "videos": vids}


def parse_vtt(text: str) -> list[tuple[float, str]]:
    """WebVTT/SRT -> [(start_seconds, text)] with the rolling duplicates of auto captions removed."""
    out: list[tuple[float, str]] = []
    start = None
    last = ""
    for line in text.splitlines():
        m = re.match(r"\s*(\d+):(\d\d):(\d\d)[.,](\d+)\s+-->", line) or re.match(r"\s*(\d\d):(\d\d)[.,](\d+)\s+-->", line)
        if m:
            g = m.groups()
            if len(g) == 4:
                start = int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + float("0." + g[3])
            else:
                start = int(g[0]) * 60 + int(g[1]) + float("0." + g[2])
            continue
        if start is None or not line.strip() or line.strip().isdigit() or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        clean = re.sub(r"<[^>]+>", "", line).strip()
        if clean and clean != last:
            out.append((round(start, 2), clean))
            last = clean
    return out


def fetch_transcript(url: str, vid: str, work: Path, log: Callable[[str], None] = print) -> tuple[list[tuple[float, str]], str]:
    """Transcript segments and where they came from."""
    errors = []
    try:
        api = _need("youtube_transcript_api", "youtube-transcript-api")
        T = api.YouTubeTranscriptApi
        try:
            got = T().fetch(vid, languages=["en", "en-US", "en-GB", "hi"])
            segs = [(float(s.start), s.text) for s in got]
        except AttributeError:
            segs = [(float(s["start"]), s["text"]) for s in T.get_transcript(vid, languages=["en", "en-US", "en-GB", "hi"])]
        segs = [(t, re.sub(r"\s+", " ", x).strip()) for t, x in segs if x.strip()]
        if segs:
            return segs, "youtube-transcript-api"
    except Exception as exc:
        errors.append(f"transcript api: {exc}"[:160])
    try:
        yt_dlp = _need("yt_dlp", "yt-dlp")
        with yt_dlp.YoutubeDL(_ydl_opts(skip_download=True, writesubtitles=True, writeautomaticsub=True, subtitleslangs=["en.*", "en"],
                                        subtitlesformat="vtt", outtmpl=str(work / "subs.%(ext)s"))) as ydl:
            ydl.download([url])
        for f in sorted(work.glob("subs*.vtt")):
            segs = parse_vtt(f.read_text(encoding="utf-8", errors="replace"))
            if segs:
                return segs, "yt-dlp subtitles"
    except Exception as exc:
        errors.append(f"yt-dlp subs: {exc}"[:160])
    try:
        log("No captions on this video, transcribing the audio with faster-whisper (free, runs on your PC)...")
        audio = download_audio(url, work)
        fw = _need("faster_whisper", "faster-whisper")
        model = fw.WhisperModel(os.environ.get("PEDBOT_WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(audio), vad_filter=True)
        segs = [(round(float(s.start), 2), s.text.strip()) for s in segments if s.text.strip()]
        if segs:
            return segs, "faster-whisper"
    except Exception as exc:
        errors.append(f"whisper: {exc}"[:160])
    raise RuntimeError("Could not get a transcript: " + " | ".join(errors))


def download_audio(url: str, work: Path) -> Path:
    yt_dlp = _need("yt_dlp", "yt-dlp")
    with yt_dlp.YoutubeDL(_ydl_opts(format="bestaudio/best", outtmpl=str(work / "audio.%(ext)s"))) as ydl:
        ydl.download([url])
    files = [f for f in work.glob("audio.*") if f.suffix not in (".part", ".ytdl")]
    if not files:
        raise RuntimeError("audio download failed")
    return files[0]


def download_video(url: str, work: Path) -> Path:
    """<=720p single-file download (no merge needed)."""
    yt_dlp = _need("yt_dlp", "yt-dlp")
    fmt = "b[height<=720][ext=mp4]/b[height<=720]/bv*[height<=720]+ba/b"
    with yt_dlp.YoutubeDL(_ydl_opts(format=fmt, outtmpl=str(work / "video.%(ext)s"), merge_output_format="mp4")) as ydl:
        ydl.download([url])
    files = [f for f in work.glob("video.*") if f.suffix not in (".part", ".ytdl")]
    if not files:
        raise RuntimeError("video download failed")
    return files[0]


# ---------------------------------------------------------------- keyframes
def keyframes(video: Path, out: Path, limit: int = FRAME_LIMIT, threshold: float = .3) -> list[tuple[float, Path]]:
    """ffmpeg scene detection -> up to limit JPEGs with their times. Pads with evenly spaced frames if the video barely changes."""
    ff = _ffmpeg()
    if not ff:
        raise RuntimeError("ffmpeg not found (pip install imageio-ffmpeg)")
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("kf_*.jpg"):
        f.unlink()
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", str(video), "-vf", f"select='gt(scene,{threshold})',showinfo,scale='min(1280,iw)':-2",
                        "-fps_mode", "vfr", "-q:v", "3", str(out / "kf_%04d.jpg")], capture_output=True, text=True, timeout=3600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    times = [float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    files = sorted(out.glob("kf_*.jpg"))
    frames = list(zip(times, files)) if len(times) == len(files) else [(float(i), f) for i, f in enumerate(files)]
    dur = _duration(ff, video)
    if len(frames) < 4 and dur > 0:
        for k in range(6):
            t = dur * (k + .5) / 6
            p = out / f"kf_even_{k}.jpg"
            subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2",
                            "-q:v", "3", str(p)], capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if p.is_file():
                frames.append((round(t, 2), p))
        frames.sort()
    if len(frames) > limit:
        keep = {round(i * (len(frames) - 1) / (limit - 1)) for i in range(limit)}
        for i, (_, f) in enumerate(frames):
            if i not in keep:
                f.unlink(missing_ok=True)
        frames = [fr for i, fr in enumerate(frames) if i in keep]
    return frames


def _duration(ff: str, video: Path) -> float:
    r = subprocess.run([ff, "-hide_banner", "-i", str(video)], capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


# ---------------------------------------------------------------- models (free)
def _model(prompt: str, images: list[bytes] | None = None, tier: str = "text") -> str:
    if model_override is not None:
        return str(model_override(prompt, images or [], tier) or "")
    if images:
        import llm

        return llm.text(prompt, images, model="gemini-3.5-flash-lite")
    import project_builder

    last: Exception | None = None
    for attempt in range(4):
        try:
            return project_builder.ask_once(prompt, "plan" if tier == "skill" else "quick")[0]
        except project_builder.RateLimited as exc:
            last = exc
            time.sleep([10, 30, 60, 120][attempt])
    raise RuntimeError(f"free models busy: {last}")


def _ts(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def read_frames(frames: list[tuple[float, Path]], title: str, log: Callable[[str], None] = print) -> list[str]:
    """What the free vision model reads off each batch of keyframes (settings, values, menus, hotkeys)."""
    notes: list[str] = []
    if os.environ.get("PEDBOT_NO_VISION") == "1" and model_override is None:
        return notes
    for i in range(0, len(frames), VISION_BATCH):
        batch = frames[i:i + VISION_BATCH]
        stamps = ", ".join(_ts(t) for t, _ in batch)
        prompt = (f"These are keyframes (at {stamps}) from the tutorial video '{title}'. Read ONLY what is visible on screen that a learner "
                  "must copy: app/panel names, menu paths, exact setting names and values, numbers in fields, checkboxes, node names, "
                  "shortcut keys shown, code shown. One short line per fact, prefixed with the timestamp. Say 'nothing useful' if empty.")
        try:
            txt = _model(prompt, [p.read_bytes() for _, p in batch], "vision").strip()
            if txt and "nothing useful" not in txt.lower()[:40]:
                notes.append(txt)
        except Exception as exc:
            log(f"Vision read skipped for {stamps}: {str(exc)[:120]}")
    return notes


def _transcript_text(segs: list[tuple[float, str]]) -> str:
    lines, cur, cur_t = [], [], None
    for t, x in segs:
        if cur_t is None:
            cur_t = t
        cur.append(x)
        if sum(len(c) for c in cur) > 280:
            lines.append(f"[{_ts(cur_t)}] " + " ".join(cur))
            cur, cur_t = [], None
    if cur:
        lines.append(f"[{_ts(cur_t or 0)}] " + " ".join(cur))
    return "\n".join(lines)


def take_notes(info: dict[str, Any], transcript: str, frame_notes: list[str], log: Callable[[str], None] = print) -> str:
    """Long transcripts are read in chunks; each chunk -> step-by-step notes with exact values."""
    chunks = [transcript[i:i + CHUNK] for i in range(0, len(transcript), CHUNK)] or [""]
    notes = []
    for n, ch in enumerate(chunks, 1):
        if len(chunks) > 1:
            log(f"Reading transcript part {n}/{len(chunks)}...")
        prompt = (f"Tutorial: '{info.get('title', '')}' by {info.get('channel', '')}. Transcript part {n}/{len(chunks)}:\n{ch}\n\n"
                  "Write compact study notes a learner can follow without the video: numbered steps in order with timestamps, every exact "
                  "setting name and value, menu path, hotkey, file/asset name and command mentioned, plus warnings and common mistakes. "
                  "No filler, no intro.")
        notes.append(_model(prompt, None, "notes").strip())
    if frame_notes:
        notes.append("On-screen details read from keyframes:\n" + "\n".join(frame_notes))
    return "\n\n".join(x for x in notes if x)


def compose_skill(name: str, info: dict[str, Any], notes: str, extra_videos: list[dict[str, Any]] | None = None) -> str:
    src = info.get("url", "")
    chap = "\n".join(f"- {_ts(c['start'])} {c['title']}" for c in info.get("chapters") or [])
    prompt = (f"Turn these notes into a reusable skill file for an assistant that will help Pedro do this himself later.\n"
              f"Skill name: {name}\nSource: {info.get('title', '')} by {info.get('channel', '')} ({src})\n"
              + (f"Chapters:\n{chap}\n" if chap else "") + f"Notes:\n{notes[:60000]}\n\n"
              "Write Markdown exactly in this shape:\n---\nname: <kebab-case-name>\ndescription: Use when <the situations this skill is for, "
              "naming the app/tool and the result>.\n---\n# <Title>\nSource line (title, channel, link).\n## What you will make\n## Before you "
              "start (versions, files, settings)\n## Steps (numbered; each with the exact settings, values, menu paths and hotkeys; "
              "timestamps in brackets)\n## Exact settings and hotkeys (a table: setting | value | where)\n## Gotchas and fixes\n## Quick "
              "checklist\nKeep every exact number. Do not invent values that are not in the notes.")
    md = _model(prompt, None, "skill").strip()
    md = re.sub(r"^\s*```(?:markdown|md)?\s*\n|\n\s*```\s*$", "", md)
    if not md.lstrip().startswith("---"):
        md = fallback_skill(name, info, notes) if not md else (f"---\nname: {slugify(name)}\ndescription: Use when following "
                                                                  f"{info.get('title', name)}.\n---\n" + md)
    return md


def fallback_skill(name: str, info: dict[str, Any], notes: str) -> str:
    """No model answered: still save something useful (chapters + raw notes)."""
    chap = "\n".join(f"{i}. [{_ts(c['start'])}] {c['title']}" for i, c in enumerate(info.get("chapters") or [], 1))
    return (f"---\nname: {slugify(name)}\ndescription: Use when following {info.get('title', name)} by {info.get('channel', '')}.\n---\n"
            f"# {info.get('title', name)}\nSource: {info.get('title', '')} - {info.get('channel', '')} ({info.get('url', '')})\n\n"
            + (f"## Steps (chapters)\n{chap}\n\n" if chap else "") + f"## Notes\n{notes[:20000]}\n")


# ---------------------------------------------------------------- the learn pipeline
def _learn_video(url: str, work: Path, job: dict[str, Any], log: Callable[[str], None], frames_dir: Path) -> tuple[dict[str, Any], str, str, int]:
    vid = video_id(url)
    job["stage"] = "info"
    info = video_info(url)
    log(f"Video: {info.get('title', vid)} ({_ts(info.get('duration', 0))})")
    job["stage"] = "transcript"
    segs, source = fetch_transcript(url, vid or info.get("id", ""), work, log)
    transcript = _transcript_text(segs)
    log(f"Transcript: {len(segs)} lines from {source}")
    frame_notes: list[str] = []
    nframes = 0
    if os.environ.get("PEDBOT_SKILL_NO_VIDEO") != "1":
        try:
            job["stage"] = "download"
            log("Downloading the video (720p max) for keyframes...")
            video = download_video(url, work)
            job["stage"] = "keyframes"
            frames = keyframes(video, frames_dir)
            nframes = len(frames)
            log(f"Keyframes: {nframes} scene changes")
            job["stage"] = "vision"
            frame_notes = read_frames(frames, info.get("title", ""), log)
            log(f"On-screen notes from {len(frame_notes)} batches")
            video.unlink(missing_ok=True)
        except Exception as exc:
            log(f"Keyframes skipped: {str(exc)[:160]}")
    job["stage"] = "notes"
    notes = take_notes(info, transcript, frame_notes, log)
    return info, transcript, notes, nframes


def learn(url: str, name: str = "", max_videos: int = PLAYLIST_LIMIT, job: dict[str, Any] | None = None,
          log: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Blocking: learn a video or playlist into skills_dir()/<slug>/SKILL.md. Returns the saved skill."""
    job = job if job is not None else {"log": []}
    log = log or (lambda m: job["log"].append(m))
    url = (url or "").strip()
    if not url or not (video_id(url) or is_playlist(url)):
        raise ValueError("Send a YouTube video or playlist link.")
    tmp = skills_dir() / ".work" / time.strftime("%Y%m%d-%H%M%S")
    tmp.mkdir(parents=True, exist_ok=True)
    frames_dir = tmp / "frames"
    try:
        sources: list[dict[str, Any]] = []
        if is_playlist(url):
            pl = playlist_entries(url, max(1, int(max_videos or PLAYLIST_LIMIT)))
            log(f"Playlist: {pl['title']} ({len(pl['videos'])} videos)")
            parts, transcripts, nfr = [], [], 0
            for i, v in enumerate(pl["videos"], 1):
                if job.get("cancel"):
                    raise RuntimeError("stopped")
                log(f"Video {i}/{len(pl['videos'])}: {v['title']}")
                job["progress"] = f"{i}/{len(pl['videos'])}"
                w = tmp / f"v{i:02d}"
                w.mkdir(exist_ok=True)
                try:
                    info, tr, notes, n = _learn_video(v["url"], w, job, log, frames_dir / f"v{i:02d}")
                    parts.append(f"### Video {i}: {info.get('title')} ({info.get('url')})\n{notes}")
                    transcripts.append(f"# Video {i}: {info.get('title')}\n{tr}")
                    sources.append({k: info.get(k) for k in ("title", "url", "channel", "duration")})
                    nfr += n
                except Exception as exc:
                    log(f"Skipped video {i}: {str(exc)[:160]}")
            if not parts:
                raise RuntimeError("No video in the playlist could be read.")
            info = {"title": pl["title"], "channel": pl["channel"], "url": url, "chapters": [], "duration": sum(s.get("duration") or 0 for s in sources)}
            notes, transcript, nframes = "\n\n".join(parts), "\n\n".join(transcripts), nfr
        else:
            info, transcript, notes, nframes = _learn_video(url, tmp, job, log, frames_dir)
            sources.append({k: info.get(k) for k in ("title", "url", "channel", "duration")})
        job["stage"] = "writing"
        title = name.strip() or info.get("title") or "YouTube skill"
        log("Writing the skill file...")
        try:
            md = compose_skill(title, info, notes)
        except Exception as exc:
            log(f"Model busy, saving notes-only skill: {str(exc)[:120]}")
            md = fallback_skill(title, info, notes)
        m = re.search(r"^name:\s*(.+)$", md, re.M)
        slug = slugify(name.strip() or (m.group(1) if m else title))
        dest = skills_dir() / slug
        if dest.exists() and not name.strip():
            k = 2
            while (skills_dir() / f"{slug}-{k}").exists():
                k += 1
            dest = skills_dir() / f"{slug}-{k}"
            md = re.sub(r"^name:\s*.+$", f"name: {dest.name}", md, count=1, flags=re.M)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "SKILL.md").write_text(md.rstrip() + "\n", encoding="utf-8")
        (dest / "transcript.txt").write_text(transcript, encoding="utf-8")
        kept = 0
        if frames_dir.is_dir():
            (dest / "frames").mkdir(exist_ok=True)
            for f in sorted(frames_dir.rglob("kf_*.jpg"))[:12]:
                shutil.copy2(f, dest / "frames" / f"{f.parent.name}_{f.name}" if f.parent != frames_dir else dest / "frames" / f.name)
                kept += 1
        meta = {"name": dest.name, "title": title, "source": url, "videos": sources, "created": time.strftime("%Y-%m-%d %H:%M"),
                "keyframes": nframes, "description": _description(md)}
        (dest / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        _cache["sig"] = None
        log(f"Saved skill '{dest.name}' to {dest}")
        return {"ok": True, "name": dest.name, "path": str(dest / "SKILL.md"), "title": title, "videos": len(sources), "keyframes": nframes,
                "description": meta["description"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _description(md: str) -> str:
    m = re.search(r"^description:\s*(.+)$", md, re.M)
    return m.group(1).strip()[:300] if m else ""


def start_learn(url: str, name: str = "", max_videos: int = PLAYLIST_LIMIT) -> dict[str, Any]:
    if not (video_id(url) or is_playlist(url)):
        return {"ok": False, "error": "That is not a YouTube video or playlist link."}
    jid = time.strftime("%H%M%S") + f"-{len(_jobs) + 1}"
    job: dict[str, Any] = {"id": jid, "url": url, "status": "running", "stage": "starting", "log": [], "started": time.time()}
    with _jlock:
        _jobs[jid] = job

    def work():
        try:
            res = learn(url, name, max_videos, job)
            job.update(status="done", result=res)
        except Exception as exc:
            job.update(status="failed", error=str(exc)[:500])
            job["log"].append("Failed: " + str(exc)[:300])
    threading.Thread(target=work, daemon=True, name=f"learn-{jid}").start()
    return {"ok": True, "job": jid, "message": "Learning from the video in the background (transcript, keyframes, on-screen settings, "
                                               "then the skill file). Check learned_skill_status."}


def job_status(job: str = "") -> dict[str, Any]:
    with _jlock:
        jobs = list(_jobs.values())
    if not jobs:
        return {"ok": True, "status": "none", "message": "No skill is being learned right now."}
    j = next((x for x in jobs if x["id"] == job), jobs[-1]) if job else jobs[-1]
    out = {k: j.get(k) for k in ("id", "url", "status", "stage", "progress", "error") if j.get(k) is not None}
    out["log"] = j["log"][-8:]
    if j.get("result"):
        out["result"] = j["result"]
    last = j["log"][-1] if j["log"] else "Starting..."
    out["message"] = (f"Saved: {j['result']['name']} ({j['result']['path']})" if j.get("result")
                      else ("Failed: " + str(j.get("error", ""))) if j.get("status") == "failed" else f"[{j.get('stage', '')}] {last}")
    return {"ok": True, **out}


# ---------------------------------------------------------------- library: list / read / delete / search
def list_skills() -> list[dict[str, Any]]:
    out = []
    for d in sorted(skills_dir().iterdir()):
        if not d.is_dir() or d.name.startswith(".") or not (d / "SKILL.md").is_file():
            continue
        meta: dict[str, Any] = {}
        try:
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        except Exception:
            pass
        md = (d / "SKILL.md").read_text(encoding="utf-8", errors="replace")
        out.append({"id": d.name, "name": d.name, "title": meta.get("title") or d.name, "description": meta.get("description") or _description(md),
                    "source": meta.get("source", ""), "created": meta.get("created", ""), "videos": len(meta.get("videos") or []) or 1,
                    "path": str(d / "SKILL.md")})
    return out


def read_skill(name: str) -> dict[str, Any]:
    p = _skill_path(name)
    if not p:
        return {"ok": False, "error": f"No learned skill called '{name}'."}
    md = (p / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    return {"ok": True, "name": p.name, "path": str(p / "SKILL.md"), "content": md, "text": md}


def delete_skill(name: str) -> dict[str, Any]:
    p = _skill_path(name)
    if not p:
        return {"ok": False, "error": f"No learned skill called '{name}'."}
    shutil.rmtree(p)
    _cache["sig"] = None
    return {"ok": True, "deleted": p.name}


_STOP = set("a an and are as at be but by can do for from how i in is it me my of on or so the this to was we what when with you your use "
            "using want make video tutorial please help".split())


def _tok(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9][a-z0-9+#.]*", (text or "").lower()) if w not in _STOP and len(w) > 1]


def _load() -> list[dict[str, Any]]:
    root = skills_dir()
    files = sorted(root.glob("*/SKILL.md"))
    sig = tuple((str(f), f.stat().st_mtime) for f in files)
    if sig == _cache["sig"]:
        return _cache["skills"]
    skills = []
    for f in files:
        md = f.read_text(encoding="utf-8", errors="replace")
        body = re.sub(r"^---.*?---\s*", "", md, flags=re.S)
        secs = re.split(r"(?m)^(?=##?\s)", body)
        chunks = []
        for s in secs:
            s = s.strip()
            if not s:
                continue
            head = s.splitlines()[0].lstrip("# ").strip()
            for i in range(0, len(s), 1600):
                chunks.append({"heading": head, "text": s[i:i + 1600], "tokens": set(_tok(s[i:i + 1600]))})
        desc = _description(md)
        skills.append({"name": f.parent.name, "desc": desc, "key": set(_tok(f.parent.name.replace("-", " ") + " " + desc)), "chunks": chunks})
    _cache.update(sig=sig, skills=skills)
    return skills


def search(query: str, limit: int = 4) -> list[dict[str, Any]]:
    q = set(_tok(query))
    if not q:
        return []
    hits = []
    for s in _load():
        key_hit = len(q & s["key"])
        for c in s["chunks"]:
            score = len(q & c["tokens"]) + 2.5 * key_hit
            if score > 0:
                hits.append({"skill": s["name"], "heading": c["heading"], "text": c["text"], "score": round(score, 2), "key": key_hit})
    hits.sort(key=lambda h: -h["score"])
    out, per = [], {}
    for h in hits:
        if per.get((h["skill"], h["heading"])):
            continue
        per[(h["skill"], h["heading"])] = 1
        out.append(h)
        if len(out) >= limit:
            break
    return out


def for_prompt(text: str, budget: int = PROMPT_BUDGET) -> str:
    """Relevant learned-skill sections for this turn ('' when nothing really matches)."""
    try:
        hits = search(text, 6)
    except Exception:
        return ""
    hits = [h for h in hits if h["key"] >= 2 or (h["key"] >= 1 and h["score"] >= 5.5)]
    if not hits:
        return ""
    parts, used = [], 0
    for h in hits:
        piece = f"[{h['skill']} / {h['heading']}]\n{h['text']}"
        if used + len(piece) > budget:
            piece = piece[:max(0, budget - used)]
        if piece:
            parts.append(piece)
            used += len(piece)
        if used >= budget:
            break
    return ("Learned skills (Pedro taught you these from YouTube; follow their exact steps and settings, and read the whole file with "
            "learned_skill_read when needed):\n" + "\n\n".join(parts))


# ---------------------------------------------------------------- tools + API
def learn_skill_from_youtube(url: str, name: str = "", max_videos: int = PLAYLIST_LIMIT) -> dict[str, Any]:
    return start_learn(url, name, max_videos)


def learned_skill_status(job: str = "") -> dict[str, Any]:
    return job_status(job)


def learned_skills_list(query: str = "") -> dict[str, Any]:
    items = list_skills()
    if query:
        names = {h["skill"] for h in search(query, 20)}
        items = [i for i in items if i["name"] in names]
    return {"ok": True, "folder": str(skills_dir()), "skills": items, "count": len(items)}


def learned_skill_read(name: str) -> dict[str, Any]:
    return read_skill(name)


def learned_skill_delete(name: str) -> dict[str, Any]:
    return delete_skill(name)


def dispatch(data: dict[str, Any]) -> dict[str, Any]:
    a = str((data or {}).get("action") or "list")
    try:
        if a == "learn":
            return start_learn(str(data.get("url") or ""), str(data.get("name") or ""), int(data.get("max_videos") or PLAYLIST_LIMIT))
        if a == "job":
            return job_status(str(data.get("job") or ""))
        if a == "list":
            return learned_skills_list(str(data.get("query") or ""))
        if a == "read":
            return read_skill(str(data.get("name") or data.get("id") or ""))
        if a == "delete":
            return delete_skill(str(data.get("name") or data.get("id") or ""))
        if a == "search":
            return {"ok": True, "hits": [{k: h[k] for k in ("skill", "heading", "text")} for h in search(str(data.get("query") or ""), 6)]}
        return {"ok": False, "error": f"unknown action {a}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:400]}


DECLARATIONS = [
    {"name": "learn_skill_from_youtube",
     "description": "Learn a reusable skill from a YouTube tutorial video or playlist: reads the transcript, pulls keyframes, reads on-screen "
                    "settings with a free vision model and saves a SKILL.md (steps, exact settings, hotkeys) to the learned skills folder. "
                    "Runs in the background; check learned_skill_status. Use when Pedro sends a tutorial or course link to learn.",
     "parameters": {"type": "object", "properties": {
         "url": {"type": "string", "description": "YouTube video or playlist link."},
         "name": {"type": "string", "description": "Optional skill name."},
         "max_videos": {"type": "integer", "description": "Playlist limit (default 25)."}}, "required": ["url"]}},
    {"name": "learned_skill_status", "description": "Progress of a learn_skill_from_youtube job (stage, log, saved skill).",
     "parameters": {"type": "object", "properties": {"job": {"type": "string"}}, "required": []}},
    {"name": "learned_skills_list", "description": "List the skills learned from YouTube (optionally filtered by a search query).",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": []}},
    {"name": "learned_skill_read", "description": "Read a learned skill's full SKILL.md before following it.",
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "learned_skill_delete", "description": "Delete a learned skill. Only when Pedro clearly asks to delete that skill.",
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
]
TOOLS = {"learn_skill_from_youtube": learn_skill_from_youtube, "learned_skill_status": learned_skill_status,
         "learned_skills_list": learned_skills_list, "learned_skill_read": learned_skill_read, "learned_skill_delete": learned_skill_delete}
