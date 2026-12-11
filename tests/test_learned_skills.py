"""1.9.6 Learn a skill from YouTube: mocked network (yt-dlp / transcript API) and mocked free models, real ffmpeg keyframes."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PEDBOT_NO_PIP"] = "1"

import learned_skills as ls  # noqa: E402

VTT = """WEBVTT
Kind: captions
Language: en

00:00:01.000 --> 00:00:04.000
Press <c>Shift A</c> and add a torus

00:00:04.000 --> 00:00:06.000
Press Shift A and add a torus

00:01:02.500 --> 00:01:05.000
set major radius to 1 metre and minor radius 0.4
"""

SKILL_MD = """---
name: blender-donut-basics
description: Use when modelling a donut in Blender with a torus, subdivision and icing.
---
# Blender donut basics
Source: Donut Tutorial - Blender Guru
## Steps
1. [0:01] Shift A > Mesh > Torus. Major radius 1 m, minor 0.4 m.
2. [1:02] Add a Subdivision Surface modifier, levels 2.
## Exact settings and hotkeys
| setting | value | where |
| Major radius | 1 m | Adjust Last Operation |
## Gotchas and fixes
- Apply scale with Ctrl A before modifiers.
"""


def make_video(path: Path) -> Path:
    ff = ls._ffmpeg()
    # three very different 2-second scenes -> scene detection should find the cuts
    cmd = [ff, "-y", "-loglevel", "error",
           "-f", "lavfi", "-i", "color=c=red:s=320x240:d=2", "-f", "lavfi", "-i", "testsrc=s=320x240:d=2", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=2",
           "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0,format=yuv420p", "-r", "25", str(path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return path


class Stub:
    def __init__(self):
        self.calls = []

    def __call__(self, prompt, images, tier):
        self.calls.append((tier, len(images)))
        if tier == "vision":
            return "0:02 Modifier panel: Subdivision Surface, Levels Viewport 2"
        if tier == "notes":
            return "1. [0:01] Shift A > Torus, major 1 m minor 0.4 m\n2. [1:02] Subdivision levels 2"
        return SKILL_MD


@unittest.skipUnless(ls._ffmpeg(), "ffmpeg missing")
class LearnTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ls_"))
        self.env = mock.patch.dict(os.environ, {"PEDBOT_SKILLS": str(self.tmp / "skills")})
        self.env.start()
        ls._cache["sig"] = None
        self.stub = Stub()
        ls.model_override = self.stub
        self.video = make_video(self.tmp / "src.mp4")

    def tearDown(self):
        ls.model_override = None
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _net(self):
        info = {"id": "abcdefghijk", "title": "Donut Tutorial", "channel": "Blender Guru", "duration": 600, "description": "",
                "chapters": [{"start": 0, "title": "Torus"}], "url": "https://www.youtube.com/watch?v=abcdefghijk"}

        def dl(url, work):
            p = Path(work) / "video.mp4"
            shutil.copy(self.video, p)
            return p
        return [mock.patch.object(ls, "video_info", return_value=info),
                mock.patch.object(ls, "fetch_transcript", return_value=(ls.parse_vtt(VTT), "mock")),
                mock.patch.object(ls, "download_video", side_effect=dl)]

    def test_urls(self):
        self.assertEqual(ls.video_id("https://youtu.be/dQw4w9WgXcQ?t=3"), "dQw4w9WgXcQ")
        self.assertEqual(ls.video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertTrue(ls.is_playlist("https://www.youtube.com/playlist?list=PLabc123"))
        self.assertFalse(ls.is_playlist("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        self.assertFalse(ls.start_learn("https://example.com/x")["ok"])

    def test_parse_vtt_dedupes_and_times(self):
        segs = ls.parse_vtt(VTT)
        self.assertEqual(segs[0], (1.0, "Press Shift A and add a torus"))
        self.assertEqual(len(segs), 2)
        self.assertAlmostEqual(segs[1][0], 62.5)

    def test_keyframes_scene_detection(self):
        frames = ls.keyframes(self.video, self.tmp / "kf")
        self.assertGreaterEqual(len(frames), 2)
        self.assertTrue(all(p.is_file() for _, p in frames))
        self.assertTrue(any(1.5 < t < 2.5 for t, _ in frames), [t for t, _ in frames])

    def test_transcript_falls_back_to_ytdlp_subtitles(self):
        class FakeApi:
            class YouTubeTranscriptApi:
                def fetch(self, *a, **k):
                    raise RuntimeError("TranscriptsDisabled")

        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def download(self, urls):
                Path(self.opts["outtmpl"].replace("%(ext)s", "en.vtt")).write_text(VTT, encoding="utf-8")

        fake_yt = types.SimpleNamespace(YoutubeDL=FakeYDL)
        with mock.patch.object(ls, "_need", side_effect=lambda m, p: FakeApi if m == "youtube_transcript_api" else fake_yt):
            segs, src = ls.fetch_transcript("https://youtu.be/abcdefghijk", "abcdefghijk", self.tmp, lambda m: None)
        self.assertEqual(src, "yt-dlp subtitles")
        self.assertIn("torus", segs[0][1])

    def test_learn_video_end_to_end(self):
        ps = self._net()
        for p in ps:
            p.start()
        try:
            r = ls.start_learn("https://www.youtube.com/watch?v=abcdefghijk")
            self.assertTrue(r["ok"])
            for _ in range(200):
                st = ls.job_status(r["job"])
                if st["status"] in ("done", "failed"):
                    break
                time.sleep(.1)
        finally:
            for p in ps:
                p.stop()
        self.assertEqual(st["status"], "done", st)
        res = st["result"]
        self.assertEqual(res["name"], "blender-donut-basics")
        self.assertGreaterEqual(res["keyframes"], 2)
        self.assertIn("vision", [c[0] for c in self.stub.calls], "keyframes must be read by the vision model")
        md = Path(res["path"]).read_text(encoding="utf-8")
        self.assertIn("Subdivision", md)
        d = Path(res["path"]).parent
        self.assertTrue((d / "meta.json").is_file() and (d / "transcript.txt").is_file())
        self.assertFalse((Path(os.environ["PEDBOT_SKILLS"]) / ".work").exists() and any((Path(os.environ["PEDBOT_SKILLS"]) / ".work").iterdir()))
        # library: list, search, prompt injection, read, delete
        names = [s["name"] for s in ls.learned_skills_list()["skills"]]
        self.assertEqual(names, ["blender-donut-basics"])
        self.assertEqual(ls.search("blender donut subdivision")[0]["skill"], "blender-donut-basics")
        block = ls.for_prompt("how do I model a donut in blender?")
        self.assertIn("Learned skills", block)
        self.assertIn("Torus", block)
        self.assertEqual(ls.for_prompt("what is the weather in Delhi"), "")
        self.assertTrue(ls.dispatch({"action": "read", "id": "blender-donut-basics"})["text"].startswith("---"))
        self.assertFalse(ls.delete_skill("../etc")["ok"])
        self.assertTrue(ls.dispatch({"action": "delete", "id": "blender-donut-basics"})["ok"])
        self.assertEqual(ls.learned_skills_list()["count"], 0)
        self.assertEqual(ls.for_prompt("how do I model a donut in blender?"), "")

    def test_playlist_makes_one_combined_skill(self):
        ps = self._net() + [mock.patch.object(ls, "playlist_entries", return_value={
            "title": "Donut course", "channel": "Blender Guru",
            "videos": [{"id": f"vid{i:08d}", "title": f"Part {i}", "url": f"https://www.youtube.com/watch?v=vid{i:08d}"} for i in (1, 2)]})]
        for p in ps:
            p.start()
        try:
            res = ls.learn("https://www.youtube.com/playlist?list=PLdonut", name="Donut course")
        finally:
            for p in ps:
                p.stop()
        self.assertEqual(res["name"], "donut-course")
        self.assertEqual(res["videos"], 2)
        self.assertEqual(sum(1 for c in self.stub.calls if c[0] == "notes"), 2)

    def test_model_failure_still_saves_notes_skill(self):
        def bad(prompt, images, tier):
            if tier == "skill":
                raise RuntimeError("free models busy")
            return "1. step one"
        ls.model_override = bad
        ps = self._net()
        for p in ps:
            p.start()
        try:
            res = ls.learn("https://www.youtube.com/watch?v=abcdefghijk")
        finally:
            for p in ps:
                p.stop()
        md = Path(res["path"]).read_text(encoding="utf-8")
        self.assertTrue(md.startswith("---"))
        self.assertIn("step one", md)

    def test_tools_registered(self):
        self.assertEqual({d["name"] for d in ls.DECLARATIONS}, set(ls.TOOLS))
        self.assertIn("learn_skill_from_youtube", ls.TOOLS)


if __name__ == "__main__":
    unittest.main()
