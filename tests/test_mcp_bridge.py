"""1.9.7 Freebuff MCP bridge: full JSON-RPC stdio flow with a fake Windows desktop (Linux-safe)."""

from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Client:
    def __init__(self, store: Path, entry: str = "main.py", extra_args=("--mcp",), env_extra=None):
        env = dict(os.environ, STORAGE_DIR=str(store), PEDBOT_MCP_FAKE_DESKTOP="1", PYTHONIOENCODING="utf-8")
        env.pop("PEDBOT_MCP_STOP", None)
        env.update(env_extra or {})
        self.p = subprocess.Popen([sys.executable, str(ROOT / entry), *extra_args], cwd=str(ROOT), env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.lines: list[str] = []
        self.n = 0

    def send_raw(self, text: str) -> None:
        self.p.stdin.write(text.encode("utf-8"))
        self.p.stdin.flush()

    def send(self, obj) -> None:
        self.send_raw(json.dumps(obj) + "\n")

    def recv(self):
        line = self.p.stdout.readline()
        self.lines.append(line.decode("utf-8"))
        return json.loads(line)

    def request(self, method, params=None):
        self.n += 1
        msg = {"jsonrpc": "2.0", "id": self.n, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        r = self.recv()
        assert r["id"] == self.n, r
        return r

    def call(self, name, args=None):
        return self.request("tools/call", {"name": name, "arguments": args or {}})["result"]

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()
        err = self.p.stderr.read().decode("utf-8", "replace")
        self.p.stdout.close()
        self.p.stderr.close()
        return err


def text_of(result) -> str:
    return "\n".join(c.get("text", "") for c in result["content"] if c["type"] == "text")


class MCPBridgeTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "workspace").mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=str(ROOT / "workspace"))
        self.store = Path(self.tmp.name)
        self.c = Client(self.store)

    def tearDown(self):
        self.err = self.c.close()
        self.tmp.cleanup()

    def init(self):
        r = self.c.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                          "clientInfo": {"name": "freebuff", "version": "1"}})
        self.c.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return r

    def test_initialize_and_protocol_negotiation(self):
        r = self.init()["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["capabilities"])
        self.assertEqual(r["serverInfo"]["name"], "ped-bot")
        self.c.close()
        self.c = Client(self.store)
        r = self.c.request("initialize", {"protocolVersion": "1999-01-01"})["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")

    def test_tools_list_has_all_tools(self):
        self.init()
        names = {t["name"] for t in self.c.request("tools/list")["result"]["tools"]}
        for n in ["take_screenshot", "click", "double_click", "right_click", "move_mouse", "drag", "scroll",
                  "type_text", "press_key", "hotkey", "list_windows", "focus_window", "open_app",
                  "list_directory", "read_file", "write_file", "get_pc_status"]:
            self.assertIn(n, names)
        for t in self.c.request("tools/list")["result"]["tools"]:
            self.assertEqual(t["inputSchema"]["type"], "object")

    def test_screenshot_returns_image_and_sizes(self):
        self.init()
        res = self.c.call("take_screenshot")
        self.assertFalse(res["isError"])
        img = [c for c in res["content"] if c["type"] == "image"][0]
        self.assertEqual(img["mimeType"], "image/png")
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(img["data"])))
        self.assertEqual(im.size, (1280, 720))
        self.assertEqual(res["structuredContent"]["screen_width"], 1920)
        self.assertEqual(res["structuredContent"]["image_width"], 1280)

    def test_mouse_keyboard_and_apps(self):
        self.init()
        for name, args in [("click", {"x": 100, "y": 200}), ("double_click", {"x": 10, "y": 20}),
                           ("right_click", {"x": 5, "y": 5}), ("move_mouse", {"x": 300, "y": 300}),
                           ("drag", {"start_x": 10, "start_y": 10, "end_x": 200, "end_y": 250, "duration": 0.1}),
                           ("scroll", {"direction": "down", "amount": 3}),
                           ("type_text", {"text": "hello world\nsecond line"}),
                           ("press_key", {"key": "enter"}), ("press_key", {"key": "tab, tab, enter"}),
                           ("hotkey", {"keys": "ctrl+s"}), ("hotkey", {"keys": "win+d"}),
                           ("focus_window", {"title": "Notepad"}), ("open_app", {"name": "notepad", "wait": 0})]:
            res = self.c.call(name, args)
            self.assertFalse(res["isError"], (name, text_of(res)))
        res = self.c.call("list_windows")
        self.assertIn("Notepad", text_of(res))
        st = self.c.call("get_pc_status")["structuredContent"]
        self.assertEqual((st["screen_width"], st["screen_height"]), (1920, 1080))
        self.assertTrue(st["actions_allowed"])

    def test_bad_arguments_are_tool_errors(self):
        self.init()
        for name, args in [("click", {"x": 5000, "y": 10}), ("click", {"x": "a", "y": 1}),
                           ("move_mouse", {}), ("scroll", {"direction": "sideways"}),
                           ("hotkey", {"keys": "ctrl+notakey"}), ("type_text", {"text": ""}),
                           ("type_text", {"text": "password: hunter2"}),
                           ("focus_window", {}), ("read_file", {"path": str(self.store / "missing.txt")})]:
            res = self.c.call(name, args)
            self.assertTrue(res["isError"], (name, args))
        res = self.c.call("no_such_tool")
        self.assertTrue(res["isError"])

    def test_files(self):
        self.init()
        f = self.store / "notes.txt"
        res = self.c.call("write_file", {"path": str(f), "content": "hello"})
        self.assertFalse(res["isError"], text_of(res))
        self.assertTrue(self.c.call("write_file", {"path": str(f), "content": "again"})["isError"])
        self.assertFalse(self.c.call("write_file", {"path": str(f), "content": "again", "overwrite": True})["isError"])
        self.assertIn("again", self.c.call("read_file", {"path": str(f)})["structuredContent"]["content"])
        listing = self.c.call("list_directory", {"path": str(self.store)})
        self.assertIn("notes.txt", text_of(listing))
        env = self.store / ".env"
        env.write_text("GEMINI_API_KEY=x")
        self.assertTrue(self.c.call("read_file", {"path": str(env)})["isError"])
        self.assertTrue(self.c.call("write_file", {"path": str(self.store / "bad.exe"), "content": "x"})["isError"])

    def test_safe_mode_blocks_actions_live(self):
        self.init()
        self.assertFalse(self.c.call("click", {"x": 1, "y": 1})["isError"])
        (self.store / "safe_mode.json").write_text(json.dumps({"paused": True, "since": 1, "by": "pc"}))
        for name, args in [("click", {"x": 1, "y": 1}), ("type_text", {"text": "x"}), ("hotkey", {"keys": "ctrl+c"}),
                           ("open_app", {"name": "notepad"}), ("drag", {"end_x": 5, "end_y": 5}),
                           ("write_file", {"path": str(self.store / "s.txt"), "content": "x"})]:
            res = self.c.call(name, args)
            self.assertTrue(res["isError"], name)
            self.assertIn("safe mode", text_of(res))
        self.assertFalse((self.store / "s.txt").exists())
        self.assertFalse(self.c.call("take_screenshot")["isError"])
        self.assertTrue(self.c.call("get_pc_status")["structuredContent"]["safe_mode_paused"])
        (self.store / "safe_mode.json").write_text(json.dumps({"paused": False}))
        self.assertFalse(self.c.call("click", {"x": 1, "y": 1})["isError"])

    def test_local_stop_switch(self):
        self.init()
        (self.store / "mcp_stop.flag").write_text("stop")
        res = self.c.call("click", {"x": 1, "y": 1})
        self.assertTrue(res["isError"])
        self.assertIn("stop switch", text_of(res))
        (self.store / "mcp_stop.flag").unlink()
        self.assertFalse(self.c.call("click", {"x": 1, "y": 1})["isError"])

    def test_protocol_errors_and_stdout_is_clean(self):
        self.init()
        self.c.send_raw("this is not json\n")
        self.assertEqual(self.c.recv()["error"]["code"], -32700)
        self.assertEqual(self.c.request("no/such/method")["error"]["code"], -32601)
        self.c.send([{"jsonrpc": "2.0", "id": 90, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"}])
        batch = self.c.recv()
        self.assertEqual(batch[0]["id"], 90)
        self.assertEqual(len(batch), 1)
        self.assertEqual(self.c.request("ping")["result"], {})
        self.c.request("tools/list")
        err = self.c.close()
        for line in self.c.lines:
            json.loads(line)  # every stdout line is JSON-RPC
        self.assertIn("[pedbot-mcp]", err)
        self.c = Client(self.store)

    def test_direct_script_entry(self):
        self.c.close()
        self.c = Client(self.store, entry="pedbot_mcp.py", extra_args=())
        self.assertIn("protocolVersion", self.init()["result"])
        self.assertFalse(self.c.call("get_pc_status")["isError"])

    def test_setup_info_and_stop_toggle(self):
        sys.path.insert(0, str(ROOT))
        old = os.environ.get("STORAGE_DIR")
        os.environ["STORAGE_DIR"] = str(self.store)
        try:
            import importlib
            import agent_config
            importlib.reload(agent_config)
            import pedbot_mcp
            info = pedbot_mcp.setup_info()
            cfg = json.loads(info["config_text"])
            self.assertEqual(cfg["mcpServers"]["ped-bot"]["args"][-1], "--mcp")
            self.assertFalse(info["mcp_stop_switch"])
            self.assertTrue(pedbot_mcp.set_local_stop(True)["mcp_stop_switch"])
            self.assertFalse(pedbot_mcp.set_local_stop(False)["mcp_stop_switch"])
        finally:
            if old is None:
                os.environ.pop("STORAGE_DIR", None)
            else:
                os.environ["STORAGE_DIR"] = old


class PedBotFeatureTests(unittest.TestCase):
    """Scope addition: bots, groups, chats, memory, skills, routines, Telegram, terminal (modules stubbed)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT))
        cls.tmp = tempfile.TemporaryDirectory(dir=str(ROOT / "workspace"))
        cls.old = os.environ.get("STORAGE_DIR")
        os.environ["STORAGE_DIR"] = cls.tmp.name
        import importlib
        import agent_config
        importlib.reload(agent_config)
        import pedbot_mcp
        cls.m = pedbot_mcp

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        if cls.old is None:
            os.environ.pop("STORAGE_DIR", None)
        else:
            os.environ["STORAGE_DIR"] = cls.old

    def setUp(self):
        self.store = Path(self.tmp.name)
        for f in ("safe_mode.json", "mcp_stop.flag"):
            if (self.store / f).exists():
                (self.store / f).unlink()
        import bots, groups, remote_bridge, routines
        self.bots, self.groups, self.remote, self.routines = bots, groups, remote_bridge, routines
        self.saved = (bots.list_bots, bots.get_bot, bots.ask_bot, groups.list_groups, groups.run_group,
                      remote_bridge.send_remote_update)
        fake_bot = {"id": "helper", "name": "Helper", "role": "helps", "tools": [], "tasks": [], "created": 1}
        bots.list_bots = lambda: [fake_bot]
        bots.get_bot = lambda n: fake_bot if n.lower() == "helper" else None
        bots.ask_bot = lambda n, t: {"ok": True, "message": "reply to " + t, "bot": "Helper"}
        groups.list_groups = lambda: [{"id": "team", "name": "Team", "members": ["helper"], "purpose": "p",
                                       "coordinator": "main", "created": 1}]
        groups.run_group = lambda g, text, hist, emit, **kw: [("helper", "group reply to " + text)]

    def tearDown(self):
        b = self.bots
        (b.list_bots, b.get_bot, b.ask_bot, self.groups.list_groups, self.groups.run_group,
         self.remote.send_remote_update) = self.saved

    def test_new_tools_listed_over_stdio(self):
        c = Client(self.store)
        try:
            names = {t["name"] for t in c.request("tools/list")["result"]["tools"]}
        finally:
            c.close()
        for n in ["list_bots", "ask_bot", "list_groups", "send_group_message", "read_chat_history", "pedbot_memory",
                  "pedbot_skills", "pedbot_routines", "send_telegram", "run_command"]:
            self.assertIn(n, names)

    def test_bots_groups_and_history(self):
        m = self.m
        self.assertEqual(m.call_tool("list_bots", {})["structuredContent"]["bots"][0]["name"], "Helper")
        r = m.call_tool("ask_bot", {"bot": "Helper", "message": "hi"})
        self.assertFalse(r["isError"])
        self.assertIn("reply to [from Freebuff] hi", r["structuredContent"]["reply"])
        self.assertTrue(m.call_tool("ask_bot", {"bot": "Nobody", "message": "hi"})["isError"])
        self.assertEqual(m.call_tool("list_groups", {})["structuredContent"]["groups"][0]["members"], ["Helper"])
        g = m.call_tool("send_group_message", {"group": "Team", "message": "plan it"})
        self.assertFalse(g["isError"], text_of(g))
        self.assertIn("group reply to plan it", text_of(g))
        h = m.call_tool("read_chat_history", {"group": "Team"})
        self.assertFalse(h["isError"], text_of(h))
        self.assertIn("[from Freebuff] plan it", text_of(h))
        self.assertFalse(m.call_tool("read_chat_history", {})["isError"])

    def test_memory_skills_routines(self):
        m = self.m
        self.assertFalse(m.call_tool("pedbot_memory", {"action": "save", "text": "Pedro likes SQL", "bot": "helper"})["isError"])
        s = m.call_tool("pedbot_memory", {"action": "search", "query": "SQL", "bot": "helper"})
        self.assertIn("SQL", text_of(s))
        self.assertIn("Pedro likes SQL", text_of(m.call_tool("pedbot_memory", {"action": "list"})))
        self.assertFalse(m.call_tool("pedbot_skills", {"feature": "learned", "action": "list"})["isError"])
        self.assertFalse(m.call_tool("pedbot_skills", {"feature": "project_builder", "action": "list"})["isError"])
        self.assertFalse(m.call_tool("pedbot_skills", {"feature": "bot_skills", "action": "list"})["isError"])
        self.assertTrue(m.call_tool("pedbot_skills", {"feature": "nope"})["isError"])
        self.assertFalse(m.call_tool("pedbot_routines", {"action": "list"})["isError"])

    def test_telegram_and_command(self):
        m = self.m
        sent = []
        self.remote.send_remote_update = lambda msg: sent.append(msg) or {"ok": True, "message": "Sent."}
        self.assertFalse(m.call_tool("send_telegram", {"message": "hello"})["isError"])
        self.assertEqual(sent, ["hello"])
        r = m.call_tool("run_command", {"command": "echo mcp-ok"})
        self.assertFalse(r["isError"], text_of(r))
        self.assertIn("mcp-ok", text_of(r))
        self.assertTrue(m.call_tool("run_command", {"command": "powershell -enc AAAA"})["isError"])

    def test_kill_switch_blocks_new_actions(self):
        m = self.m
        sent = []
        self.remote.send_remote_update = lambda msg: sent.append(msg) or {"ok": True}
        for flag, body in (("safe_mode.json", json.dumps({"paused": True})), ("mcp_stop.flag", "stop")):
            (self.store / flag).write_text(body)
            for name, args in [("ask_bot", {"bot": "Helper", "message": "x"}),
                               ("send_group_message", {"group": "Team", "message": "x"}),
                               ("send_telegram", {"message": "x"}), ("run_command", {"command": "echo x"}),
                               ("pedbot_memory", {"action": "save", "text": "x"}),
                               ("pedbot_routines", {"action": "run", "routine": "x"}),
                               ("pedbot_skills", {"feature": "project_builder", "action": "create",
                                                  "params": {"name": "x", "goal": "y"}})]:
                res = m.call_tool(name, args)
                self.assertTrue(res["isError"], (flag, name))
                self.assertIn("Blocked", text_of(res), (flag, name))
            self.assertFalse(m.call_tool("list_bots", {})["isError"])
            self.assertFalse(m.call_tool("pedbot_memory", {"action": "list"})["isError"])
            (self.store / flag).unlink()
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
