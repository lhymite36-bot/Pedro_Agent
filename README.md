<p align="center"><img src="docs/icon.png" width="120" alt="Ped Bot icon"></p>

# Ped Bot

*(formerly Pedro_Agent — same app, same repo; upgrading keeps your chats, bots and settings and replaces the old app.)*

Your own AI assistant for Windows. Chat or talk to it, let it work on your PC, make custom bots and put them in group chats, and reach it from your phone. You only need a free Gemini API key.

<p align="center">
  <a href="https://github.com/lhymite36-bot/Pedro_Agent/releases/download/v1.5.10-windows/PedBot-Setup-1.5.10.exe"><img alt="Download for Windows" src="https://img.shields.io/badge/Download%20for%20Windows-PedBot--Setup--1.5.10.exe-5b6cff?style=for-the-badge&logo=windows"></a>
  &nbsp;
  <a href="https://github.com/lhymite36-bot/Pedro_Agent/releases/download/android-v1.5.10/PedBot-1.5.10.apk"><img alt="Android app" src="https://img.shields.io/badge/Android%20app-APK%201.5.10-3ad29f?style=for-the-badge&logo=android"></a>
</p>

![Group chat](docs/group-picture-chat.png)

## Set up in 3 steps

1. **Download and run** `PedBot-Setup-1.5.10.exe` (button above). No admin rights needed. If Windows SmartScreen warns you, click *More info → Run anyway* (the installer is not code-signed).
2. **Wait for setup.** It installs Python 3.12 if you don't have it, then the packages (a few minutes, needs internet). It adds *Ped Bot* to your Desktop and Start menu.
3. **Open Ped Bot and paste your free Gemini API key** (get one at https://aistudio.google.com/apikey). Telegram is optional. Keys are saved only in the `.env` file on your PC.

## Connect your phone

1. On your PC open **Ped Bot › Settings › Connect phone** and switch it **on**. The first time it asks to download Cloudflare's free `cloudflared` tool. Click *Allow download*.
2. Create an account in the Ped Bot window (email and password). That is the same sign-in the phone uses.
3. **Had the old phone app? Uninstall it once first** — this APK is signed with a new key, so Android won't install it over the old one. Then install the [Android app (APK)](https://github.com/lhymite36-bot/Pedro_Agent/releases/download/android-v1.5.10/PedBot-1.5.10.apk) on your phone. Allow "install unknown apps" for your browser when Android asks.
4. Open the app and sign in with the **same email and password**. It finds your PC. You do not paste a Cloudflare link. **Use a PC link instead** is only a backup.

The phone UI is the same Grok-styled chat as the Windows window. Keep Ped Bot running on the PC.

![Connect phone](docs/connect-phone.png)

## What you get

- **Undo** the last file the agent wrote. Settings → Undo, or say "undo that". It puts the previous copy back, or removes a file it just created. If you changed that file afterwards, it leaves it alone. Secret files are never copied into the undo history.
- **1.5.10 — Grok UI + accounts:** the Windows window and the phone app share the same Grok-styled chat. Sign in with email and password (Supabase). The phone finds this PC from that account, so you skip pasting a Cloudflare link.
- **1.4.14 — Ped Bot:** new name and icon. Phone mirrors the PC live (same chats, steps, cards, reactions; reconnects and catches up). Pause all / Safe mode on PC and phone. Taught tasks have no length limit (200+ steps) and replay every step with progress. Bots look before acting: they read app controls by name (UI Automation) or page text, act only on what they see, check each click and typed value landed, and report what changed. Fewer made-up “done” claims, no doubled or raw protocol text, one approval per action, and routines ask first. Blender expert mode with the official Manual and Python API (downloaded on first use for your Blender version). Update check with SHA-256 verification, local crash reports, and one-time Google sign-ins (YouTube, Gmail, Drive) in Settings › Connections & updates. Larger Live PC window. Gmail falls back to port 465 when 587 drops.
- **1.4.13:** several bots can work at once, each with a small named pointer. Connectors, message times, reply-to a chosen chat, a larger Live PC on the phone, camera recording, avatar conversation, and extra free model keys (OpenRouter, Cerebras, NVIDIA) when Gemini is out. Bots run only while Ped Bot is open.
- Chat and voice assistant that can work on your PC. Risky actions (delete, pay, send, shut down…) ask you first.
- **Multi-step tasks, end to end**: ask for things like "read the assignment in Chrome, do it in Power BI, make a PDF with screenshots and send it to a classmate on WhatsApp". It plans a live checklist, works in your apps (Store apps too), checks each step on screen with vision and retries, takes real screenshots, builds a PDF or Word file on your Desktop, and stages WhatsApp Web messages (it checks the contact name and **asks before sending**). Finished tasks can be saved as reusable routines. It refuses graded tests and exams. Works from chat, voice, the phone app and Telegram.
- **Custom bots** with their own role, colour, avatar, tools and scheduled tasks.
- **Groups that run projects**: put bots in a room with a purpose. The leader plans, assigns each step to a member (`ASSIGN @writer: …`), the member does it for real with its tools, and the leader reviews and continues until it posts **PROJECT DONE** with a summary and the full path of every file. Live status shows who is working on what; **Stop** halts it. A safety limit (40 turns / 30 minutes, `groups:` in `rules.yaml`) pauses and asks you to continue. Sends, deletes and purchases still wait for your yes.
- **Desktop window**: dark, frameless window with its own minimise/maximise/close buttons and the Ped Bot icon in the taskbar (no console, one copy at a time). Larger, Grok-style chat layout.
- **Live PC up to 30 fps**: pick 1/5/10/15/30 fps; the stream adapts quality to your connection. Real speed depends on your PC (a slow laptop may manage 15-20).
- **@mention picker**: in a group, press **+** in the message box or type **@** to pick a member (with avatar), or *@all*. Filter as you type, arrows + Enter to choose; works with taps on the phone. A message to one bot goes straight to it and that bot does the work itself.

![Mention picker](docs/mention-picker.png)
- **Group pictures**: upload a photo from your PC or phone (crop with zoom/position) or pick a preset avatar and colour.
- **Delete anything you made**: trash icons on chats, bots and groups (hover on PC, always shown on phone), plus *Clear all chats* in Settings. Every delete asks first; Ped Bot itself can't be deleted. Deleting a bot removes it from its groups; deleting a group keeps its bots.
- **Phone app** (Android APK above) and a Live PC view. Off by default. Turn it on in Settings › Connect phone (see above).

![Group editor](docs/group-picture-editor.png)

## Safe defaults

- `rules.yaml` decides what the agent may do. It ships with safe defaults: it writes only in your user folder and its workspace, and confirmations are on.
- Autopilot, Gemini Live voice and remote/phone access are **off** until you turn them on.
- **No external drive needed.** Files go to your Desktop (documents you asked for) or `Documents\PedroAgent` (everything else). Name any folder in your user profile and it's used; a drive that isn't plugged in is skipped and the file is saved locally. The agent always tells you the full save path.
- Nothing personal is in this repo. Your chats, bots, groups, keys and tokens stay on your PC (`storage/`, `.env`).

## Update, repair, uninstall

- **Update:** run a newer installer over the old one. Your settings are kept.
- **Repair:** Start menu → Ped Bot → *Repair Ped Bot* (re-runs setup).
- **Uninstall:** Windows *Apps* list or Start menu → *Uninstall Ped Bot*. It asks whether to keep your chats and keys.

## For developers

```powershell
git clone https://github.com/lhymite36-bot/Pedro_Agent.git
cd Pedro_Agent
setup.bat
.venv\Scripts\python.exe main.py --app
```

Build the installer with NSIS: `makensis installer/PedBot.nsi` (output in `dist/`). Full feature notes: [docs/DETAILS.md](docs/DETAILS.md).

## If Windows or your antivirus warns

Ped Bot is free and open source, and the installer is **not code-signed** yet (signing certificates cost money). New unsigned installers have no "reputation", so Windows and some antivirus programs warn about them, especially because a PC assistant legitimately does things that look powerful (it runs PowerShell to set up Python, can control the mouse/keyboard when you ask, and can download Cloudflare's tunnel when you turn on phone access).

- **SmartScreen "Windows protected your PC"**: click *More info* → *Run anyway*.
- **Chrome/Edge "unverified/dangerous download"**: open Downloads, choose *Keep* / *Keep anyway*.
- **Antivirus "virus found"**: this is a false positive on an unsigned installer. You can check the file yourself: compare its SHA-256 with the one on the release page, or upload it to [VirusTotal](https://www.virustotal.com).
- **Prefer no .exe at all?** Download the **portable ZIP** (`PedBot-1.4.14-portable.zip`) from the release page instead. It's just the source code plus `setup.bat`, a short batch file you can read in Notepad. Unzip it, double-click `setup.bat` (it shows everything it does), then open `Start Ped Bot.cmd`. It needs Python 3.10–3.12 from python.org.

What the installer does: copies the app to `%LOCALAPPDATA%\PedroAgent` (no admin rights), runs the same plain `setup.bat` in a **visible** window (no PowerShell; if Python is missing it opens python.org for you, it never downloads or runs an .exe itself), installs the Python packages with pip, and creates Start menu/Desktop shortcuts. Nothing runs at Windows startup, and remote/phone access, autopilot and live voice are off until you turn them on.


## Licence

MIT, see LICENSE.
