# Freebuff + Ped Bot: give Buffy hands on your PC (1.9.7)

Ped Bot 1.9.7 includes a local MCP server (`pedbot_mcp.py`). Freebuff Desktop starts it on
this computer and can then see your screen, click, type, open apps and read or write files
through Ped Bot's own Windows control code.

## Connect it in Freebuff Desktop

1. Update Ped Bot to 1.9.7 (or run `PedBot-Setup-1.9.7-test.exe`). Ped Bot is installed in
   `%LOCALAPPDATA%\PedroAgent` (usually `C:\Users\<you>\AppData\Local\PedroAgent`).
2. In Ped Bot open **Settings > Updates**. The **Freebuff on this PC** card shows the config
   for your PC with a **Copy config** button.
3. In Freebuff Desktop open **Settings > MCP**, pick **This computer**, choose **Add server**
   and paste the config. If your user folder is different, it looks like this:

```json
{
  "mcpServers": {
    "ped-bot": {
      "command": "C:\\Users\\<you>\\AppData\\Local\\PedroAgent\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\Users\\<you>\\AppData\\Local\\PedroAgent\\main.py",
        "--mcp"
      ]
    }
  }
}
```

4. The server shows **Needs approval**. Check the command, approve it, and allow its tools.
   It should then say **Connected**.
5. In a Freebuff chat, ask something like: "Take a screenshot of my PC and tell me what's open."

You can also start it by hand with `Ped Bot MCP.cmd` in the Ped Bot folder, or
`python pedbot_mcp.py`. It talks MCP over stdin/stdout, so it is meant to be started by the client.

## Tools

| Tool | What it does |
| --- | --- |
| `take_screenshot` | PNG of the screen plus screen size, image size, scale and active window |
| `click`, `double_click`, `right_click` | Click at a screen pixel (x, y) |
| `move_mouse`, `drag` | Move or drag the pointer |
| `scroll` | Wheel up/down/left/right |
| `type_text` | Type into the focused window (passwords, keys and card numbers are refused) |
| `press_key`, `hotkey` | Keys and shortcuts such as `enter`, `ctrl+c`, `alt+tab`, `win+d` |
| `list_windows`, `focus_window`, `open_app` | See, focus and open apps by name (no shell commands) |
| `list_directory`, `read_file`, `write_file` | Files, following Ped Bot's rules.yaml paths; secret files (.env, keys) are refused; nothing is deleted |
| `get_pc_status` | Screen size, mouse position, active window, and whether control is blocked |

Coordinates are physical screen pixels. If the screenshot was shrunk, multiply a point read
on the image by `screen_width / image_width`.

## Stopping Freebuff

Any one of these stops Freebuff's PC control right away:

- **Pause all** (safe mode) in Ped Bot, on the PC or the phone. Every mouse, keyboard, app,
  window and file-write action is refused until you press Resume.
- **Stop Freebuff control** on the Settings > Updates card. This creates the stop switch file
  `mcp_stop.flag` in Ped Bot's storage folder; **Allow Freebuff again** removes it.
- **Corner failsafe**: push the mouse pointer into a screen corner to abort the current action.
- Turn the server off in Freebuff Desktop's MCP settings.

Seeing the screen, listing windows and reading files still work while stopped, so you can check
what happened.

## Ped Bot features through MCP

Besides screen, mouse, keyboard and files, Freebuff can use Ped Bot itself:

| Tool | What it does |
| --- | --- |
| `list_bots`, `ask_bot` | List Pedro's bots; send a message to a bot and get its reply (the bot uses its own tools) |
| `list_groups`, `send_group_message` | List bot groups; post in a group and get the bots' replies (`@name` addresses one member) |
| `read_chat_history` | Read a bot, group or session chat; with no target, lists chats |
| `pedbot_memory` | `list`, `search`, `save` (per bot or shared), `read_shared` |
| `pedbot_skills` | Learned skills, Project Builder, Studio, Lab, Screen Tutor and bot skills (`feature` + `action` + `params`) |
| `pedbot_routines` | `list`, `feed`, or `run` a routine now |
| `send_telegram` | Message Pedro's Telegram through Ped Bot's phone bridge, if configured |
| `run_command` | PowerShell or cmd through Ped Bot's terminal tool, which refuses dangerous commands |

Actions that change things or run work (`ask_bot`, `send_group_message`, memory `save`, routine `run`,
feature actions other than listing/reading, `send_telegram`, `run_command`) are blocked while Pause all
or the MCP stop switch is on. A bot may still ask for Pedro's approval card inside Ped Bot before a
sensitive step; the reply then says it is waiting for approval.
