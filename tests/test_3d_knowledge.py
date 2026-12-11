"""1.9.6 3D: knowledge pack (Ursina, Panda3D, ModernGL/PyOpenGL, Blender bpy, three.js), Project Builder 3D kinds and the
screenshot check, with a real headless 3D render when ModernGL can open an OpenGL context."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import project_builder as pb  # noqa: E402
import python_knowledge as pk  # noqa: E402

GUIDES = Path(__file__).resolve().parents[1] / "python_guides"
FENCE = chr(96) * 3


def blocks(md: str, lang: str = "python") -> dict[str, str]:
    """### path headings followed by a fenced block -> {path: code}."""
    out = {}
    for m in re.finditer(r"### (\S+)\n" + FENCE + lang + r"\n(.*?)\n" + FENCE, md, re.S):
        out[m.group(1)] = m.group(2) + "\n"
    return out


def gl_ok() -> bool:
    try:
        import moderngl
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401

        try:
            moderngl.create_standalone_context(require=330, backend="egl").release()
        except Exception:
            moderngl.create_standalone_context(require=330).release()
        return True
    except Exception:
        return False


GL = gl_ok()


class GuideTests(unittest.TestCase):
    NAMES = ["3d_overview", "3d_ursina", "3d_panda3d", "3d_opengl_moderngl", "3d_blender_bpy", "3d_threejs_web",
             "example_3d_ursina_game", "example_3d_panda3d_pbr", "example_3d_moderngl_pbr", "example_3d_threejs", "example_3d_blender_scene"]

    def setUp(self):
        pk.reset()

    def test_files_and_index(self):
        for n in self.NAMES:
            text = (GUIDES / f"{n}.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("<!-- keywords:"), n)
        index = (GUIDES / "00_index.md").read_text(encoding="utf-8")
        for n in self.NAMES[:6]:
            self.assertIn(n, index)

    def test_full_quality_is_default_with_performance_fallback(self):
        text = (GUIDES / "3d_overview.md").read_text(encoding="utf-8")
        for need in ("PBR", "shadow", "bloom", "SSAO", "uncapped", "--performance", "--screenshot"):
            self.assertIn(need, text)

    def test_search_finds_3d(self):
        cases = {"make a 3d game in python where I walk around": "ursina", "ursina first person controller collisions": "3d_ursina",
                 "panda3d pbr shadows": "panda3d", "moderngl shader shadow map": "moderngl", "blender bpy script eevee": "blender",
                 "three.js website with bloom": "threejs"}
        for q, want in cases.items():
            files = [h["file"] for h in pk.search(q)][:4]
            self.assertTrue(any(want in f for f in files), (q, files))
        self.assertEqual(pk.strength("make an ursina game"), 2)
        self.assertGreaterEqual(pk.strength("build a 3d game"), 1)

    def test_example_code_compiles(self):
        n = 0
        for f in GUIDES.glob("example_3d_*.md"):
            for path, code in blocks(f.read_text(encoding="utf-8")).items():
                ast.parse(code, path)
                n += 1
        self.assertGreaterEqual(n, 9)
        html = blocks((GUIDES / "example_3d_threejs.md").read_text(encoding="utf-8"), "html")["threejs_scene/index.html"]
        self.assertIn("</script>", html)
        self.assertNotIn("<" + chr(92) + "/script>", html)
        for need in ("MeshPhysicalMaterial", "PCFSoftShadowMap", "UnrealBloomPass", "GTAOPass", "performance", "__frames"):
            self.assertIn(need, html)

    def test_blender_example_passes_run_blender_task_checks(self):
        import blender_task

        code = blocks((GUIDES / "example_3d_blender_scene.md").read_text(encoding="utf-8"))["blender_bpy/make_scene.py"]
        self.assertIsNone(blender_task._check_script(code))
        for need in ("Principled BSDF", "BEVEL", "SUBSURF", "BLENDER_EEVEE", "--performance"):
            self.assertIn(need, code)

    def test_ursina_game_logic_runs(self):
        code = blocks((GUIDES / "example_3d_ursina_game.md").read_text(encoding="utf-8"))
        ns: dict = {}
        exec(compile(code["ursina_game/game_logic.py"], "game_logic", "exec"), ns)
        g = ns["GameState"](coins=[ns["Coin"](0, 0), ns["Coin"](5, 5)])
        self.assertEqual(g.try_pickup(0.2, 0.2), [0])
        g.try_pickup(5, 5)
        self.assertTrue(g.won)


def png(path: Path, kind: str) -> Path:
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (320, 180), (0, 0, 0) if kind == "black" else (40, 60, 90))
    if kind == "scene":
        d = ImageDraw.Draw(im)
        for i in range(8):
            d.ellipse((20 + i * 35, 60, 50 + i * 35, 90 + i * 5), fill=(200, 120 + i * 10, 60))
    im.save(path)
    return path


class ImageCheckTests(unittest.TestCase):
    def test_blank_black_and_drawn(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            self.assertFalse(pb.image_check(tmp / "missing.png")[0])
            self.assertFalse(pb.image_check(png(tmp / "flat.png", "flat"))[0])
            self.assertFalse(pb.image_check(png(tmp / "black.png", "black"))[0])
            self.assertTrue(pb.image_check(png(tmp / "scene.png", "scene"))[0])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ProjectBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pb3d"))
        self.env = mock.patch.dict(os.environ, {"PEDBOT_PROJECTS": str(self.tmp / "p"), "PEDBOT_NO_PIP": "1", "PEDBOT_NO_VISION": "1"})
        self.env.start()
        self.reg = mock.patch.object(pb, "_registry_file", lambda: self.tmp / "reg.json")
        self.reg.start()
        self.old = pb.BACKOFF
        pb.BACKOFF = [0]
        pb._threads.clear()

    def tearDown(self):
        for t in list(pb._threads.values()):
            t.join(timeout=60)
        pb._threads.clear()
        pb.model_override = None
        pb.BACKOFF = self.old
        self.reg.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)


class Template3DTests(ProjectBase):
    def test_3d_game_template_plans_full_quality(self):
        seen = []

        def stub(prompt, tier):
            seen.append(prompt)
            return json.dumps({"title": "Coin Hunt", "packages": ["ursina", "pytest"], "files": [{"path": "main.py", "purpose": "game"}],
                               "milestones": [{"title": "Game", "files": ["main.py"], "check": "shot python main.py"}]})

        pb.model_override = stub
        res = pb.create("", template="3d-game")
        self.assertTrue(res["ok"], res)
        st = pb.load_state(Path(res["path"]))
        self.assertEqual(st["kind"], "ursina")
        self.assertEqual(st["name"], "My 3D Game")
        for need in ("first-person", "PBR", "4096", "--performance", "--screenshot", "Ursina", "shot python main.py"):
            self.assertIn(need, seen[0])
        prompt = pb.step_prompt(Path(res["path"]), st, 0, "", "code")
        self.assertIn("full quality is the default", prompt)
        self.assertIn("ursina", prompt.lower())
        self.assertEqual({t["id"] for t in pb.dispatch({"action": "templates"})["templates"]} >= {"3d-game", "3d-web", "3d-viewer"}, True)
        for k in ("ursina", "panda3d", "moderngl", "threejs", "blender"):
            self.assertIn(k, pb.KINDS)


SCENE_APP = '''"""Tiny app whose --screenshot writes a picture (stands in for a game when there is no GPU)."""
import sys
from PIL import Image, ImageDraw

if "--screenshot" in sys.argv:
    out = sys.argv[sys.argv.index("--screenshot") + 1]
    im = Image.new("RGB", (320, 180), COLOR)
    d = ImageDraw.Draw(im)
    if DRAW:
        for i in range(6):
            d.ellipse((20 + i * 45, 50, 60 + i * 45, 90 + i * 8), fill=(220, 140 + i * 15, 70))
    im.save(out)
'''


class ShotLoopTests(ProjectBase):
    def test_black_screenshot_is_fed_back_and_fixed(self):
        tries = {"n": 0}

        def stub(prompt, tier):
            if "Plan a COMPLETE" in prompt:
                return json.dumps({"title": "Viewer", "files": [{"path": "main.py", "purpose": "app"}],
                                   "milestones": [{"title": "Draw the scene", "files": ["main.py"], "check": "shot python main.py"}]})
            tries["n"] += 1
            body = SCENE_APP.replace("COLOR", "(0, 0, 0)").replace("DRAW", "False") if tries["n"] == 1 else \
                SCENE_APP.replace("COLOR", "(30, 40, 60)").replace("DRAW", "True")
            if tries["n"] == 2:
                assert "almost black" in prompt or "flat colour" in prompt, prompt[-800:]
            return "=== FILE: main.py ===\n" + body + "=== END FILE ===\n=== NOTE: scene ==="

        pb.model_override = stub
        res = pb.create("Viewer", "A small 3D viewer that draws a scene", "moderngl")
        root = Path(res["path"])
        pb.build("Viewer")
        pb._threads["Viewer"].join(timeout=120)
        st = pb.load_state(root)
        self.assertEqual(st["status"], "done", st["log"][-4:])
        self.assertEqual(st["milestones"][0]["attempts"], 2)
        self.assertTrue(st["shots"])
        self.assertTrue((root / st["shots"][-1]).is_file())
        img = pb.dispatch({"action": "image", "project": "Viewer", "path": st["shots"][-1]})
        self.assertTrue(img["data"].startswith("data:image/png;base64,"))
        self.assertFalse(pb.dispatch({"action": "image", "project": "Viewer", "path": "main.py"})["ok"])


@unittest.skipUnless(GL, "no OpenGL 3.3 context (ModernGL) on this machine")
class RealRender3DTests(ProjectBase):
    def test_project_builder_builds_moderngl_pbr_app_and_checks_screenshot(self):
        code = blocks((GUIDES / "example_3d_moderngl_pbr.md").read_text(encoding="utf-8"))

        def stub(prompt, tier):
            if "Plan a COMPLETE" in prompt:
                return json.dumps({"title": "PBR Gallery", "packages": ["moderngl", "numpy", "pillow", "pygame"],
                                   "files": [{"path": p.split("/")[-1], "purpose": "renderer"} for p in code],
                                   "milestones": [{"title": "Math helpers", "files": ["mathutil.py"], "check": ""},
                                                  {"title": "Renderer and window", "files": ["renderer.py", "main.py"], "check": "shot python main.py"}]})
            if "CURRENT MILESTONE 1" in prompt:
                return "=== FILE: mathutil.py ===\n" + code["moderngl_pbr/mathutil.py"] + "=== END FILE ===\n"
            return ("=== FILE: renderer.py ===\n" + code["moderngl_pbr/renderer.py"] + "=== END FILE ===\n"
                    "=== FILE: main.py ===\n" + code["moderngl_pbr/main.py"] + "=== END FILE ===\n")

        pb.model_override = stub
        res = pb.create("PBR Gallery", "A ModernGL PBR gallery", "moderngl")
        root = Path(res["path"])
        pb.build("PBR Gallery")
        pb._threads["PBR Gallery"].join(timeout=300)
        st = pb.load_state(root)
        self.assertEqual(st["status"], "done", st["log"][-4:])
        shot = root / st["shots"][-1]
        ok, why = pb.image_check(shot)
        self.assertTrue(ok, why)
        from PIL import Image

        with Image.open(shot) as im:
            self.assertEqual(im.size, (1280, 720))
            r, g, b = im.convert("RGB").resize((1, 1)).getpixel((0, 0))
            self.assertGreater(r + g + b, 60)     # lit, not black

    def test_performance_mode_renders_too(self):
        code = blocks((GUIDES / "example_3d_moderngl_pbr.md").read_text(encoding="utf-8"))
        d = self.tmp / "mgl"
        d.mkdir()
        for p, c in code.items():
            (d / p.split("/")[-1]).write_text(c, encoding="utf-8")
        sys.path.insert(0, str(d))
        try:
            import importlib

            renderer = importlib.import_module("renderer")
            for perf in (False, True):
                out = d / f"shot_{perf}.png"
                renderer.render_png(str(out), size=(640, 360), performance=perf)
                self.assertTrue(pb.image_check(out)[0])
        finally:
            sys.path.remove(str(d))
            for m in ("renderer", "mathutil"):
                sys.modules.pop(m, None)


@unittest.skipUnless(pb._node_exe() and pb._browser_exe() and os.environ.get("PEDBOT_WEB_SHOT_TEST") == "1",
                     "set PEDBOT_WEB_SHOT_TEST=1 with Node + Chrome/Edge to run the headless web screenshot test")
class WebShotTests(ProjectBase):
    def test_canvas_page_screenshot(self):
        root = self.tmp / "web"
        root.mkdir()
        (root / "index.html").write_text(
            "<!doctype html><canvas id=c width=1280 height=720></canvas><script>const x=document.getElementById('c').getContext('2d');"
            "function f(t){x.fillStyle='#123';x.fillRect(0,0,1280,720);for(let i=0;i<9;i++){x.fillStyle='hsl('+i*40+',70%,60%)';"
            "x.beginPath();x.arc(120+i*120,360+Math.sin(t/300+i)*80,50,0,7);x.fill();}window.__frames=(window.__frames||0)+1;"
            "requestAnimationFrame(f)}requestAnimationFrame(f);</script>", encoding="utf-8")
        ok, msg, path = pb.shot(root, "shot index.html", "web")
        self.assertTrue(ok, msg)
        self.assertTrue(Path(path).is_file())


if __name__ == "__main__":
    unittest.main()
