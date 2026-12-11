"""1.9.6 Project Builder: unit tests + an end-to-end build of a Tkinter to-do app with a stub model."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import project_builder as pb  # noqa: E402

PLAN = {
    "title": "Todo Desk",
    "summary": "A small desktop to-do list that saves to a JSON file.",
    "stack": ["python 3.12", "tkinter"],
    "packages": ["pytest"],
    "architecture": "todo_store.py holds the data and JSON storage; app.py is the tkinter window that uses it.",
    "files": [{"path": "README.md", "purpose": "how to run"}, {"path": "todo_store.py", "purpose": "to-do data + JSON storage"},
              {"path": "test_todo_store.py", "purpose": "pytest tests for the store"}, {"path": "app.py", "purpose": "tkinter window"}],
    "run": "python app.py",
    "test": "python -m pytest -q",
    "milestones": [
        {"title": "Skeleton", "detail": "README and requirements", "files": ["README.md", "requirements.txt"], "check": ""},
        {"title": "Storage module with tests", "detail": "TodoStore add/toggle/delete/save/load", "files": ["todo_store.py", "test_todo_store.py"],
         "check": "python -m pytest -q"},
        {"title": "Tkinter window", "detail": "app.py uses TodoStore", "files": ["app.py"], "check": "python -m py_compile app.py"},
        {"title": "Clear finished items", "detail": "TodoStore.clear_done + test", "files": ["todo_store.py", "test_todo_store.py"],
         "check": "python -m pytest -q"},
    ],
}

STORE_BUGGY = '''"""To-do items and their JSON storage."""
import json
from pathlib import Path


class TodoStore:
    def __init__(self, path):
        self.path = Path(path)
        self.items = []

    def add(self, text):
        self.items.append({"text": text, "done": False})

    def toggle(self, index):
        self.items[index]["done"] = True

    def delete(self, index):
        del self.items[index]

    def save(self):
        self.path.write_text(json.dumps(self.items), encoding="utf-8")

    def load(self):
        if self.path.exists():
            self.items = json.loads(self.path.read_text(encoding="utf-8"))
        return self.items
'''
STORE_FIXED = STORE_BUGGY.replace('self.items[index]["done"] = True', 'self.items[index]["done"] = not self.items[index]["done"]')
TESTS = '''from todo_store import TodoStore


def test_add_toggle_delete(tmp_path):
    s = TodoStore(tmp_path / "t.json")
    s.add("milk")
    s.toggle(0)
    assert s.items[0]["done"] is True
    s.toggle(0)
    assert s.items[0]["done"] is False
    s.delete(0)
    assert s.items == []


def test_save_load(tmp_path):
    s = TodoStore(tmp_path / "t.json")
    s.add("bread")
    s.save()
    assert TodoStore(tmp_path / "t.json").load()[0]["text"] == "bread"
'''
APP = '''"""Tkinter window for the to-do list."""
import tkinter as tk

from todo_store import TodoStore


class TodoApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Todo Desk")
        self.store = TodoStore("todos.json")
        self.store.load()
        self.entry = tk.Entry(self)
        self.entry.pack(fill="x")
        tk.Button(self, text="Add", command=self.add).pack()
        self.listbox = tk.Listbox(self)
        self.listbox.pack(fill="both", expand=True)
        self.refresh()

    def add(self):
        text = self.entry.get().strip()
        if text:
            self.store.add(text)
            self.store.save()
            self.refresh()

    def refresh(self):
        self.listbox.delete(0, "end")
        for item in self.store.items:
            self.listbox.insert("end", ("[x] " if item["done"] else "[ ] ") + item["text"])


if __name__ == "__main__":
    TodoApp().mainloop()
'''


def file_block(path, body):
    return f"=== FILE: {path} ===\n{body}\n=== END FILE ===\n"


class Stub:
    """Plays the model: a plan, then one reply per milestone (with one bug to fix in milestone 2)."""

    def __init__(self):
        self.calls = []   # (tier, first line of current milestone)
        self.prompts = []
        self.storage_tries = 0

    def __call__(self, prompt, tier):
        self.prompts.append(prompt)
        if "Plan a COMPLETE" in prompt:
            self.calls.append((tier, "plan"))
            return json.dumps(PLAN)
        if "why this step keeps failing" in prompt:
            return "The store test keeps failing. A clearer test would unblock it."
        cur = prompt.split("CURRENT MILESTONE ", 1)[1].split("\n", 1)[0]
        self.calls.append((tier, cur))
        if cur.startswith("1:"):
            return file_block("README.md", "# Todo Desk\nRun: python app.py") + file_block("requirements.txt", "pytest") + "=== NOTE: skeleton ==="
        if cur.startswith("2:"):
            self.storage_tries += 1
            body = STORE_BUGGY if self.storage_tries == 1 else STORE_FIXED
            return file_block("todo_store.py", body) + file_block("test_todo_store.py", TESTS) + "=== NOTE: store ==="
        if cur.startswith("3:"):
            return "Here you go:\n" + file_block("app.py", "```python\n" + APP + "```")
        if cur.startswith("4:"):
            return ("=== EDIT: todo_store.py ===\n<<<<<<< SEARCH\n    def save(self):\n=======\n"
                    "    def clear_done(self):\n        self.items = [i for i in self.items if not i[\"done\"]]\n\n    def save(self):\n"
                    ">>>>>>> REPLACE\n=== END EDIT ===\n"
                    "=== EDIT: test_todo_store.py ===\n<<<<<<< SEARCH\ndef test_save_load(tmp_path):\n=======\n"
                    "def test_clear_done(tmp_path):\n    s = TodoStore(tmp_path / \"t.json\")\n    s.add(\"a\")\n    s.add(\"b\")\n"
                    "    s.toggle(0)\n    s.clear_done()\n    assert [i[\"text\"] for i in s.items] == [\"b\"]\n\n\n"
                    "def test_save_load(tmp_path):\n>>>>>>> REPLACE\n=== END EDIT ===\n=== NOTE: clear done ===")
        return "nothing"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pbproj"))
        self.env = mock.patch.dict(os.environ, {"PEDBOT_PROJECTS": str(self.tmp / "projects"), "PEDBOT_NO_PIP": "1", "PEDBOT_NO_VISION": "1"})
        self.env.start()
        self.reg = mock.patch.object(pb, "_registry_file", lambda: self.tmp / "registry.json")
        self.reg.start()
        self.stub = Stub()
        pb.model_override = self.stub
        self.old = (pb.BACKOFF, pb.LONG_WAIT, pb.MAX_ATTEMPTS)
        pb.BACKOFF, pb.LONG_WAIT = [0, 0, 0], 0
        pb._threads.clear()
        pb._stops.clear()

    def tearDown(self):
        for ev in pb._stops.values():
            ev.set()
        for t in list(pb._threads.values()):
            t.join(timeout=30)
        pb._threads.clear()
        pb._stops.clear()
        pb.model_override = None
        pb.BACKOFF, pb.LONG_WAIT, pb.MAX_ATTEMPTS = self.old
        self.reg.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, name="Todo Desk"):
        res = pb.create(name, "A tkinter to-do list app that saves to a JSON file", "tkinter")
        self.assertTrue(res["ok"], res)
        return Path(res["path"])


class PlanTests(Base):
    def test_create_writes_plan_and_waits_for_ok(self):
        root = self.make()
        self.assertEqual(root, self.tmp / "projects" / "Todo Desk")
        self.assertIn("- [ ] 2. Storage module with tests", (root / "PLAN.md").read_text(encoding="utf-8"))
        st = pb.load_state(root)
        self.assertEqual(st["status"], "planned")
        self.assertFalse(st["plan_approved"])
        self.assertEqual(self.stub.calls[0], ("plan", "plan"))
        self.assertTrue((root / "PROJECT_MAP.md").exists() and (root / "PROGRESS.md").exists())
        self.assertIn("planned, not written yet", (root / "PROJECT_MAP.md").read_text(encoding="utf-8"))
        res = pb.run_build(root)
        self.assertFalse(res["ok"])   # no build before approval

    def test_existing_name_refused_and_custom_location(self):
        self.make()
        self.assertFalse(pb.create("Todo Desk", "A tkinter to-do list app again", "tkinter")["ok"])
        res = pb.create("Other", "A tkinter to-do list app somewhere else", "tkinter", str(self.tmp / "elsewhere"))
        self.assertTrue(res["ok"], res)
        self.assertEqual(Path(res["path"]), self.tmp / "elsewhere" / "Other")
        self.assertEqual(pb.status("Other")["project"]["status"], "planned")

    def test_revise_plan_resets_approval(self):
        root = self.make()
        pb.model_override = lambda p, t: json.dumps({**PLAN, "milestones": PLAN["milestones"][:2]})
        res = pb.revise_plan("Todo Desk", "only two steps")
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(pb.load_state(root)["milestones"]), 2)

    def test_plan_without_milestones_is_an_error(self):
        pb.model_override = lambda p, t: json.dumps({"title": "x"})
        self.assertFalse(pb.create("Bad", "A tkinter to-do list app that saves", "tkinter")["ok"])


class ToolTests(Base):
    def setUp(self):
        super().setUp()
        self.root = self.make()

    def test_paths_stay_inside_project(self):
        for bad in ("../x.py", "/etc/passwd", "C:/Windows/x.py", ".git/config", ".pedbot/state.json"):
            self.assertFalse(pb.write_file("Todo Desk", bad, "x")["ok"], bad)
        self.assertTrue(pb.write_file("Todo Desk", "pkg/mod.py", "def f():\n    return 1\n")["ok"])
        self.assertTrue((self.root / "pkg" / "mod.py").exists())

    def test_read_ranged_search_tree_edit(self):
        pb.write_file("Todo Desk", "a.py", "\n".join(f"x{i} = {i}" for i in range(1, 51)) + "\n")
        r = pb.read_file("Todo Desk", "a.py", 10, 12)
        self.assertEqual(r["content"].splitlines(), ["10: x10 = 10", "11: x11 = 11", "12: x12 = 12"])
        self.assertTrue(r["more"])
        self.assertIn("a.py:7: x7 = 7", pb.search_code("Todo Desk", "x7 =")["hits"])
        self.assertTrue(any(t.startswith("a.py") for t in pb.list_tree("Todo Desk")["tree"]))
        self.assertTrue(pb.apply_edit("Todo Desk", "a.py", "x7 = 7", "x7 = 70")["ok"])
        bad = pb.apply_edit("Todo Desk", "a.py", "x = 1", "y")
        self.assertFalse(bad["ok"])
        dup = pb.write_file("Todo Desk", "b.py", "a = 1\na = 1\n")
        self.assertTrue(dup["ok"])
        self.assertIn("2 times", pb.apply_edit("Todo Desk", "b.py", "a = 1", "a = 2")["error"])

    def test_run_command_whitelist(self):
        refused = ["rm -rf /", "python -c print(1)", "pip install requests", "pip install git+https://x/y",
                   "python a.py && del x", "python ../x.py", "powershell Get-Item", "pip uninstall pytest"]
        for cmd in refused:
            self.assertFalse(pb.run_command("Todo Desk", cmd)["ok"], cmd)
        pb.write_file("Todo Desk", "hello.py", "print('hi from project')\n")
        res = pb.run_command("Todo Desk", "python hello.py")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["returncode"], 0)
        self.assertIn("hi from project", res["stdout"])
        pb.write_file("Todo Desk", "boom.py", "import json\njson.loads('{bad')\n")
        res = pb.run_command("Todo Desk", "python boom.py")
        self.assertEqual(res["status"], "failed")
        self.assertIn("JSONDecodeError", res["stderr"])

    def test_smoke_run_and_timeout(self):
        pb.write_file("Todo Desk", "server.py", "import time\nwhile True:\n    time.sleep(0.1)\n")
        with mock.patch.object(pb, "SMOKE_SECONDS", 1):
            res = pb.run_command("Todo Desk", "smoke python server.py")
        self.assertEqual(res["returncode"], 0)
        self.assertIn("Still running", res["stdout"])
        res = pb.run_command("Todo Desk", "python server.py", timeout_seconds=10)
        self.assertEqual(res["returncode"], 124)

    def test_run_tests_compile_errors_first(self):
        pb.write_file("Todo Desk", "bad.py", "def f(:\n")
        res = pb.run_tests("Todo Desk")
        self.assertEqual(res["status"], "failed")
        self.assertIn("bad.py line 1", res["stderr"])

    def test_no_api_key_written(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "FAKE-test-key-123456"}):
            self.assertFalse(pb.write_file("Todo Desk", "k.py", "KEY='FAKE-test-key-123456'\n")["ok"])


class ParseTests(unittest.TestCase):
    def test_blocks(self):
        r = pb.parse_reply("talk\n=== FILE: a.py ===\nprint(1)\n=== END FILE ===\n=== EDIT: b.py ===\n<<<<<<< SEARCH\nx = 1\n"
                           "=======\nx = 2\n>>>>>>> REPLACE\n=== END EDIT ===\n=== COMMAND: pip install pytest ===\n=== NOTE: did it ===")
        self.assertEqual(r["files"], [{"path": "a.py", "content": "print(1)\n"}])
        self.assertEqual(r["edits"], [{"path": "b.py", "search": "x = 1", "replace": "x = 2"}])
        self.assertEqual(r["commands"], ["pip install pytest"])
        self.assertEqual(r["notes"], "did it")

    def test_fenced_file_and_json_fallback(self):
        r = pb.parse_reply("=== FILE: a.py ===\n```python\nprint(2)\n```\n=== END FILE ===")
        self.assertEqual(r["files"][0]["content"], "print(2)\n")
        r = pb.parse_reply('{"files": [{"path": "c.py", "content": "x=1"}], "notes": "j"}')
        self.assertEqual(r["files"][0]["path"], "c.py")
        self.assertEqual(pb.parse_reply("no blocks here")["files"], [])


class MapAndContextTests(Base):
    def test_map_lists_classes_and_functions(self):
        root = self.make()
        pb.write_file("Todo Desk", "todo_store.py", STORE_FIXED)
        text = (root / "PROJECT_MAP.md").read_text(encoding="utf-8")
        self.assertIn("todo_store.py", text)
        self.assertIn("to-do data + JSON storage", text)   # purpose from the plan
        self.assertIn("class TodoStore (add, toggle, delete, save, load)", text)

    def test_step_prompt_only_has_relevant_files(self):
        root = self.make()
        pb.write_file("Todo Desk", "todo_store.py", STORE_FIXED)
        pb.write_file("Todo Desk", "zzz_unrelated.py", "SECRET_BIG = '" + "q" * 5000 + "'\n")
        st = pb.load_state(root)
        prompt = pb.step_prompt(root, st, 1, "", "code")
        self.assertIn("class TodoStore", prompt)
        self.assertIn("# PROJECT_MAP", prompt)
        self.assertIn("CURRENT MILESTONE 2: Storage module with tests", prompt)
        self.assertNotIn("qqqqqqqqqq", prompt)
        self.assertLess(len(prompt), pb.BUDGET["code"] + 12000)
        # a traceback pulls the failing file in
        fb = 'Traceback:\n  File "' + str(root / "zzz_unrelated.py") + '", line 1\nNameError'
        self.assertIn("qqqqqqqqqq", pb.step_prompt(root, st, 1, fb, "code"))

    def test_tiers(self):
        self.assertEqual(pb._tier_for(1, ""), "code")
        self.assertEqual(pb._tier_for(2, "NameError: x"), "quick")
        self.assertEqual(pb._tier_for(2, "assert 1 == 2"), "code")
        self.assertEqual(pb._tier_for(3, "anything"), "plan")

    def test_routes_are_free_models(self):
        for tier in ("plan", "code", "quick"):
            for provider, model in pb._routes(tier):
                self.assertIn(provider, ("gemini", "groq"))
                self.assertNotIn("pro", model.split("-"))


@unittest.skipUnless(shutil.which("git"), "git missing")
class EndToEndTests(Base):
    def test_builds_tkinter_todo_app(self):
        root = self.make()
        self.assertTrue(pb.build("Todo Desk")["ok"])
        pb._threads["Todo Desk"].join(timeout=180)
        st = pb.load_state(root)
        self.assertEqual(st["status"], "done", st["log"][-5:])
        self.assertTrue(all(m["status"] == "done" for m in st["milestones"]))
        self.assertEqual(st["milestones"][1]["attempts"], 2)          # bug found by pytest, then fixed
        self.assertEqual(self.stub.storage_tries, 2)
        fix_prompt = [p for p in self.stub.prompts if "CURRENT MILESTONE 2" in p][1]
        self.assertIn("LAST ATTEMPT FAILED", fix_prompt)
        self.assertIn("assert", fix_prompt)
        for f in ("README.md", "requirements.txt", "todo_store.py", "test_todo_store.py", "app.py"):
            self.assertTrue((root / f).is_file(), f)
        self.assertIn("def clear_done", (root / "todo_store.py").read_text(encoding="utf-8"))
        self.assertTrue((root / "app.py").read_text(encoding="utf-8").startswith('"""Tkinter window'))
        plan = (root / "PLAN.md").read_text(encoding="utf-8")
        self.assertIn("- [x] 4. Clear finished items", plan)
        pmap = (root / "PROJECT_MAP.md").read_text(encoding="utf-8")
        self.assertIn("class TodoApp", pmap)
        self.assertIn("clear_done", pmap)
        self.assertIn("M2 done", (root / "PROGRESS.md").read_text(encoding="utf-8"))
        log = subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, text=True).stdout.splitlines()
        self.assertEqual(log[:2], ["M4: Clear finished items", "M3: Tkinter window"])
        self.assertIn("M0: plan", log)
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=root, capture_output=True, text=True)
        self.assertEqual(tests.returncode, 0, tests.stdout)
        self.assertIn("3 passed", tests.stdout)
        # undo the last milestone: clear_done disappears, milestone 4 is pending again
        res = pb.undo("Todo Desk")
        self.assertTrue(res["ok"], res)
        self.assertNotIn("clear_done", (root / "todo_store.py").read_text(encoding="utf-8"))
        st = pb.load_state(root)
        self.assertEqual([m["status"] for m in st["milestones"]], ["done", "done", "done", "pending"])
        self.assertEqual(st["status"], "paused")
        # resume rebuilds it
        self.assertTrue(pb.resume("Todo Desk")["ok"])
        pb._threads["Todo Desk"].join(timeout=120)
        self.assertEqual(pb.load_state(root)["status"], "done")
        self.assertIn("def clear_done", (root / "todo_store.py").read_text(encoding="utf-8"))

    def test_undo_removes_files_added_later(self):
        root = self.make()
        pb.build("Todo Desk")
        pb._threads["Todo Desk"].join(timeout=180)
        res = pb.undo("Todo Desk", 2)   # checkpoint 2 = after M1 (skeleton)
        self.assertTrue(res["ok"], res)
        self.assertFalse((root / "todo_store.py").exists())
        self.assertFalse((root / "app.py").exists())
        self.assertTrue((root / "README.md").exists())
        self.assertEqual([m["status"] for m in pb.load_state(root)["milestones"]], ["done", "pending", "pending", "pending"])


class SnapshotTests(Base):
    def test_snapshots_without_git(self):
        with mock.patch.dict(os.environ, {"PEDBOT_NO_GIT": "1"}):
            root = self.make()
            pb.build("Todo Desk")
            pb._threads["Todo Desk"].join(timeout=180)
            self.assertEqual(pb.load_state(root)["status"], "done")
            self.assertFalse((root / ".git").exists())
            self.assertTrue((root / ".pedbot" / "snapshots" / "1").is_dir())
            self.assertTrue(pb.undo("Todo Desk")["ok"])
            self.assertNotIn("clear_done", (root / "todo_store.py").read_text(encoding="utf-8"))
            self.assertTrue((root / "app.py").exists())


class StopResumeTests(Base):
    def test_stop_survives_restart_then_resume(self):
        root = self.make()
        stub = self.stub
        gate = threading.Event()

        def slow(prompt, tier):
            if "CURRENT MILESTONE 2" in prompt and not gate.is_set():
                gate.set()
                pb.stop("Todo Desk")          # Pedro presses Stop while step 2 is being written
            return stub(prompt, tier)

        pb.model_override = slow
        pb.build("Todo Desk")
        pb._threads["Todo Desk"].join(timeout=120)
        st = pb.load_state(root)
        self.assertEqual(st["status"], "paused", st["log"][-4:])
        self.assertEqual(st["milestones"][0]["status"], "done")
        self.assertNotEqual(st["milestones"][3]["status"], "done")
        # "restart": threads gone, start() must not resume a stopped build
        pb._threads.clear()
        self.assertEqual(pb.start(), [])
        self.assertEqual(pb.status("Todo Desk")["project"]["status"], "paused")
        self.assertTrue(pb.resume("Todo Desk")["ok"])
        pb._threads["Todo Desk"].join(timeout=180)
        self.assertEqual(pb.load_state(root)["status"], "done")

    def test_running_build_resumes_after_restart(self):
        root = self.make()
        st = pb.load_state(root)
        st["plan_approved"], st["status"] = True, "building"   # Ped Bot closed mid-build
        pb.save_state(root, st)
        self.assertEqual(pb.start(), ["Todo Desk"])
        pb._threads["Todo Desk"].join(timeout=180)
        self.assertEqual(pb.load_state(root)["status"], "done")


class RateLimitAndStuckTests(Base):
    def test_backoff_then_success(self):
        root = self.make()
        stub, fails = self.stub, {"n": 0}

        def limited(prompt, tier):
            if "CURRENT MILESTONE 1" in prompt and fails["n"] < 2:
                fails["n"] += 1
                raise pb.RateLimited("429 RESOURCE_EXHAUSTED")
            return stub(prompt, tier)

        pb.model_override = limited
        pb.build("Todo Desk")
        pb._threads["Todo Desk"].join(timeout=180)
        st = pb.load_state(root)
        self.assertEqual(st["status"], "done")
        self.assertEqual(sum("Free model limit reached" in line for line in st["log"]), 2)
        self.assertEqual(st["milestones"][0]["attempts"], 1)   # waiting does not use up tries

    def test_ask_once_classifies_rate_limits(self):
        pb.model_override = None
        with mock.patch.object(pb, "_routes", lambda tier: [("groq", "a"), ("groq", "b")]), \
                mock.patch.object(pb, "_call", side_effect=RuntimeError("429 Too Many Requests")):
            with self.assertRaises(pb.RateLimited):
                pb.ask_once("hi", "code")
        with mock.patch.object(pb, "_routes", lambda tier: [("groq", "a")]), \
                mock.patch.object(pb, "_call", side_effect=RuntimeError("bad request")):
            with self.assertRaises(RuntimeError) as cm:
                pb.ask_once("hi", "code")
            self.assertNotIsInstance(cm.exception, pb.RateLimited)
        with mock.patch.object(pb, "_routes", lambda tier: [("groq", "a"), ("groq", "b")]), \
                mock.patch.object(pb, "_call", side_effect=[RuntimeError("503 overloaded"), "ok text"]):
            self.assertEqual(pb.ask_once("hi", "plan"), ("ok text", "b"))

    def test_stuck_explains_why(self):
        root = self.make()
        pb.MAX_ATTEMPTS = 3
        stub = self.stub
        tiers = []

        def broken(prompt, tier):
            if "CURRENT MILESTONE 2" in prompt:
                tiers.append(tier)
                return file_block("todo_store.py", STORE_BUGGY) + file_block("test_todo_store.py", TESTS)
            return stub(prompt, tier)

        pb.model_override = broken
        pb.build("Todo Desk")
        pb._threads["Todo Desk"].join(timeout=180)
        st = pb.load_state(root)
        self.assertEqual(st["status"], "stuck")
        self.assertEqual(st["milestones"][1]["status"], "stuck")
        self.assertEqual(st["milestones"][1]["attempts"], 3)
        self.assertIn("clearer test", st["milestones"][1]["note"])
        self.assertEqual(tiers, ["code", "code", "plan"])
        self.assertIn("- [!] 2.", (root / "PLAN.md").read_text(encoding="utf-8"))
        # resume after a stuck step gives it fresh tries
        pb.model_override = stub
        stub.storage_tries = 1
        pb.resume("Todo Desk")
        pb._threads["Todo Desk"].join(timeout=180)
        self.assertEqual(pb.load_state(root)["status"], "done")


class DispatchTests(Base):
    def test_api_actions(self):
        res = pb.dispatch({"action": "create", "name": "Api App", "goal": "A tkinter to-do list app via the page", "kind": "tkinter"})
        self.assertTrue(res["ok"], res)
        lst = pb.dispatch({"action": "list"})
        self.assertEqual([p["name"] for p in lst["projects"]], ["Api App"])
        self.assertEqual(pb.dispatch({"action": "status", "project": "Api App"})["project"]["total"], 4)
        self.assertFalse(pb.dispatch({"action": "nope"})["ok"])
        self.assertFalse(pb.dispatch({"action": "status", "project": "missing"})["ok"])


class WiringTests(unittest.TestCase):
    def test_tools_declared(self):
        names = {d["name"] for d in pb.DECLARATIONS}
        self.assertEqual(names, set(pb.TOOLS))
        for need in ("project_create", "project_build", "project_read_file", "project_apply_edit", "project_run_command",
                     "project_run_tests", "project_undo", "project_stop", "project_resume", "project_search_code",
                     "project_list_tree", "project_write_file"):
            self.assertIn(need, names)


if __name__ == "__main__":
    unittest.main()
