## 1.9.7-test - Freebuff MCP bridge

- New: local MCP server (`pedbot_mcp.py`, or `main.py --mcp`, or `Ped Bot MCP.cmd`) so Freebuff Desktop / Buffy (Settings > MCP > This computer) can use this PC through Ped Bot.
- PC control tools: take_screenshot (PNG + sizes), click, double_click, right_click, move_mouse, drag, scroll, type_text, press_key, hotkey, list_windows, focus_window, open_app, list_directory, read_file, write_file, get_pc_status. Coordinates are physical screen pixels.
- Ped Bot tools: list_bots, ask_bot, list_groups, send_group_message, read_chat_history, pedbot_memory, pedbot_skills (learned skills, Project Builder, Studio, Lab, Screen Tutor, bot skills), pedbot_routines, send_telegram, run_command (Ped Bot terminal rules).
- Safety: Pause all (safe mode) and a stop switch file (`mcp_stop.flag`, or Settings > Updates > "Stop Freebuff control") block every action; corner failsafe stays on; passwords/keys/card numbers are never typed; secret files (.env, keys) are refused; nothing is deleted.
- Settings > Updates shows a "Freebuff on this PC" card with the ready-to-paste config and a Copy button. Setup: FREEBUFF_MCP.md.
- Tests: tests/test_mcp_bridge.py (16).

# Changelog

## 1.9.6 - Ped Bot builds apps like the assistant does, plus 3D, stickman fights and Learn from YouTube

- New: Project Builder (menu: Project Builder, or ask any coding bot). Big apps with many files get their own folder (Documents\PedBot Projects\<name>) and a PLAN.md (milestones, files, packages) that you approve first. Then it builds one milestone at a time: write the files, run the checks and tests, read the errors, fix, tick the milestone and save a checkpoint (git, or snapshots without git). It keeps PROJECT_MAP.md and PROGRESS.md so the small free models only see the files they need. Stop, Resume (also after a restart), Undo the last milestone and Revise plan. Free models only, with a wait-and-retry when they are busy. Templates: desktop app (Tkinter/PySide), web app (Flask/FastAPI, static, Electron), 2D game (Pygame), 3D game (Ursina), 3D web (three.js) and 3D viewer.
- New: 3D apps and games. Knowledge and tested examples for Ursina (default for games), Panda3D with PBR, Pygame + ModernGL/PyOpenGL, Blender bpy scripts (through run_blender_task) and three.js. Full quality by default: PBR materials, real-time shadows, bloom/SSAO, detailed models, high FPS. A performance mode is there if a game runs slow. 3D builds are checked with a screenshot (blank or black frames are caught and fixed).
- New: Stickman Animator (make_stickman_animation, and a Stickman Animator bot template). Alan Becker style fights from a one-line brief or a beat script: eased camera, emotional close-ups, punch-ins, expressive faces, combos, dodges and a slow-motion finisher. Slow motion is made by rendering extra frames; playback is never sped up. Music and hits are mixed to -14 LUFS. Output is 1080x1920 at 60 fps with a thumbnail. skia-python and imageio-ffmpeg (which brings ffmpeg) are installed with Ped Bot and on first use if missing.
- New: Learn from YouTube (menu: Learned skills, or send a link and say learn this). Ped Bot reads the transcript (YouTube captions, yt-dlp subtitles, or faster-whisper on the audio), pulls key frames with ffmpeg scene detection, reads on-screen settings and hotkeys with a free vision model and saves a SKILL.md with steps, exact settings, hotkeys and gotchas. Playlists become one combined skill. Learned skills are searchable, added to a bot's notes automatically when a message matches, and can be viewed or deleted.
- Tests: tests/test_project_builder.py (26), tests/test_3d_knowledge.py (12), tests/test_stickman.py (7, including a real 1080x1920 60 fps render checked for size, fps, audio and loudness) and tests/test_learned_skills.py (8, mocked network and models, real ffmpeg key frames). No new failures in the existing suite.

## 1.9.5 - Python knowledge: Ped Bot can code like the assistant

- New: a Python knowledge pack saved on the PC (python_guides/, 34 topic files, about 130 KB, works offline, free). Core language, standard library, pip/venv on Windows, debugging playbook (error -> cause -> fix), pytest, performance, pandas / numpy / matplotlib / Excel / SQL from Python, requests and scheduling, PC automation, tkinter and Flask, PyInstaller, class exercises, best practices, Pedro's preferences (short natural class answers, subqueries not JOINs, free tools only), plus four worked end-to-end examples that were run and checked (CSV script with tests, pandas analysis with chart and Excel, Tkinter expense tracker, Flask notes app).
- New: the working method for code (coding_method): understand and read first, short plan, complete runnable files (no placeholders), run it, read the traceback, fix, rerun, test edge cases, check UIs with a screenshot, small focused changes, short report with file paths. It is part of the system prompt, the code engineer, the self-heal rewriter and the App Builder prompts.
- New: when a message is about Python or code, the 1 to 4 most relevant sections (about 1-4 KB, keyword scoring, no model call) are added to the bot's prompt, on Gemini, the Groq backup and the fast chat path. Other messages get nothing, so free-model context is not wasted. Bots can also call python_guide, python_knowledge_search and python_run_check.
- New: python_run_check runs a script (or pytest, or only a compile check) and returns the exit code, output, the traceback line with the code around it, and the known fix from the playbook, so the write -> run -> fix loop closes inside every coding bot (single bots, bot groups, the team coder, code_engineer).
- New: "Python Coder" bot template. Notes you add as .md files in the python_knowledge folder of the Ped Bot storage are searched too.
- Tests: tests/test_python_knowledge.py (36). No new failures in the existing suite (the same 59 Windows-only failures on Linux).

## 1.9.4-test - No more sign-out on a slow connection

- Fix: on a slow or flaky connection the app sent you back to the sign-in page. Root cause: the PC checked your sign-in with Supabase on every request (12 s limit, no retry). Any timeout, offline moment or Supabase 5xx was answered as "Please sign in" (401). The window then deleted the saved session and showed the sign-in screen.
- Now only a definite answer signs you out: Supabase rejecting the refresh token (or a 401 that a token refresh can't fix), or you tapping Log out. Timeouts, offline and 5xx keep the session.
- The PC remembers a sign-in it already checked. If Supabase is unreachable it keeps working (up to 7 days on the PC itself). Checks have longer timeouts (25 s) and a retry.
- A small "Slow connection, retrying…" / "You are offline" banner shows while Ped Bot retries (2, 4, 8, 15, 30 s). The screens reload by themselves when the connection is back.
- Phone: the password-on-open rule stays. A slow network during unlock now says "Slow connection, retrying…" and retries by itself instead of failing. An expired sign-in opens the password screen for your account, never sign up. Longer network timeouts (20 s connect / 30 s read).
- Pro stays Pro on a slow network: the plan is read from this PC, and a failed "Restore purchase" check never downgrades it.

## 1.9.3-test - Projects fixed, plus a polish pass

- Fix: opening a project no longer shows a blank page. A new project now shows a project card with its name, goal, team and quick buttons (Edit project, Plan the next steps, What's the status?).
- Fix: creating a project works on Free (1 project included) and Pro (unlimited). Free gets a clear message and the upgrade page for a 2nd project instead of a silent failure.
- New: Projects page on phone and PC, with the list, "+ New project", Edit, and an empty state. PC Projects used to scroll a hidden sidebar.
- Fix: Studio App factory waited 0 seconds and said "done, 0 files". It now follows the real build, shows live steps, and gives an "Open app" link served from /builds/<name>/ (safe: only files inside that build).
- Fix: Gemini 503 / busy. The whole turn retries after 3, 8 and 15 s, and any partial text from the failed try is cleared, so you never see "PONG" and then "busy".
- Fix: the female 3D avatar loads reliably. Clicks while loading are queued, there is a "still loading" note, a Retry / other-avatar fallback, and the other model preloads.
- Fix (phone): the Ped Bot face no longer overlaps the Connectors search box. The Connectors and Routines pages are full-screen and opaque.
- Fix (phone): the Live PC screen gets its own full-screen layout. Its controls no longer collide with the app header and bottom bar.
- Fix (PC): Model, Chat history and Memory in the menu did nothing. They now open the model picker, history and memory.
- Fix: Usage shows readable rows instead of raw JSON. Users shows a friendly note instead of a raw red error.
- Polish: one "Answered by <model>" chip per reply instead of a "switched to" chip for every model switch.

## 1.9.2-test - Pro fixes from the full test pass

- Fix: the upgrade page no longer pops up by itself on Free when the app starts or when you open any menu item. Studio's background call check used to trigger it.
- Fix: duplicating a bot from the More menu no longer gets around the 2-bot Free limit. The limit now applies to every way a bot is made.
- Tests: the groups picture test now uses the current avatar shapes. The older suites run as Pro (`tests/conftest.py`). New tests cover the bot and automation limits.

## 1.9.1-test - Ped Bot Pro (freemium, Razorpay TEST mode)

- **Bring your own key stays.** All AI still runs on your own Gemini key, on Free and Pro.
- **Free:** core chat, 2 bots, 1 automation, themes Grok Dark / Grok Light / Aurora.
- **Pro (Rs 199/month or Rs 1,499/year):** unlimited bots and automations, 3D avatars (male + female), all themes + custom colours, group chats, YouTube autopilot, Studio, Lab, Pro tools (Batch 2).
- New **Upgrade to Pro** page (PC account menu + phone apps grid), lock icons on Pro features, **Restore purchase**.
- Razorpay Checkout in **test mode only** (`RAZORPAY_KEY_ID=rzp_test_...` in `.env`; live keys refused). Optional `RAZORPAY_KEY_SECRET` on the PC creates orders and checks signatures. Dev **Simulate purchase** button (`PEDBOT_DEV_SIMULATE=0` hides it).
- Entitlement saved locally and, when signed in, in Supabase `pb_entitlements` (anon key + your JWT, RLS: own row only). Run `supabase/entitlements.sql` once. `supabase/functions/razorpay-verify` is a template for live payments (not deployed).
- Existing bots, groups and routines keep working; only new ones are limited on Free. The 1.9.0 "Pro" page is renamed **Pro tools**.

## 1.9.0-test (Batch 2)

- Phone control: Android AccessibilityService with Allow/Stop bubble, red STOP, banking/password/payment block.
- PC autopilot: screenshot → Gemini vision → click/type; step Allow by default; Ctrl+Shift+Esc+P / corner stop; logs in Documents\Ped Bot Logs.
- Long-term memory: per-bot local vector store, top 5 facts in replies, Memory page with edit/delete/export.
- Team tasks: planner / workers / checker, max 3 retries, live progress board, who-did-what.
- Real voice clone (PC): Piper or XTTS if installed, Lab › My voice consent required, else closest Gemini voice.
- Live video avatar: OBS Virtual Camera + optional VB-Cable, Speak for me / Q&A approve, always-on “AI assistant” label.
- Self-coding skills: sandbox test, Approve to go live, Disable and Undo, no system folders or secrets.
- Hey Ped + smart home: music links, volume/lock/apps/timers, optional local Home Assistant, phone listener pauses below 20% battery.
- Income bots: public job boards + RSS, draft proposals (you send them), local earnings tracker.
- Pro page on PC menu and phone apps grid. Risky tools default OFF in Settings › Advanced.
