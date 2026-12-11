"""1.9.6 Stickman Animator: script handling, slow motion by extra frames, and a short end-to-end 1080x1920 60 fps render."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PEDBOT_STICKMAN_NO_MODEL"] = "1"
os.environ.setdefault("PEDBOT_NO_PIP", "1")

import stickman_anim as sm  # noqa: E402

HAVE = not sm.missing_deps() and bool(sm.ffmpeg_exe())
SHORT = {"title": "Quick Test", "fighters": [{"name": "Blue", "color": "blue"}, {"name": "Red", "color": "red"}],
         "beats": [{"type": "approach"}, {"type": "combo", "who": "A", "moves": ["jab", "kick"], "blocked": [True, False]},
                   {"type": "finisher", "who": "A", "move": "spin_kick"}]}


class ScriptTests(unittest.TestCase):
    def test_normalise_drops_unknown_beats_and_accepts_json_text(self):
        sc = sm.normalise_script(json.dumps({"title": "T", "beats": [{"type": "Close-Up", "who": "B"}, {"type": "teleport"},
                                                                     {"type": "finisher"}]}))
        kinds = [b["type"] for b in sc["beats"]]
        self.assertIn("close_up", kinds)
        self.assertNotIn("teleport", kinds)
        self.assertEqual(len(sc["fighters"]), 2)

    def test_brief_fallback_reads_colours_and_has_a_finisher(self):
        sc = sm.script_from_brief("Green and Purple fight on a rooftop with a big kick", use_model=False)
        names = " ".join(f["name"].lower() for f in sc["fighters"])
        self.assertIn("green", names)
        self.assertIn("purple", names)
        kinds = [b["type"] for b in sc["beats"]]
        self.assertIn("finisher", kinds)
        self.assertIn("close_up", kinds)

    def test_slow_motion_adds_frames_and_never_changes_fps(self):
        base = dict(SHORT, beats=[b for b in SHORT["beats"]])
        S = sm.Scene(sm.normalise_script(base))
        ts = S.time_map(60)
        self.assertGreater(len(ts), int(S.end * 60) + 10, "slow motion should add frames")
        steps = [b - a for a, b in zip(ts, ts[1:])]
        self.assertTrue(all(s > 0 for s in steps), "time must only go forward")
        self.assertLessEqual(max(steps), 1 / 60 + 1e-6, "never faster than real time (no speed-up)")
        self.assertLess(min(steps), 1 / 60 * .5, "slow-mo frames step through scene time slower")

    def test_camera_cuts_and_close_ups_exist(self):
        S = sm.Scene(sm.script_from_brief("Blue and Red fight", use_model=False))
        self.assertTrue(any(c[1][0] == "head" for c in S.cam), "needs an emotional close-up")
        self.assertTrue(S.sparks and S.shakes)

    def test_tools_registered(self):
        self.assertIn("make_stickman_animation", sm.TOOLS)
        self.assertEqual({d["name"] for d in sm.DECLARATIONS}, set(sm.TOOLS))


@unittest.skipUnless(HAVE, "skia-python / ffmpeg not installed")
class RenderTests(unittest.TestCase):
    def test_single_frame_is_drawn(self):
        S = sm.Scene(sm.normalise_script(SHORT))
        R = sm.Renderer(S, 270, 480)
        a = R.render(len(R.ts) // 2)
        self.assertEqual(a.shape[:2], (480, 270))
        self.assertGreater(float(a.std()), 10)

    def test_end_to_end_short_render(self):
        out = Path(tempfile.mkdtemp(prefix="sm_e2e_"))
        try:
            res = sm.build(sm.normalise_script(SHORT), out, workers=4, log=lambda m: None)
            video, thumb = Path(res["video"]), Path(res["thumbnail"])
            self.assertTrue(video.is_file() and thumb.is_file())
            ff = sm.ffmpeg_exe()
            info = subprocess.run([ff, "-hide_banner", "-i", str(video)], capture_output=True, text=True).stderr
            self.assertRegex(info, r"1080x1920")
            self.assertRegex(info, r"\b60 fps")
            self.assertIn("Audio: aac", info)
            from PIL import Image

            self.assertEqual(Image.open(thumb).size, (1080, 1920))
            meter = subprocess.run([ff, "-hide_banner", "-nostats", "-i", str(video), "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                                   capture_output=True, text=True).stderr
            lufs = float(re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", meter)[-1])
            self.assertAlmostEqual(lufs, -14.0, delta=1.0)
            self.assertEqual(res["fps"], 60)
            self.assertGreater(res["frames"], 300)
        finally:
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
