"""1.9.5 Python knowledge pack: files, retrieval, prompt wiring, python_run_check."""
import ast
import re
import threading
from pathlib import Path

import pytest

import agent_core
import python_knowledge as pk

GUIDES = Path(__file__).resolve().parent.parent / "python_guides"
FENCE = "```"


def test_pack_has_all_required_topics():
    names = set(pk.topics())
    need = {"coding_method", "debugging_playbook", "lang_basics", "lang_oop", "lang_exceptions_modules", "lang_typing",
            "lang_generators_decorators", "lang_async", "std_files_paths", "std_datetime_re", "std_collections_itertools",
            "std_subprocess_logging_argparse", "std_sqlite", "env_pip_venv_windows", "testing_pytest", "performance",
            "data_pandas", "data_numpy", "data_plotting", "data_excel_openpyxl", "data_sql_from_python",
            "automation_requests_scheduling", "automation_pc_pyautogui", "packaging_pyinstaller", "best_practices_style",
            "gui_tkinter", "web_flask_basics", "pedro_preferences", "class_exercises",
            "example_script_csv_tool", "example_pandas_analysis", "example_tkinter_app", "example_web_app"}
    assert need <= names, need - names


def test_every_file_is_well_formed():
    total = 0
    for path in GUIDES.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        total += len(text)
        assert text.count(FENCE) % 2 == 0, path.name
        if path.stem != "00_index":
            assert text.lstrip().startswith("<!-- keywords:"), path.name
    assert total > 100_000


def test_python_code_blocks_are_valid_syntax():
    for path in GUIDES.glob("*.md"):
        for m in re.finditer(FENCE + r"python\n(.*?)" + FENCE, path.read_text(encoding="utf-8"), re.S):
            try:
                ast.parse(m.group(1))
            except SyntaxError as exc:  # pragma: no cover
                pytest.fail(f"{path.name}: {exc}")


def test_chunks_fit_small_context_windows():
    data = pk._load()
    sizes = [len(ch["text"]) for info in data["files"].values() for ch in info["chunks"]]
    assert max(sizes) <= pk.MAX_CHUNK + 400
    assert len(sizes) > 150


@pytest.mark.parametrize("question, expected_file", [
    ("how do I read a csv with pandas", "data_pandas"),
    ("fix this KeyError: 'price' in my script", "debugging_playbook"),
    ("turn my script into an exe", "packaging_pyinstaller"),
    ("make a bar chart of sales by city in matplotlib", "data_plotting"),
    ("how do i make a virtual environment on windows", "env_pip_venv_windows"),
    ("explain decorators", "lang_generators_decorators"),
    ("pytest fixture for a temp file", "testing_pytest"),
    ("write a python program to check palindrome for my itvedant assignment", "class_exercises"),
    ("make a small tkinter app to track expenses", "example_tkinter_app"),
])
def test_retrieval_picks_the_right_file(question, expected_file):
    top = [r["file"] for r in pk.search(question, limit=4)]
    assert expected_file in top, (question, top)
    assert expected_file in pk.for_prompt(question)


def test_error_name_gets_a_known_fix():
    hints = pk.error_hints("Traceback ... KeyError: 'price'")
    assert hints and "KeyError" in hints[0]
    assert any("pip install" in h for h in pk.error_hints("ModuleNotFoundError: No module named 'cv2'"))


def test_sql_questions_pull_pedros_subquery_rule():
    block = pk.for_prompt("write a sql query for customers who ordered more than the average")
    assert "subquer" in block.lower() and "alias" in block.lower()


@pytest.mark.parametrize("text", ["open Chrome and go to youtube", "what's the weather today", "hello how are you",
                                  "my class starts at 5 pm", "send a whatsapp to Asha", "post my short on youtube"])
def test_non_code_messages_get_nothing(text):
    assert pk.for_prompt(text) == ""


def test_bot_wrapper_is_ignored_when_matching():
    wrapped = "[You are the bot 'Coder'. Role: write python. Tools you may use: python_run_check.\n]\n\nhello how are you"
    assert pk.user_part(wrapped) == "hello how are you"
    assert pk.for_prompt(wrapped) == ""
    assert "python" in pk.for_prompt(wrapped.replace("hello how are you", "fix my python script, it has a KeyError")).lower()


def test_prompt_block_respects_the_free_model_budget():
    q = "build a python script that reads a csv with pandas and makes a chart, fix the KeyError"
    assert len(pk.for_prompt(q)) < 6200
    assert len(pk.for_prompt(q, budget=2200, compact=True)) < 3600


def test_method_block_only_for_build_requests():
    assert "Coding method" in pk.for_prompt("write a python script that renames files")
    assert "Coding method" not in pk.for_prompt("what is a python decorator")


def test_system_prompt_uses_the_turn_text():
    agent_core._turn_text.value = "how do I read a csv with pandas"
    try:
        assert "Python reference" in agent_core.system_prompt()
        agent_core._turn_text.value = "open chrome"
        assert "Python reference" not in agent_core.system_prompt()
    finally:
        agent_core._turn_text.value = ""


def test_tools_and_prompt_are_wired():
    for name in ("python_guide", "python_knowledge_search", "python_run_check"):
        assert name in agent_core.TOOLS
        assert any(d["name"] == name for d in agent_core.TOOL_DECLARATIONS)
    assert "python_run_check" in agent_core.SYSTEM_PROMPT
    assert "Coding like an engineer" in agent_core.SYSTEM_PROMPT
    import groups, team_agent
    assert "python_run_check" in groups.GROUP_TOOLS
    assert "python_run_check" in team_agent.tools_for("coder")


def test_python_guide_tool():
    listing = pk.python_guide("list")
    assert listing["ok"] and "coding_method" in listing["topics"]
    assert "How to code well" in pk.python_guide("coding_method")["guide"]
    assert pk.python_guide("debugging playbook")["topic"] == "debugging_playbook"
    assert pk.python_guide("zzzz-nothing")["ok"] is False or pk.python_guide("zzzz-nothing").get("topic")
    found = pk.python_knowledge_search("KeyError in a dictionary")
    assert found["ok"] and found["results"] and found["known_fixes"]


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_core, "_path_is_allowed", lambda p: True)
    return tmp_path


def test_run_check_success(work):
    script = work / "ok.py"
    script.write_text("print('hello', 2 + 2)\n", encoding="utf-8")
    r = pk.python_run_check(str(script))
    assert r["ok"] and r["status"] == "ready" and "hello 4" in r["stdout"]


def test_run_check_reports_the_traceback_and_known_fix(work):
    script = work / "bad.py"
    script.write_text("rows = [{'name': 'a'}]\nprint(rows[0]['price'])\n", encoding="utf-8")
    r = pk.python_run_check(str(script))
    assert r["ok"] and r["status"] == "failed" and r["returncode"] != 0
    assert r["error_line"].startswith("KeyError")
    assert "bad.py" in r["where"] and "line 2" in r["where"]
    assert "rows[0]['price']" in r["code"]
    assert r["known_fixes"] and "next" in r


def test_run_check_syntax_error_and_compile_mode(work):
    script = work / "syn.py"
    script.write_text("def f(:\n    pass\n", encoding="utf-8")
    r = pk.python_run_check(str(script))
    assert r["status"] == "failed" and "SyntaxError" in r["error_line"]
    good = work / "good.py"
    good.write_text("x = 1\n", encoding="utf-8")
    assert pk.python_run_check(str(good), mode="compile")["status"] == "ready"


def test_run_check_timeout_and_args(work):
    loop = work / "loop.py"
    loop.write_text("import time\nwhile True:\n    time.sleep(0.1)\n", encoding="utf-8")
    r = pk.python_run_check(str(loop), timeout_seconds=5)
    assert r["status"] == "failed" and r["returncode"] == 124 and "Timed out" in r["stderr"]
    args = work / "args.py"
    args.write_text("import sys\nprint(sys.argv[1:])\n", encoding="utf-8")
    assert "['a', 'b c']" in pk.python_run_check(str(args), args="a 'b c'")["stdout"]


def test_run_check_pytest_mode(work):
    (work / "test_x.py").write_text("def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8")
    r = pk.python_run_check(str(work), mode="test")
    assert r["ok"] and r["status"] == "ready" and "1 passed" in r["stdout"]
    (work / "test_y.py").write_text("def test_bad():\n    assert 1 == 2\n", encoding="utf-8")
    assert pk.python_run_check(str(work), mode="test")["status"] == "failed"


def test_run_check_refuses_a_secret_in_the_script(work, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "FAKE-test-key-123")
    script = work / "leak.py"
    script.write_text("KEY = 'FAKE-test-key-123'\n", encoding="utf-8")
    assert pk.python_run_check(str(script))["ok"] is False


def test_coding_loop_prompts_carry_the_method():
    import app_builder, code_loop, inspect
    assert "COMPLETE" in code_loop.code_engineer.__code__.co_consts.__repr__() or "COMPLETE" in inspect.getsource(code_loop)
    assert "no placeholders" in app_builder.FILE_PROMPT and "ROOT CAUSE" in app_builder.FIX_PROMPT
    app_builder.FILE_PROMPT.format(path="a", spec="s", files="f", context="")
    app_builder.FIX_PROMPT.format(problems="p", snapshot="s")


def test_self_heal_prompt_gets_known_fixes(monkeypatch):
    import self_heal
    seen = {}

    class Resp:
        text = "print(1)"

    class Models:
        def generate_content(self, model, contents):
            seen["prompt"] = contents
            return Resp()

    class Client:
        models = Models()

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(agent_core, "genai_client_override", lambda key: Client())
    self_heal.gemini_rewrite("print(x)", "NameError: name 'x' is not defined")
    assert "KNOWN FIXES" in seen["prompt"] and "NameError" in seen["prompt"]


def test_threadsafe_loading():
    pk.reset()
    out = []
    threads = [threading.Thread(target=lambda: out.append(len(pk.topics()))) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(set(out)) == 1 and out[0] >= 33
