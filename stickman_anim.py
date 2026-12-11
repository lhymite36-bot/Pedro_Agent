r"""1.9.6 Stickman Animator: Alan Becker-style stickman fight videos from a short script or a one-line brief.

Adapted from our stickman pipeline (parts 1-5): eased camera with smooth follow and hard cuts, close-ups for emotion,
punch-ins on impacts, expressive faces, combo choreography with blocks/dodges, hit sparks, shakes, speed lines and
focus lines. Slow motion is made by rendering MORE frames per scene-second (time remap) - playback speed is never
changed and nothing is sped up. Procedural music + SFX (numpy), loudness normalised to -14 LUFS (two-pass ffmpeg
loudnorm). Output: 1080x1920 at 60 fps (H.264 + AAC) plus a thumbnail. Free tools only: numpy, skia-python, Pillow,
ffmpeg (imageio-ffmpeg ships one on Windows).

Script (JSON):
{"title": "Blue vs Red", "fighters": [{"name": "Blue", "color": "#2f7bff"}, {"name": "Red", "color": "#ff3b3b"}],
 "beats": [{"type": "intro"}, {"type": "approach"}, {"type": "close_up", "who": "B", "emotion": "angry", "text": "You again?"},
           {"type": "combo", "who": "A", "moves": ["jab", "cross", "kick"], "blocked": [true, false, false]},
           {"type": "dodge", "who": "B"}, {"type": "exchange", "count": 3},
           {"type": "finisher", "who": "A", "move": "spin_kick"}, {"type": "victory", "who": "A"}]}
"""

from __future__ import annotations

import bisect
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Any

W, H, FPS = 1080, 1920, 60
SR = 48000
LUFS = -14.0
MOVES = ("jab", "cross", "hook", "uppercut", "kick", "roundhouse", "spin_kick", "elbow", "knee", "sweep")
BEATS = ("intro", "approach", "close_up", "taunt", "combo", "dodge", "exchange", "slowmo", "finisher", "victory", "pause")
EMOTIONS = ("neutral", "determined", "angry", "smirk", "shock", "hurt", "happy", "scared", "dizzy", "pain")
MAX_SECONDS = 90.0

# ------------------------------------------------------------------ small math
def clamp(v: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if v < a else b if v > b else v


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def ease(u: float, kind: str = "io") -> float:
    u = clamp(u)
    if kind == "lin":
        return u
    if kind == "in":
        return u * u * u
    if kind == "out":
        return 1 - (1 - u) ** 3
    if kind == "expo":
        return 1 - 2 ** (-10 * u) if u < 1 else 1.0
    if kind == "back":
        c = 1.70158
        return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2
    if kind == "snap":
        return 1 - (1 - u) ** 5
    return 4 * u ** 3 if u < .5 else 1 - (-2 * u + 2) ** 3 / 2


def hexcol(s: Any, default=(40, 120, 255)) -> tuple[int, int, int]:
    if isinstance(s, (list, tuple)) and len(s) >= 3:
        return tuple(int(clamp(v, 0, 255)) for v in s[:3])  # type: ignore[return-value]
    m = re.match(r"#?([0-9a-fA-F]{6})$", str(s or "").strip())
    if not m:
        named = {"blue": (47, 123, 255), "red": (255, 59, 59), "green": (40, 200, 90), "orange": (255, 140, 30), "purple": (150, 80, 240),
                 "yellow": (255, 210, 40), "black": (30, 30, 36), "pink": (255, 90, 170), "cyan": (40, 210, 230)}
        return named.get(str(s or "").lower().strip(), default)
    v = m.group(1)
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


# ------------------------------------------------------------------ poses (degrees; 0 = straight down, + = forward)
P = dict(lean=0, sh_f=0, el_f=0, sh_b=0, el_b=0, hip_f=0, kn_f=0, hip_b=0, kn_b=0)
POSES: dict[str, dict[str, float]] = {
    "idle": dict(lean=3, sh_f=15, el_f=20, sh_b=-10, el_b=15, hip_f=8, kn_f=5, hip_b=-8, kn_b=5),
    "guard": dict(lean=8, sh_f=55, el_f=105, sh_b=35, el_b=115, hip_f=22, kn_f=28, hip_b=-20, kn_b=16),
    "walk1": dict(lean=7, sh_f=-25, el_f=35, sh_b=35, el_b=35, hip_f=30, kn_f=8, hip_b=-24, kn_b=34),
    "walk2": dict(lean=7, sh_f=35, el_f=35, sh_b=-25, el_b=35, hip_f=-24, kn_f=34, hip_b=30, kn_b=8),
    "windup": dict(lean=-10, sh_f=-35, el_f=95, sh_b=25, el_b=105, hip_f=12, kn_f=30, hip_b=-28, kn_b=22),
    "jab": dict(lean=14, sh_f=92, el_f=0, sh_b=38, el_b=112, hip_f=26, kn_f=20, hip_b=-26, kn_b=10),
    "cross": dict(lean=24, sh_f=45, el_f=105, sh_b=94, el_b=0, hip_f=32, kn_f=30, hip_b=-32, kn_b=4),
    "hook": dict(lean=18, sh_f=88, el_f=75, sh_b=30, el_b=110, hip_f=24, kn_f=24, hip_b=-24, kn_b=12),
    "uppercut": dict(lean=-12, sh_f=155, el_f=35, sh_b=20, el_b=100, hip_f=18, kn_f=8, hip_b=-22, kn_b=4),
    "elbow": dict(lean=20, sh_f=95, el_f=140, sh_b=30, el_b=110, hip_f=26, kn_f=24, hip_b=-26, kn_b=12),
    "kick": dict(lean=-16, sh_f=35, el_f=85, sh_b=-35, el_b=65, hip_f=96, kn_f=0, hip_b=-6, kn_b=6),
    "knee": dict(lean=10, sh_f=70, el_f=100, sh_b=50, el_b=100, hip_f=100, kn_f=120, hip_b=-8, kn_b=6),
    "roundhouse": dict(lean=-32, sh_f=20, el_f=80, sh_b=-50, el_b=50, hip_f=112, kn_f=6, hip_b=-4, kn_b=4),
    "spin_kick": dict(lean=-38, sh_f=-30, el_f=60, sh_b=60, el_b=60, hip_f=118, kn_f=0, hip_b=-6, kn_b=10),
    "sweep": dict(lean=30, sh_f=60, el_f=60, sh_b=-20, el_b=40, hip_f=85, kn_f=0, hip_b=-10, kn_b=120),
    "block": dict(lean=0, sh_f=72, el_f=145, sh_b=62, el_b=148, hip_f=18, kn_f=26, hip_b=-16, kn_b=22),
    "dodge": dict(lean=-34, sh_f=30, el_f=95, sh_b=10, el_b=95, hip_f=32, kn_f=52, hip_b=-12, kn_b=42),
    "hurt": dict(lean=-26, sh_f=-45, el_f=30, sh_b=-62, el_b=22, hip_f=16, kn_f=22, hip_b=-22, kn_b=26),
    "fly": dict(lean=-55, sh_f=-110, el_f=30, sh_b=-130, el_b=25, hip_f=45, kn_f=60, hip_b=12, kn_b=70),
    "down": dict(lean=0, sh_f=-160, el_f=10, sh_b=-140, el_b=20, hip_f=10, kn_f=5, hip_b=-5, kn_b=10),
    "taunt": dict(lean=-6, sh_f=165, el_f=25, sh_b=-15, el_b=20, hip_f=10, kn_f=6, hip_b=-10, kn_b=8),
    "victory": dict(lean=-6, sh_f=172, el_f=10, sh_b=168, el_b=12, hip_f=12, kn_f=6, hip_b=-12, kn_b=6),
    "crouch": dict(lean=20, sh_f=50, el_f=110, sh_b=30, el_b=120, hip_f=70, kn_f=110, hip_b=10, kn_b=110),
    "jump": dict(lean=5, sh_f=120, el_f=40, sh_b=100, el_b=40, hip_f=70, kn_f=110, hip_b=40, kn_b=110),
}
HAND = {"jab": "f", "cross": "b", "hook": "f", "uppercut": "f", "elbow": "f", "kick": "ff", "knee": "ff", "roundhouse": "ff",
        "spin_kick": "ff", "sweep": "ff"}

# expression params: lid, slant (+angry), pup, squeeze, happy, mo (mouth open), mc (curve: + smile), teeth, sweat, shake
EXPR = {
    "neutral": dict(lid=.1, slant=0, pup=.8, squeeze=0, happy=0, mo=0, mc=0, teeth=0, sweat=0, shake=0),
    "determined": dict(lid=.35, slant=.7, pup=.7, squeeze=0, happy=0, mo=0, mc=-.3, teeth=0, sweat=0, shake=0),
    "angry": dict(lid=.3, slant=1.2, pup=.6, squeeze=0, happy=0, mo=.45, mc=-.8, teeth=1, sweat=0, shake=.5),
    "smirk": dict(lid=.45, slant=.4, pup=.7, squeeze=0, happy=0, mo=0, mc=.7, teeth=0, sweat=0, shake=0, asym=1),
    "shock": dict(lid=0, slant=-.6, pup=.35, squeeze=0, happy=0, mo=.8, mc=-.2, teeth=0, sweat=.6, shake=.4),
    "hurt": dict(lid=.2, slant=-.5, pup=.5, squeeze=1, happy=0, mo=.5, mc=-.6, teeth=1, sweat=.3, shake=.6),
    "pain": dict(lid=.2, slant=-.6, pup=.5, squeeze=1, happy=0, mo=.7, mc=-.8, teeth=0, sweat=.5, shake=.8),
    "happy": dict(lid=0, slant=-.2, pup=.8, squeeze=0, happy=1, mo=.55, mc=.9, teeth=0, sweat=0, shake=0),
    "scared": dict(lid=0, slant=-1.0, pup=.3, squeeze=0, happy=0, mo=.35, mc=-.5, teeth=1, sweat=1, shake=1),
    "dizzy": dict(lid=.55, slant=-.4, pup=.4, squeeze=0, happy=0, mo=.3, mc=-.3, teeth=0, sweat=.2, shake=0, spiral=1),
}

# skeleton sizes (metres)
THIGH, SHIN, TORSO, NECK, HEADR, UARM, FARM = .46, .46, .56, .07, .25, .33, .31


def _dir(angle_from_down: float, face: float) -> tuple[float, float]:
    a = math.radians(angle_from_down)
    return math.sin(a) * face, -math.cos(a)


def _rot(p, c, deg):
    a = math.radians(deg)
    x, y = p[0] - c[0], p[1] - c[1]
    return c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a)


def skeleton(s: dict[str, Any]) -> dict[str, tuple[float, float]]:
    """Joint positions in world metres (y up) for a fighter state."""
    f = s["face"]
    pz = s["pose"]
    legs = []
    for side in ("f", "b"):
        th = _dir(pz["hip_" + side], f)
        sh = _dir(pz["hip_" + side] - pz["kn_" + side], f)
        legs.append((th, sh))
    drop = max(-(th[1] * THIGH + sh[1] * SHIN) for th, sh in legs)
    hip = (s["x"], s["y"] + drop)
    J: dict[str, tuple[float, float]] = {"hip": hip}
    for side, (th, sh) in zip(("f", "b"), legs):
        knee = (hip[0] + th[0] * THIGH, hip[1] + th[1] * THIGH)
        J["knee_" + side] = knee
        J["foot_" + side] = (knee[0] + sh[0] * SHIN, knee[1] + sh[1] * SHIN)
    up = (math.sin(math.radians(pz["lean"])) * f, math.cos(math.radians(pz["lean"])))
    neck = (hip[0] + up[0] * TORSO, hip[1] + up[1] * TORSO)
    J["neck"] = neck
    J["head"] = (neck[0] + up[0] * (NECK + HEADR), neck[1] + up[1] * (NECK + HEADR))
    lean = pz["lean"]
    for side in ("f", "b"):
        ua = _dir(pz["sh_" + side] + (-lean if f > 0 else -lean) * 0 - 0, f)
        el = (neck[0] + ua[0] * UARM, neck[1] + ua[1] * UARM)
        fa = _dir(pz["sh_" + side] + pz["el_" + side], f)
        J["elbow_" + side] = el
        J["hand_" + side] = (el[0] + fa[0] * FARM, el[1] + fa[1] * FARM)
    if s.get("rot"):
        c = hip
        for k in list(J):
            J[k] = _rot(J[k], c, s["rot"] * f)
        # rotated bodies (flying, lying down): y is the height of the lowest point above the ground
        low = min(min(p[1] for k, p in J.items() if k != "head") - .03, J["head"][1] - HEADR)
        dy = s["y"] - low
        J = {k: (p[0], p[1] + dy) for k, p in J.items()}
    return J


# ------------------------------------------------------------------ scene compile (script -> tracks, camera, events)
class Fighter:
    def __init__(self, key: str, name: str, color, x: float, face: float):
        self.id, self.name, self.color = key, name, hexcol(color)
        self.keys: list[tuple[float, dict]] = []      # (t, {x, y, face, rot, pose})
        self.exprs: list[tuple[float, str]] = [(0.0, "neutral")]
        self.x, self.face = x, face
        self.tint: list[float] = []

    def key(self, t: float, pose: str | dict, x: float | None = None, y: float = 0.0, rot: float = 0.0, e: str = "io",
            face: float | None = None) -> None:
        if x is not None:
            self.x = x
        if face is not None:
            self.face = face
        pz = dict(POSES[pose]) if isinstance(pose, str) else dict(pose)
        self.keys.append((t, dict(x=self.x, y=y, face=self.face, rot=rot, pose=pz, e=e)))

    def expr(self, t: float, name: str) -> None:
        self.exprs.append((t, name if name in EXPR else "neutral"))

    def finish(self) -> None:
        self.keys.sort(key=lambda k: k[0])
        self.exprs.sort(key=lambda k: k[0])
        self._kt = [k[0] for k in self.keys]
        self._et = [k[0] for k in self.exprs]

    def state(self, t: float) -> dict[str, Any]:
        i = max(0, bisect.bisect_right(self._kt, t) - 1)
        a = self.keys[i][1]
        if i + 1 >= len(self.keys):
            return dict(a)
        t0, t1 = self.keys[i][0], self.keys[i + 1][0]
        b = self.keys[i + 1][1]
        u = ease((t - t0) / max(1e-6, t1 - t0), b["e"])
        pose = {k: lerp(a["pose"][k], b["pose"][k], u) for k in a["pose"]}
        face = a["face"] if u < .5 else b["face"]
        return dict(x=lerp(a["x"], b["x"], u), y=lerp(a["y"], b["y"], u), face=face, rot=lerp(a["rot"], b["rot"], u), pose=pose)

    def expression(self, t: float) -> dict[str, float]:
        i = max(0, bisect.bisect_right(self._et, t) - 1)
        cur = EXPR[self.exprs[i][1]]
        if i == 0:
            return dict(cur)
        prev = EXPR[self.exprs[i - 1][1]]
        u = clamp((t - self.exprs[i][0]) / .08)
        return {k: lerp(prev.get(k, 0), cur.get(k, 0), u) for k in set(prev) | set(cur)}


class Scene:
    def __init__(self, script: dict[str, Any]):
        self.script = script
        fs = script.get("fighters") or []
        a = fs[0] if fs else {}
        b = fs[1] if len(fs) > 1 else {}
        self.A = Fighter("A", str(a.get("name") or "Blue"), a.get("color") or "#2f7bff", -1.7, 1.0)
        self.B = Fighter("B", str(b.get("name") or "Red"), b.get("color") or "#ff3b3b", 1.7, -1.0)
        self.title = str(script.get("title") or f"{self.A.name} vs {self.B.name}")
        self.cam: list[tuple] = []      # (t, target, scale, ease, cut, dutch)
        self.punches: list[tuple[float, float]] = []
        self.shakes: list[tuple[float, float, float]] = []
        self.sparks: list[dict] = []
        self.flashes: list[tuple[float, float, int]] = []
        self.slows: list[tuple[float, float, float]] = []
        self.speedl: list[tuple[float, float]] = []
        self.focus: list[tuple[float, float, str]] = []
        self.captions: list[tuple[float, float, str, str]] = []
        self.sounds: list[tuple[float, str, float]] = []   # scene time
        self.trails: list[tuple[float, float, str, str]] = []  # (t0, t1, fighter, limb)
        self.dust: list[tuple[float, float]] = []
        self.marks: dict[str, float] = {}
        self.biggest = (0.0, 0.0)
        self.t = 0.0
        self.rng = random.Random(7)
        self.compile()

    # helpers
    def other(self, F: Fighter) -> Fighter:
        return self.B if F is self.A else self.A

    def who(self, key: Any) -> Fighter:
        k = str(key or "A").strip()
        if k.upper() in ("B", "2") or k.casefold() == self.B.name.casefold():
            return self.B
        return self.A

    def camk(self, t, target, scale, e="io", cut=False, dutch=0.0):
        self.cam.append((t, target, scale, e, cut, dutch))

    def impact(self, t, x, y, big=False, blocked=False, victim: Fighter | None = None):
        self.sounds.append((t, "block" if blocked else ("hitbig" if big else "hit"), 1.0))
        self.sparks.append(dict(t=t, x=x, y=y, big=big, blocked=blocked, seed=self.rng.randint(0, 1 << 30)))
        self.shakes.append((t, 30 if big else (8 if blocked else 16), .35 if big else .22))
        self.punches.append((t, .16 if big else (.04 if blocked else .08)))
        if big:
            self.flashes.append((t, .06, 110))
        if victim is not None and not blocked:
            victim.tint.append(t)
        if big and t > self.biggest[0] - 1e-9:
            self.biggest = (t, x)

    def mid(self) -> float:
        return (self.A.x + self.B.x) / 2

    # beats
    def compile(self) -> None:
        A, B = self.A, self.B
        A.key(0, "guard", -1.7, face=1)
        B.key(0, "guard", 1.7, face=-1)
        self.camk(0, ("mid", 0, 1.0), W / 5.2)
        beats = list(self.script.get("beats") or [])
        for beat in beats:
            if self.t >= MAX_SECONDS:
                break
            kind = str(beat.get("type") or "pause")
            getattr(self, "b_" + kind, self.b_pause)(beat)
        end = self.t + 1.2
        for F in (A, B):
            last = F.keys[-1][1]
            F.key(end, last["pose"], last["x"], last["y"], last["rot"])
        self.end = end
        self.marks["end"] = end
        A.finish()
        B.finish()
        self.cam.sort(key=lambda c: c[0])

    def b_pause(self, beat):
        d = float(beat.get("duration") or .6)
        self.t += d

    def b_intro(self, beat):
        A, B, t = self.A, self.B, self.t
        d = float(beat.get("duration") or 2.2)
        self.marks.setdefault("fight", t + d)
        A.key(t, "idle", -1.9)
        B.key(t, "idle", 1.9)
        A.key(t + .6, "guard", -1.8)
        B.key(t + .7, "guard", 1.8)
        A.expr(t, "determined")
        B.expr(t + .3, "smirk")
        self.camk(t, ("mid", 0, 1.1), W / 4.2, cut=True)
        self.camk(t + d, ("mid", 0, 1.0), W / 5.2, "io")
        self.captions.append((t + .2, t + d - .1, self.title, "title"))
        self.sounds.append((t + .15, "riser", .8))
        self.t += d

    def b_approach(self, beat):
        A, B, t = self.A, self.B, self.t
        gap = 1.25
        steps = 4
        sa, sb = A.x, B.x
        ta = (sa + sb) / 2 - gap / 2
        tb = (sa + sb) / 2 + gap / 2
        for i in range(steps + 1):
            u = i / steps
            tt = t + i * .18
            pose = "guard" if i == steps else ("walk1" if i % 2 else "walk2")
            A.key(tt, pose, lerp(sa, ta, u))
            B.key(tt + .05, pose, lerp(sb, tb, u))
            if i:
                self.sounds.append((tt, "step", .5))
        self.camk(t, ("mid", 0, 1.0), W / 5.2)
        self.camk(t + steps * .18, ("mid", 0, 1.1), W / 3.6, "io")
        self.t += steps * .18 + .25

    def b_close_up(self, beat):
        F = self.who(beat.get("who"))
        t = self.t
        d = float(beat.get("duration") or 1.3)
        emo = str(beat.get("emotion") or "angry")
        F.expr(t, emo)
        self.camk(t, ("head", F.id, .0), W / 0.95, "snap", cut=True, dutch=float(beat.get("dutch") or (4 if emo in ("angry", "determined") else 0)))
        self.camk(t + d, ("head", F.id, .0), W / 0.85, "io")
        self.sounds.append((t, "zoomin", .7))
        if emo in ("angry", "determined", "shock", "scared"):
            self.focus.append((t, t + d, F.id))
        if beat.get("text"):
            self.captions.append((t + .1, t + d, str(beat["text"])[:60], F.id))
        self.t += d
        self.camk(self.t, ("mid", 0, 1.1), W / 3.6, cut=True)

    def b_taunt(self, beat):
        F = self.who(beat.get("who"))
        t = self.t
        F.key(t, "taunt", e="back")
        F.expr(t, "smirk")
        F.key(t + .9, "guard")
        self.camk(t, ("fighter", F.id, 1.2), W / 2.6, "out")
        if beat.get("text"):
            self.captions.append((t, t + .9, str(beat["text"])[:60], F.id))
        self.sounds.append((t, "whoosh", .4))
        self.t += 1.0
        self.camk(self.t, ("mid", 0, 1.1), W / 3.6)

    def _strike(self, Fa: Fighter, Fd: Fighter, t: float, move: str, blocked: bool, big: bool = False) -> float:
        """windup -> strike -> impact -> recover. Returns the impact time."""
        move = move if move in POSES and move in HAND else "jab"
        reach = .95 if HAND[move] == "ff" else .78
        Fa.key(t, "windup", e="out")
        Fa.expr(t, "angry" if big else "determined")
        t_imp = t + .14
        Fa.key(t_imp, move, Fd.x - Fa.face * reach, e="snap")
        self.sounds.append((t + .05, "swish" if HAND[move] != "ff" else "whoosh", .7))
        limb = "hand_" + ("b" if HAND[move] == "b" else "f") if HAND[move] != "ff" else "foot_f"
        self.trails.append((t + .04, t_imp + .06, Fa.id, limb))
        hy = 1.35 if move in ("jab", "cross", "hook", "uppercut", "elbow") else (1.0 if move != "sweep" else .25)
        hx = Fd.x - Fa.face * .2
        if blocked:
            Fd.key(t_imp - .05, "block", e="snap")
            Fd.expr(t_imp - .05, "determined")
            Fd.key(t_imp + .1, "block", Fd.x + Fa.face * .12, e="out")
            self.impact(t_imp, hx, hy, False, True, Fd)
        else:
            Fd.key(t_imp, Fd.keys[-1][1]["pose"] if Fd.keys else "guard", e="lin")
            Fd.key(t_imp + .05, "hurt", Fd.x + Fa.face * (.55 if big else .32), e="snap")
            Fd.expr(t_imp + .02, "pain" if big else "hurt")
            self.impact(t_imp, hx, hy, big, False, Fd)
            self.sounds.append((t_imp + .06, "hurt", .5))
        Fa.key(t_imp + .16, "guard", e="io")
        Fd.key(t_imp + .3, "guard", e="io")
        Fd.expr(t_imp + .45, "determined")
        return t_imp

    def b_combo(self, beat):
        Fa = self.who(beat.get("who"))
        Fd = self.other(Fa)
        moves = [m for m in (beat.get("moves") or ["jab", "cross", "kick"]) if isinstance(m, str)][:8] or ["jab"]
        blocked = list(beat.get("blocked") or [])
        t = self.t
        self.camk(t, ("mid", 0, 1.1), W / 3.4, "io")
        for i, m in enumerate(moves):
            last = i == len(moves) - 1
            b = bool(blocked[i]) if i < len(blocked) else False
            t_imp = self._strike(Fa, Fd, t, m, b, big=last and not b)
            if last and not b:
                self.camk(t_imp - .02, ("mid", 0, 1.15), W / 2.8, "snap", dutch=-3 * Fa.face)
            t = t_imp + .2
        self.t = t + .25
        self.camk(self.t, ("mid", 0, 1.1), W / 3.5, "io")

    def b_dodge(self, beat):
        Fd = self.who(beat.get("who"))
        Fa = self.other(Fd)
        t = self.t
        Fa.key(t, "windup", e="out")
        Fa.key(t + .16, "hook", Fd.x - Fa.face * .8, e="snap")
        Fd.key(t + .08, "dodge", Fd.x + Fa.face * .15, e="snap")
        Fd.expr(t + .08, "smirk")
        Fa.expr(t + .2, "shock")
        self.sounds.append((t + .12, "whoosh", .8))
        self.trails.append((t + .05, t + .2, Fa.id, "hand_f"))
        self.speedl.append((t + .08, t + .3))
        self.slows.append((t + .06, t + .28, .35))
        self.camk(t, ("mid", 0, 1.2), W / 3.0, "io")
        Fd.key(t + .45, "guard", e="io")
        Fa.key(t + .5, "guard", e="io")
        self.t += .65

    def b_exchange(self, beat):
        n = int(beat.get("count") or 3)
        order = [self.A, self.B]
        for i in range(max(1, min(n, 8))):
            Fa = order[i % 2]
            moves = [("jab", "cross"), ("hook", "kick"), ("jab", "uppercut"), ("elbow", "knee")][i % 4]
            self.b_combo({"who": Fa.id, "moves": list(moves), "blocked": [True, i % 3 == 2]})

    def b_slowmo(self, beat):
        Fa = self.who(beat.get("who"))
        Fd = self.other(Fa)
        t = self.t
        move = str(beat.get("move") or "roundhouse")
        self.slows.append((t + .02, t + .5, float(beat.get("factor") or .25)))
        self.sounds.append((t, "slowmo", .9))
        self.speedl.append((t, t + .5))
        self.camk(t, ("mid", 0, 1.2), W / 2.6, "io", dutch=5)
        t_imp = self._strike(Fa, Fd, t + .05, move, bool(beat.get("blocked")), big=True)
        self.t = t_imp + .45
        self.camk(self.t, ("mid", 0, 1.1), W / 3.5, "io")

    def b_finisher(self, beat):
        Fa = self.who(beat.get("who"))
        Fd = self.other(Fa)
        move = str(beat.get("move") or "spin_kick")
        move = move if move in HAND else "spin_kick"
        t = self.t
        # emotional close-up, then wind up
        Fa.expr(t, "determined")
        Fd.expr(t, "shock")
        self.camk(t, ("head", Fa.id, 0), W / 1.0, "snap", cut=True, dutch=6 * Fa.face)
        self.focus.append((t, t + .6, Fa.id))
        self.sounds.append((t, "zoomin", .8))
        Fa.key(t + .1, "crouch", e="io")
        self.camk(t + .6, ("mid", 0, 1.1), W / 3.0, cut=True)
        t2 = t + .6
        Fa.key(t2 + .1, "windup", Fa.x + Fa.face * .2, e="out")
        t_imp = t2 + .3
        Fa.key(t_imp, move, Fd.x - Fa.face * .95, rot=0, e="snap")
        self.trails.append((t2 + .15, t_imp + .08, Fa.id, "foot_f" if HAND[move] == "ff" else "hand_f"))
        self.slows.append((t_imp - .12, t_imp + .45, .2))
        self.sounds.append((t_imp - .12, "slowmo", 1.0))
        self.speedl.append((t_imp - .12, t_imp + .3))
        self.camk(t_imp - .1, ("mid", 0, 1.2), W / 2.2, "io", dutch=-6 * Fa.face)
        self.impact(t_imp, Fd.x - Fa.face * .15, 1.2, True, False, Fd)
        self.sounds.append((t_imp, "impactbass", 1.0))
        self.flashes.append((t_imp, .14, 230))
        self.focus.append((t_imp, t_imp + .3, Fd.id))
        # victim flies in an arc and lands
        x0 = Fd.x
        Fd.expr(t_imp, "pain")
        Fd.key(t_imp + .02, "fly", x0 + Fa.face * .3, .2, -20, e="snap")
        Fd.key(t_imp + .45, "fly", x0 + Fa.face * 2.0, 1.0, -120, e="out")
        Fd.key(t_imp + .85, "down", x0 + Fa.face * 3.0, 0.0, -90, e="in")
        Fd.key(t_imp + 1.2, "down", x0 + Fa.face * 3.2, 0.0, -90, e="out")
        Fd.expr(t_imp + .9, "dizzy")
        self.sounds.append((t_imp + .85, "land", 1.0))
        self.shakes.append((t_imp + .85, 22, .3))
        self.dust.append((t_imp + .85, x0 + Fa.face * 3.0))
        Fa.key(t_imp + .5, "guard", e="io")
        self.camk(t_imp + .35, ("x", (Fa.x + x0 + Fa.face * 3.0) / 2, 1.0), W / 4.6, "io")
        self.marks["finisher"] = t_imp
        self.t = t_imp + 1.35

    def b_victory(self, beat):
        F = self.who(beat.get("who"))
        t = self.t
        F.key(t, "guard")
        F.key(t + .35, "victory", e="back")
        F.expr(t + .3, "happy")
        self.camk(t, ("fighter", F.id, 1.1), W / 3.0, "io")
        self.camk(t + .9, ("head", F.id, 0), W / 1.1, "io")
        self.captions.append((t + .4, t + 1.9, str(beat.get("text") or f"{F.name} wins!")[:40], "title"))
        self.sounds.append((t + .35, "pop", .7))
        self.t += 2.0

    # ---------------------------------------------------------- time map (slow-mo = more frames, never faster playback)
    def time_map(self, fps: int = FPS) -> list[float]:
        def fac(t):
            f = 1.0
            for a, b, k in self.slows:
                if a - .04 <= t <= b + .04:
                    w = min(clamp((t - (a - .04)) / .04), clamp(((b + .04) - t) / .04))
                    f = min(f, lerp(1, k, w))
            return f
        ts, t = [], 0.0
        while t <= self.end + 1e-9:
            ts.append(t)
            t += fac(t) / fps
        return ts

    # ---------------------------------------------------------- camera
    def target(self, tgt, t) -> tuple[float, float]:
        kind = tgt[0]
        if kind == "mid":
            a, b = self.A.state(t), self.B.state(t)
            return (a["x"] + b["x"]) / 2 + tgt[1], tgt[2]
        if kind == "x":
            return tgt[1], tgt[2]
        F = self.A if tgt[1] == "A" else self.B
        s = F.state(t)
        if kind == "head":
            J = skeleton(s)
            return J["head"][0] + .25 * s["face"] * 0, J["head"][1] - .05
        return s["x"], tgt[2]

    def cam_frames(self, ts: list[float], fps: int = FPS) -> list[tuple[float, float, float, float]]:
        keys = self.cam
        kt = [k[0] for k in keys]
        cuts = [k[0] for k in keys if k[4]]
        out, px = [], None
        for f, t in enumerate(ts):
            i = max(0, bisect.bisect_right(kt, t) - 1)
            a = keys[i]
            if i + 1 >= len(keys) or keys[i + 1][4]:
                p = self.target(a[1], t)
                raw = [p[0], p[1], a[2], a[5]]
            else:
                b = keys[i + 1]
                u = ease((t - a[0]) / max(1e-6, b[0] - a[0]), b[3])
                pa, pb = self.target(a[1], t), self.target(b[1], t)
                raw = [lerp(pa[0], pb[0], u), lerp(pa[1], pb[1], u), lerp(a[2], b[2], u), lerp(a[5], b[5], u)]
            cut = f == 0 or any(ts[f - 1] < c <= t + 1e-9 for c in cuts)
            if px is None or cut:
                px = list(raw)
            else:
                k = 1 - math.exp(-12 / fps)
                px = [p + (q - p) * k for p, q in zip(px, raw)]
            out.append(tuple(px))
        return out

    # ---------------------------------------------------------- events in video time
    def events(self, ts: list[float], fps: int = FPS) -> dict[str, Any]:
        import numpy as np

        tsn = np.array(ts)
        vt = np.arange(len(ts)) / fps

        def to_video(t):
            return float(np.interp(t, tsn, vt))
        snd = sorted((to_video(t), n, g) for t, n, g in self.sounds)
        slows = [(to_video(a), to_video(b)) for a, b, _k in self.slows]
        return {"snd": snd, "slows": slows, "end": len(ts) / fps, "fight": to_video(self.marks.get("fight", 0)),
                "finisher": to_video(self.marks.get("finisher", self.end - 1.5)), "nf": len(ts)}


# ------------------------------------------------------------------ rendering (skia)
DK = (24, 22, 30)


class Renderer:
    def __init__(self, scene: Scene, width: int = W, height: int = H, fps: int = FPS):
        import skia

        self.skia = skia
        self.S, self.w, self.h, self.fps = scene, width, height, fps
        self.k = width / W            # 1.0 at 1080 wide
        self.ts = scene.time_map(fps)
        self.camf = scene.cam_frames(self.ts, fps)
        self.surface = skia.Surface(width, height)
        self.font_path = _font_path()
        self.tf = skia.Typeface.MakeFromFile(self.font_path) if self.font_path else skia.Typeface("Arial", skia.FontStyle.Bold())

    # paint helpers
    def C(self, r, g, b, a=255):
        return self.skia.Color(int(r), int(g), int(b), int(clamp(a, 0, 255)))

    def fill(self, col):
        return self.skia.Paint(Color=col, AntiAlias=True)

    def stroke(self, col, w, cap=True):
        skia = self.skia
        return skia.Paint(Color=col, AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=max(.5, w),
                          StrokeCap=skia.Paint.kRound_Cap if cap else skia.Paint.kButt_Cap, StrokeJoin=skia.Paint.kRound_Join)

    def view(self, f: int):
        """camera -> (to_screen, scale px/m)."""
        t = self.ts[f]
        cx, cy, sc, dutch = self.camf[f]
        S = self.S
        zoom = 1.0
        for t0, a in S.punches:
            if t0 - .03 <= t:
                d = t - t0
                zoom += a * (clamp((d + .03) / .03) if d < 0 else math.exp(-d / .12))
        shx = shy = 0.0
        for t0, amp, dur in S.shakes:
            if t0 <= t < t0 + dur:
                u = 1 - (t - t0) / dur
                shx += amp * u * math.sin(t * 91 + t0 * 7)
                shy += amp * u * math.cos(t * 77 + t0 * 3)
        s = sc * zoom * self.k
        rad = math.radians(dutch)
        cw, ch = self.w / 2 + shx * self.k, self.h * .55 + shy * self.k

        def P(x, y):
            dx, dy = (x - cx) * s, -(y - cy) * s
            return cw + dx * math.cos(rad) - dy * math.sin(rad), ch + dx * math.sin(rad) + dy * math.cos(rad)
        return P, s, (cx, cy, dutch)

    def render(self, f: int):
        skia, S = self.skia, self.S
        t = self.ts[f]
        c = self.surface.getCanvas()
        P, s, (cx, cy, dutch) = self.view(f)
        self.background(c, P, s, cx)
        for F in (S.A, S.B):
            self.shadow(c, F, t, P, s)
        for t0, t1, fk, limb in S.trails:
            if t0 <= t <= t1 + .08:
                self.trail(c, S.A if fk == "A" else S.B, limb, t, t0, P, s)
        order = (S.B, S.A) if any(t0 <= t < t0 + .4 for t0 in S.B.tint) else (S.A, S.B)
        for F in order:
            self.fighter(c, F, t, P, s)
        self.fx(c, t, P, s)
        self.overlays(c, t, P, s)
        img = self.surface.makeImageSnapshot()
        return img.toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, :3]

    def background(self, c, P, s, cx):
        skia = self.skia
        gy = P(0, 0)[1]
        top = skia.GradientShader.MakeLinear([(0, 0), (0, self.h)], [self.C(206, 222, 240), self.C(244, 246, 250)])
        c.drawPaint(skia.Paint(Shader=top))
        # far city/mountain silhouettes with parallax
        for layer, (col, par, amp, base) in enumerate(((self.C(190, 205, 225), .25, 2.2, 3.2), (self.C(172, 188, 212), .45, 1.4, 2.1))):
            path = skia.Path()
            x0 = -12
            path.moveTo(*P(cx * (1 - par) + x0, -1))
            for i in range(0, 49):
                xx = x0 + i * .5
                hh = base + amp * (math.sin(xx * .9 + layer) * .5 + math.sin(xx * 2.3 + layer * 3) * .25)
                path.lineTo(*P(cx * (1 - par) + xx, hh * (1 - par * .5)))
            path.lineTo(*P(cx * (1 - par) + x0 + 24, -1))
            path.close()
            c.drawPath(path, self.fill(col))
        # floor
        if gy < self.h:
            fl = skia.GradientShader.MakeLinear([(0, gy), (0, self.h)], [self.C(120, 128, 140), self.C(78, 84, 96)])
            c.drawRect(skia.Rect.MakeLTRB(0, gy, self.w, self.h), skia.Paint(Shader=fl))
            c.drawLine(0, gy, self.w, gy, self.stroke(self.C(60, 64, 74), 5 * self.k))
            for i in range(-30, 31):
                x = math.floor(cx) + i
                a, b = P(x, 0), P(x + (x - cx) * .6, -2.5)
                c.drawLine(a[0], a[1], b[0], b[1], self.stroke(self.C(255, 255, 255, 22), 2 * self.k))

    def shadow(self, c, F, t, P, s):
        st = F.state(t)
        x, y = P(st["x"], 0)
        k = clamp(1 - st["y"] / 2.5, .3, 1)
        c.drawOval(self.skia.Rect.MakeXYWH(x - .45 * s * k, y - .06 * s * k, .9 * s * k, .12 * s * k), self.fill(self.C(0, 0, 0, 60 * k)))

    def trail(self, c, F, limb, t, t0, P, s):
        pts = []
        for i in range(8):
            tt = max(t0, t - i * .012)
            pts.append(P(*skeleton(F.state(tt))[limb]))
        for i in range(len(pts) - 1):
            a = 150 * (1 - i / len(pts)) * clamp((t0 + .2 - t) / .2 + .6)
            c.drawLine(*pts[i], *pts[i + 1], self.stroke(self.C(*F.color, a), (.16 - i * .015) * s))

    def fighter(self, c, F, t, P, s):
        st = F.state(t)
        J = skeleton(st)
        col = F.color
        hit = max([0.0] + [1 - (t - t0) / .12 for t0 in F.tint if 0 <= t - t0 < .12])
        body = tuple(int(lerp(v, 255, hit * .85)) for v in col)
        w = .11 * s
        out = self.stroke(self.C(*DK), w + .05 * s)
        main = self.stroke(self.C(*body), w)
        limbs = [("hip", "knee_b", "foot_b"), ("neck", "elbow_b", "hand_b"), ("hip", "neck"), ("hip", "knee_f", "foot_f"),
                 ("neck", "elbow_f", "hand_f")]
        back = self.stroke(self.C(*[int(v * .72) for v in body]), w)
        for i, chain in enumerate(limbs):
            path = self.skia.Path()
            path.moveTo(*P(*J[chain[0]]))
            for j in chain[1:]:
                path.lineTo(*P(*J[j]))
            c.drawPath(path, out)
            c.drawPath(path, back if i < 2 else main)
        for hnd in ("hand_b", "hand_f"):
            hx, hy = P(*J[hnd])
            c.drawCircle(hx, hy, .075 * s, self.fill(self.C(*DK)))
            c.drawCircle(hx, hy, .05 * s, self.fill(self.C(*body)))
        hx, hy = P(*J["head"])
        r = HEADR * s
        c.drawCircle(hx, hy, r + .035 * s, self.fill(self.C(*DK)))
        c.drawCircle(hx, hy, r, self.fill(self.C(*body)))
        self.face(c, F, t, hx, hy, r, st["face"], st.get("rot", 0))

    def face(self, c, F, t, hx, hy, r, facing, rot):
        skia = self.skia
        E = F.expression(t)
        dk = self.C(*DK)
        c.save()
        c.translate(hx, hy)
        c.rotate(-rot * facing * 0 + 0)
        if facing < 0:
            c.scale(-1, 1)
        jit = .03 * r * E.get("shake", 0) * math.sin(t * 95)
        c.translate(jit, 0)
        # eyes (two ovals, front eye larger); blink every ~3 s
        blink = ((t + (0.9 if F.id == "A" else 1.7)) % 3.1) < .08 and E.get("squeeze", 0) < .5
        for k, (ex, ey, rx, ry, inner) in enumerate(((.05, -.12, .2, .27, 1), (.52, -.12, .17, .27, -1))):
            X, Y, RX, RY = ex * r, ey * r, rx * r, ry * r
            if E.get("squeeze", 0) > .5:
                p = skia.Path()
                p.moveTo(X - inner * RX, Y - RY * .6)
                p.lineTo(X + inner * RX * .7, Y)
                p.lineTo(X - inner * RX, Y + RY * .6)
                c.drawPath(p, self.stroke(dk, .08 * r))
            elif E.get("happy", 0) > .5:
                p = skia.Path()
                p.moveTo(X - RX, Y + RY * .25)
                p.quadTo(X, Y - RY * .85, X + RX, Y + RY * .25)
                c.drawPath(p, self.stroke(dk, .08 * r))
            elif E.get("spiral", 0) > .5:
                p = skia.Path()
                for i in range(30):
                    a = i * .55 + t * 8
                    rr = RX * i / 30
                    (p.moveTo if i == 0 else p.lineTo)(X + math.cos(a) * rr, Y + math.sin(a) * rr)
                c.drawPath(p, self.stroke(dk, .05 * r))
            else:
                rect = skia.Rect.MakeLTRB(X - RX, Y - RY, X + RX, Y + RY)
                c.drawOval(rect, self.fill(self.C(255, 255, 255)))
                c.save()
                pth = skia.Path()
                pth.addOval(rect)
                c.clipPath(pth, doAntiAlias=True)
                pr = RX * .6 * clamp(E.get("pup", .8), .25, 1.2)
                px, py = X + .25 * RX, Y + .05 * RY
                c.drawCircle(px, py, pr, self.fill(self.C(*[int(v * .5) for v in F.color])))
                c.drawCircle(px, py, pr * .55, self.fill(self.C(10, 8, 20)))
                c.drawCircle(px - pr * .3, py - pr * .38, pr * .32, self.fill(self.C(255, 255, 255)))
                lid = 1.0 if blink else E.get("lid", 0)
                sl = E.get("slant", 0)
                yt = Y - RY + 2 * RY * lid
                yi, yo = yt + sl * .5 * RY, yt - sl * .28 * RY
                lp = skia.Path()
                lp.moveTo(X - inner * RX * 1.3, yo)
                lp.lineTo(X + inner * RX * 1.3, yi)
                lp.lineTo(X + inner * RX * 1.3, Y - RY * 1.5)
                lp.lineTo(X - inner * RX * 1.3, Y - RY * 1.5)
                lp.close()
                c.drawPath(lp, self.fill(self.C(*F.color)))
                c.restore()
                c.drawOval(rect, self.stroke(dk, .06 * r))
                if lid > .05 or abs(sl) > .1:
                    c.drawLine(X - inner * RX * 1.05, yo, X + inner * RX * 1.05, yi, self.stroke(dk, .07 * r))
            # brow
            by = Y - RY - .16 * r
            sl = E.get("slant", 0)
            c.drawLine(X - inner * .22 * r, by - sl * .06 * r, X + inner * .2 * r, by + sl * .12 * r, self.stroke(dk, .09 * r))
        # mouth
        mx, my = .3 * r, .48 * r
        w = .26 * r
        mc, mo = E.get("mc", 0), E.get("mo", 0)
        asym = E.get("asym", 0)
        L, R = (mx - w, my - mc * .1 * r + asym * .02 * r), (mx + w, my - mc * .1 * r - asym * .12 * r)
        if mo < .08:
            p = skia.Path()
            p.moveTo(*L)
            p.quadTo(mx, my + mc * .14 * r, *R)
            c.drawPath(p, self.stroke(dk, .07 * r))
        else:
            p = skia.Path()
            p.moveTo(*L)
            p.quadTo(mx, my - .04 * r + mc * .08 * r, *R)
            p.quadTo(mx, my + mo * .45 * r + .04 * r, *L)
            p.close()
            c.drawPath(p, self.fill(self.C(90, 14, 32)))
            if E.get("teeth", 0) > .5:
                c.save()
                c.clipPath(p, doAntiAlias=True)
                c.drawRect(skia.Rect.MakeLTRB(mx - w, my - .2 * r, mx + w, my + .08 * r), self.fill(self.C(255, 255, 255)))
                c.restore()
            c.drawPath(p, self.stroke(dk, .055 * r))
        if E.get("sweat", 0) > .1:
            ph = (t * .8) % 1
            dx, dy = -.62 * r, -.45 * r + .2 * r * ph
            a = 255 * E["sweat"] * clamp((1 - ph) * 3)
            p = skia.Path()
            p.moveTo(dx, dy - .28 * r)
            p.quadTo(dx + .14 * r, dy, dx, dy + .1 * r)
            p.quadTo(dx - .14 * r, dy, dx, dy - .28 * r)
            c.drawPath(p, self.fill(self.C(170, 225, 255, a)))
        c.restore()

    def fx(self, c, t, P, s):
        skia, S = self.skia, self.S
        for sp in S.sparks:
            d = t - sp["t"]
            if not 0 <= d < .45:
                continue
            x, y = P(sp["x"], sp["y"])
            rng = random.Random(sp["seed"])
            big = sp["big"]
            col = (255, 255, 255) if sp["blocked"] else (255, 230, 120)
            if d < .12:   # star burst
                n = 10 if big else 7
                R = (.9 if big else .5) * s * (0.6 + d / .12)
                path = skia.Path()
                for i in range(n * 2):
                    a = i * math.pi / n + rng.random() * .2
                    rr = R if i % 2 == 0 else R * .35
                    (path.moveTo if i == 0 else path.lineTo)(x + math.cos(a) * rr, y + math.sin(a) * rr)
                path.close()
                c.drawPath(path, self.fill(self.C(*col, 255 * (1 - d / .12))))
                c.drawPath(path, self.stroke(self.C(*DK, 200 * (1 - d / .12)), .02 * s))
            if big and d < .35:
                c.drawCircle(x, y, (.3 + d * 6) * s, self.stroke(self.C(255, 255, 255, 220 * (1 - d / .35)), .05 * s * (1 - d / .35) + 1))
            for i in range(16 if big else 9):
                a = rng.random() * math.tau
                v = (3 + rng.random() * 5) * (1.4 if big else 1)
                px = sp["x"] + math.cos(a) * v * d
                py = sp["y"] + math.sin(a) * v * d - 4 * d * d
                q = P(px, py)
                q2 = P(px - math.cos(a) * .12, py - math.sin(a) * .12)
                c.drawLine(*q, *q2, self.stroke(self.C(*col, 255 * (1 - d / .45)), .035 * s))
        for t0, x in S.dust:
            d = t - t0
            if 0 <= d < .7:
                for i in range(10):
                    a = (i / 9) * math.pi
                    px, py = P(x + math.cos(a) * (.3 + d * 2.2), .05 + math.sin(a) * d * .8)
                    c.drawCircle(px, py, (.12 + d * .35) * s, self.fill(self.C(200, 200, 205, 150 * (1 - d / .7))))
        for t0, t1 in S.speedl:
            if t0 <= t <= t1:
                a = 200 * min(1, (t - t0) / .05, (t1 - t) / .05 + .2)
                rng = random.Random(int(t * 60))
                for i in range(26):
                    y = rng.random() * self.h
                    x = rng.random() * self.w
                    L = (200 + rng.random() * 500) * self.k
                    c.drawLine(x, y, x + L, y, self.stroke(self.C(255, 255, 255, a * .6), (2 + rng.random() * 5) * self.k))

    def overlays(self, c, t, P, s):
        skia, S = self.skia, self.S
        for t0, t1, who in S.focus:
            if t0 <= t <= t1:
                a = 170 * min(1, (t - t0) / .06, (t1 - t) / .1 + .1)
                cx, cy = self.w / 2, self.h * .5
                rng = random.Random(int(t * 30))
                for i in range(48):
                    ang = i / 48 * math.tau + rng.random() * .1
                    r0 = (460 + rng.random() * 120) * self.k
                    r1 = 2000 * self.k
                    wdt = (4 + rng.random() * 12) * self.k
                    p = skia.Path()
                    p.moveTo(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
                    p.lineTo(cx + math.cos(ang + wdt / r1) * r1, cy + math.sin(ang + wdt / r1) * r1)
                    p.lineTo(cx + math.cos(ang - wdt / r1) * r1, cy + math.sin(ang - wdt / r1) * r1)
                    p.close()
                    c.drawPath(p, self.fill(self.C(20, 20, 30, a)))
        for t0, d, a in S.flashes:
            if t0 <= t < t0 + d:
                c.drawPaint(self.fill(self.C(255, 255, 255, a * (1 - (t - t0) / d))))
        # slow-mo tint + vignette
        slow = any(a <= t <= b for a, b, _k in S.slows)
        if slow:
            c.drawPaint(self.fill(self.C(40, 80, 160, 26)))
        vg = skia.GradientShader.MakeRadial((self.w / 2, self.h / 2), self.h * .62, [self.C(0, 0, 0, 0), self.C(0, 0, 0, 110 if slow else 60)], [0.55, 1.0])
        c.drawPaint(skia.Paint(Shader=vg))
        # captions / title
        for t0, t1, text, kind in S.captions:
            if t0 <= t <= t1:
                a = 255 * min(1, (t - t0) / .12, (t1 - t) / .12)
                pop = 1 + .15 * math.exp(-(t - t0) / .08)
                if kind == "title":
                    self.text(c, text, self.w / 2, self.h * .2, 118 * self.k * pop, (255, 255, 255), a, stroke=14)
                else:
                    self.text(c, text, self.w / 2, self.h * .82, 78 * self.k * pop, (255, 255, 255), a, stroke=10, bubble=True)

    def text(self, c, text, x, y, size, col, a, stroke=10, bubble=False):
        skia = self.skia
        font = skia.Font(self.tf, size)
        while font.measureText(text) > self.w * .9 and size > 20:
            size *= .9
            font = skia.Font(self.tf, size)
        wdt = font.measureText(text)
        if bubble:
            r = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x - wdt / 2 - 40 * self.k, y - size * 1.05, wdt + 80 * self.k, size * 1.45), 36 * self.k, 36 * self.k)
            c.drawRRect(r, self.fill(self.C(255, 255, 255, a * .95)))
            c.drawRRect(r, self.stroke(self.C(*DK, a), 6 * self.k))
            c.drawString(text, x - wdt / 2, y, font, self.fill(self.C(*DK, a)))
            return
        c.drawString(text, x - wdt / 2, y, font, self.stroke(self.C(*DK, a), stroke * self.k))
        c.drawString(text, x - wdt / 2, y, font, self.fill(self.C(*col, a)))


def _font_path() -> str:
    for cand in (r"C:\Windows\Fonts\ariblk.ttf", r"C:\Windows\Fonts\impact.ttf", r"C:\Windows\Fonts\arialbd.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.isfile(cand):
            return cand
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"], capture_output=True, text=True, timeout=5).stdout.strip()
        return out if out and os.path.isfile(out) else ""
    except Exception:
        return ""


# ------------------------------------------------------------------ audio (numpy only)
def _audio(ev: dict[str, Any], path: Path, seed: int = 5) -> None:
    import numpy as np

    rng = np.random.default_rng(seed)
    END = ev["end"] + .25
    N = int(END * SR)

    def t_(d):
        return np.arange(int(d * SR)) / SR

    def env(d, a=.003, k=None):
        t = t_(d)
        e = np.minimum(1, t / a) if a > 0 else np.ones_like(t)
        return e * (np.exp(-t * k) if k else np.clip(1 - t / d, 0, 1))

    def filt(x, lo=None, hi=None, order=2):
        X = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1 / SR) + 1e-9
        g = np.ones_like(f)
        if hi:
            g *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
        if lo:
            g *= 1 / np.sqrt(1 + (lo / f) ** (2 * order))
        return np.fft.irfft(X * g, len(x))

    def noise(d):
        return rng.uniform(-1, 1, int(d * SR))

    def sweep(f0, f1, d, sq=False):
        f = np.geomspace(f0, f1, int(d * SR))
        ph = np.sin(2 * np.pi * np.cumsum(f) / SR)
        return np.sign(ph) * .6 if sq else ph

    def norm(x, g=1.):
        m = np.max(np.abs(x)) or 1
        return x / m * g

    def saw(f, d):
        t = t_(d)
        return 2 * ((t * f) % 1) - 1

    def sqw(f, d, duty=.5):
        t = t_(d)
        return np.where((t * f) % 1 < duty, 1., -1.)

    S = {
        "whoosh": lambda: norm(filt(noise(.35), 300, 2500) * np.sin(np.pi * t_(.35) / .35) ** 2, .5),
        "swish": lambda: norm(filt(noise(.12), 900, 5000) * np.sin(np.pi * t_(.12) / .12), .45),
        "hit": lambda: norm(sweep(180, 60, .12) * env(.12, k=30) + .7 * filt(noise(.12), 600, 4000) * env(.12, k=50), .85),
        "hitbig": lambda: norm(sweep(200, 40, .3) * env(.3, k=12) + .8 * filt(noise(.3), 300, 5000) * env(.3, k=18), 1.0),
        "block": lambda: norm(np.sin(2 * np.pi * 520 * t_(.18)) * env(.18, k=28) + .6 * filt(noise(.18), 1500, 7000) * env(.18, k=40), .7),
        "hurt": lambda: norm(filt(sweep(260, 150, .18, True), None, 1200) * env(.18, k=10), .45),
        "step": lambda: norm(filt(noise(.06), 300, 2200) * env(.06, k=60), .35),
        "land": lambda: norm(sweep(140, 45, .3) * env(.3, k=12) + .6 * filt(noise(.3), None, 600) * env(.3, k=16), .95),
        "pop": lambda: norm(sweep(500, 1500, .09) * env(.09, k=25), .55),
        "zoomin": lambda: norm(filt(noise(.16), 1200, 7000) * (t_(.16) / .16) ** 1.5 * env(.16, k=2) + .4 * sweep(300, 1800, .16) * env(.16, k=6), .5),
        "slowmo": lambda: norm(filt(noise(1.1), None, 700) * np.sin(np.pi * t_(1.1) / 1.1) + .8 * sweep(260, 45, 1.1) * env(1.1, k=1.8), .8),
        "riser": lambda: norm(filt(noise(1.2), 1500) * (t_(1.2) / 1.2) ** 2 + .5 * sweep(300, 2400, 1.2) * (t_(1.2) / 1.2), .5),
        "impactbass": lambda: norm(np.tanh(3 * (np.sin(2 * np.pi * np.cumsum(np.geomspace(75, 28, int(1.6 * SR))) / SR) * np.exp(-t_(1.6) * 1.6)
                                          + .6 * filt(noise(1.6), None, 500) * np.exp(-t_(1.6) * 3))), 1.0),
    }
    mix = np.zeros(N)
    cache: dict[str, Any] = {}

    def add(buf, t0, x):
        s = int(t0 * SR)
        e = min(N, s + len(x))
        if 0 <= s < N and e > s:
            buf[s:e] += x[:e - s]
    for t, name, g in ev["snd"]:
        if name not in S:
            continue
        if name not in cache:
            cache[name] = S[name]()
        add(mix, t, cache[name] * g * (rng.uniform(.85, 1.05) if name in ("hit", "step", "swish") else 1))
    # music: minor progression, intro pad -> drums from "fight" -> bigger after the finisher
    BPM = 150
    beat = 60 / BPM
    kick = np.tanh(2 * np.sin(2 * np.pi * np.cumsum(np.geomspace(170, 42, int(.22 * SR))) / SR) * env(.22, k=14))
    snare = filt(noise(.2), 900, 6000) * env(.2, k=18) + .5 * np.sin(2 * np.pi * 190 * t_(.2)) * env(.2, k=30)
    hat = filt(noise(.035), 7500) * env(.035, k=100)

    def mf(m):
        return 440 * 2 ** ((m - 69) / 12)
    prog = [(45, [57, 60, 64]), (41, [57, 60, 65]), (48, [55, 60, 64]), (43, [55, 59, 62])]
    lead = [69, 72, 76, 74, 72, 76, 79, 76]
    mus = np.zeros(N)
    pad = np.zeros(N)
    fight, fin, end = ev.get("fight", 2.0), ev.get("finisher", 1e9), ev["end"]
    for b in range(int(end / beat) + 2):
        t0 = b * beat
        root, ch = prog[(b // 4) % 4]
        if b % 4 == 0:
            dur = beat * 4
            x = sum(filt(saw(mf(n), dur), None, 1400) * .33 for n in ch)
            x = x * np.minimum(1, t_(dur) / .25) * np.minimum(1, (dur - t_(dur)) / .15)
            add(pad, t0, x * (.8 if t0 < fight else .45))
        if t0 >= fight and t0 < end - .8:
            big = t0 >= fin
            add(mus, t0, kick * .95)
            add(mus, t0 + beat / 2, kick * (.7 if big else .5))
            if b % 2 == 1:
                add(mus, t0, snare * (.7 if big else .55))
            for k in range(4):
                add(mus, t0 + k * beat / 4, hat * (.3 if k % 2 else .18))
            for k in range(2):
                add(mus, t0 + k * beat / 2, filt(saw(mf(root - 12 + (12 if k else 0)), beat / 2 * .9), None, 900) * env(beat / 2 * .9, k=5) * .5)
            dd = beat * .7
            add(mus, t0, sqw(mf(lead[b % 8] + (12 if big else 0)), dd, .25) * env(dd, k=5) * (.16 if big else .1))
    tot = mus + pad * .6
    # muffle the music during slow-mo
    if ev["slows"]:
        low = filt(tot, None, 600)
        mask = np.zeros(N)
        for a, b in ev["slows"]:
            mask[int(a * SR):int(b * SR)] = 1
        ker = np.ones(int(.05 * SR)) / int(.05 * SR)
        mask = np.convolve(mask, ker, "same")
        tot = tot * (1 - mask) + low * mask * 1.2
    fade = int(max(0, end - 1.0) * SR)
    tot[fade:] *= np.linspace(1, 0, N - fade) ** .5
    tot = norm(tot, .34)
    out = np.tanh((mix + tot) * 1.1) / 1.1
    pcm = (np.clip(np.stack([out, out], 1), -1, 1) * 32000).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------ ffmpeg + dependencies
def ffmpeg_exe() -> str:
    env = os.environ.get("FFMPEG_EXECUTABLE", "").strip().strip('"')
    if env and os.path.isfile(env):
        return env
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


NEEDED = {"numpy": "numpy", "skia": "skia-python", "PIL": "pillow", "imageio_ffmpeg": "imageio-ffmpeg"}


def missing_deps() -> list[str]:
    out = []
    for mod, pkg in NEEDED.items():
        try:
            __import__(mod)
        except Exception:
            if mod == "imageio_ffmpeg" and (shutil.which("ffmpeg") or os.environ.get("FFMPEG_EXECUTABLE")):
                continue
            out.append(pkg)
    return out


def ensure_deps(log=print) -> list[str]:
    """Install the free packages this needs into Ped Bot's own Python (Windows: ffmpeg comes with imageio-ffmpeg)."""
    miss = missing_deps()
    if not miss:
        return []
    py = _python_exe()
    log(f"Installing {', '.join(miss)} (free, one time)...")
    r = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", *miss], capture_output=True, text=True, timeout=900,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("Could not install " + ", ".join(miss) + ": " + (r.stderr or r.stdout)[-400:])
    import importlib

    importlib.invalidate_caches()
    return miss


def _python_exe() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").is_file():
        return str(exe.parent / "python.exe")
    return str(exe)


def _run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def render_part(script: dict[str, Any], f0: int, f1: int, out: str, width: int = W, height: int = H, fps: int = FPS) -> int:
    """Render frames [f0, f1) to an H.264 part file. Runs in a worker process."""
    sc = Scene(script)
    R = Renderer(sc, width, height, fps)
    f1 = min(f1, len(R.ts))
    ff = ffmpeg_exe()
    proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps),
                             "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps), out],
                            stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for f in range(f0, f1):
        proc.stdin.write(R.render(f).tobytes())
    proc.stdin.close()
    proc.wait()
    return f1 - f0


def thumbnail(script: dict[str, Any], out: Path, width: int = W, height: int = H) -> Path:
    from PIL import Image

    sc = Scene(script)
    sc.flashes = []                     # a clean, punchy still: no white-out flash or hit tint
    for F in (sc.A, sc.B):
        F.tint = []
    R = Renderer(sc, width, height, FPS)
    t_big = sc.biggest[0] + .02 if sc.biggest[0] else sc.end / 2
    f = min(range(len(R.ts)), key=lambda i: abs(R.ts[i] - t_big))
    frame = R.render(f)
    c = R.surface.getCanvas()
    R.text(c, sc.title.upper(), width / 2, height * .16, 132 * R.k, (255, 230, 60), 255, stroke=18)
    img = R.surface.makeImageSnapshot().toarray(colorType=R.skia.kRGBA_8888_ColorType)[:, :, :3]
    Image.fromarray(img).save(out, quality=92)
    return out


def measure_lufs(ff: str, src: Path) -> dict[str, Any]:
    first = _run([ff, "-hide_banner", "-i", str(src), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    txt = first.stderr
    return json.loads(txt[txt.rindex("{"):txt.rindex("}") + 1])


def ebur128_lufs(ff: str, src: Path) -> float:
    """Integrated loudness from ffmpeg's ebur128 meter (the reference BS.1770 meter)."""
    txt = _run([ff, "-hide_banner", "-nostats", "-i", str(src), "-af", "ebur128=framelog=quiet", "-f", "null", "-"]).stderr
    tail = txt[txt.rfind("Integrated loudness:"):]
    m = re.search(r"I:\s*(-?[\d.]+)\s*LUFS", tail)
    return float(m.group(1)) if m else float("nan")


def loudnorm(ff: str, src: Path, dst: Path, target: float = LUFS) -> dict[str, Any]:
    """Normalise to -14 LUFS integrated with a -1.5 dBTP ceiling: EBU R128 two-pass loudnorm, then measure and correct
    the small remainder with plain gain + a limiter (loudnorm alone can miss on short, punchy clips)."""
    j = measure_lufs(ff, src)
    m = (f"measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
         f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}")
    tmp = dst.with_name(dst.stem + "_ln.wav")
    _run([ff, "-y", "-loglevel", "error", "-i", str(src), "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11:{m}:linear=true", "-ar", str(SR), str(tmp)])
    cur = tmp
    for i in range(3):
        got = ebur128_lufs(ff, cur)
        if abs(got - target) <= .3:
            break
        nxt = dst.with_name(dst.stem + f"_g{i}.wav")
        _run([ff, "-y", "-loglevel", "error", "-i", str(cur), "-af", f"volume={target - got:.2f}dB,alimiter=limit=0.84:level=false", "-ar", str(SR), str(nxt)])
        if cur != tmp:
            cur.unlink(missing_ok=True)
        cur = nxt
    os.replace(cur, dst)
    tmp.unlink(missing_ok=True)
    j["output_i"] = ebur128_lufs(ff, dst)
    return j


def build(script: dict[str, Any], out_dir: Path, width: int = W, height: int = H, fps: int = FPS, workers: int = 0,
          log=print) -> dict[str, Any]:
    """Render the whole video: parallel parts -> concat, audio -> -14 LUFS -> mux, thumbnail. Returns paths + facts."""
    ensure_deps(log)
    ff = ffmpeg_exe()
    if not ff:
        raise RuntimeError("ffmpeg was not found (pip install imageio-ffmpeg, or install ffmpeg).")
    out_dir.mkdir(parents=True, exist_ok=True)
    script = normalise_script(script)
    (out_dir / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    sc = Scene(script)
    ts = sc.time_map(fps)
    nf = len(ts)
    ev = sc.events(ts, fps)
    parts_dir = out_dir / "parts"
    parts_dir.mkdir(exist_ok=True)
    n = workers or max(1, min(8, (os.cpu_count() or 2) - 1))
    n = max(1, min(n, nf // 30 or 1))
    ch = (nf + n - 1) // n
    log(f"Rendering {nf} frames ({nf / fps:.1f} s at {fps} fps, {width}x{height}) with {n} worker(s)...")
    spec = out_dir / "parts" / "spec.json"
    spec.write_text(json.dumps({"script": script, "w": width, "h": height, "fps": fps}), encoding="utf-8")
    procs = []
    py = _python_exe()
    for i in range(n):
        part = parts_dir / f"p{i:02d}.mp4"
        procs.append((part, subprocess.Popen([py, str(Path(__file__).resolve()), "part", str(spec), str(i * ch), str((i + 1) * ch), str(part)],
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))))
    wav, wav_n = out_dir / "audio_raw.wav", out_dir / "audio.wav"
    _audio(ev, wav)
    lj = loudnorm(ff, wav, wav_n)
    errs = []
    for part, p in procs:
        _o, e = p.communicate()
        if p.returncode != 0 or not part.is_file():
            errs.append(e[-600:])
    if errs:
        raise RuntimeError("Rendering failed: " + errs[0])
    lst = parts_dir / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p, _ in procs), encoding="utf-8")
    video_only = out_dir / "video_only.mp4"
    _run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video_only)])
    safe = re.sub(r"[^A-Za-z0-9 _-]+", "", sc.title).strip().replace(" ", "-")[:40] or "stickman"
    final = out_dir / f"{safe}.mp4"
    _run([ff, "-y", "-loglevel", "error", "-i", str(video_only), "-i", str(wav_n), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
          "-shortest", "-movflags", "+faststart", str(final)])
    thumb = thumbnail(script, out_dir / f"{safe}-thumb.jpg", width, height)
    for p, _ in procs:
        p.unlink(missing_ok=True)
    for extra in (lst, spec, video_only, wav):
        extra.unlink(missing_ok=True)
    try:
        parts_dir.rmdir()
    except OSError:
        pass
    if not final.is_file():
        raise RuntimeError("ffmpeg did not write the final video.")
    return {"video": str(final), "thumbnail": str(thumb), "frames": nf, "seconds": round(nf / fps, 2), "width": width, "height": height,
            "fps": fps, "loudness_in": float(lj.get("input_i", 0)), "loudness_lufs": lj.get("output_i"), "slowmo_ranges": len(sc.slows), "script": str(out_dir / "script.json")}


# ------------------------------------------------------------------ script: normalise / from a brief
def normalise_script(script: Any) -> dict[str, Any]:
    if isinstance(script, str):
        script = json.loads(script)
    if not isinstance(script, dict):
        raise ValueError("The script must be a JSON object with fighters and beats.")
    beats = []
    for b in script.get("beats") or []:
        if not isinstance(b, dict):
            continue
        t = str(b.get("type") or "").lower().replace("-", "_").replace(" ", "_")
        if t not in BEATS:
            continue
        nb = {"type": t}
        for k in ("who", "emotion", "text", "move", "duration", "count", "factor", "blocked", "moves", "dutch"):
            if k in b:
                nb[k] = b[k]
        if t == "combo":
            nb["moves"] = [m for m in (b.get("moves") or []) if m in MOVES][:8] or ["jab", "cross"]
        if "emotion" in nb and nb["emotion"] not in EMOTIONS:
            nb["emotion"] = "angry"
        if "duration" in nb:
            nb["duration"] = clamp(float(nb["duration"] or 1), .2, 6)
        beats.append(nb)
    if not beats:
        raise ValueError("The script has no usable beats.")
    fs = [f for f in (script.get("fighters") or []) if isinstance(f, dict)][:2]
    while len(fs) < 2:
        fs.append([{"name": "Blue", "color": "#2f7bff"}, {"name": "Red", "color": "#ff3b3b"}][len(fs)])
    return {"title": str(script.get("title") or f"{fs[0].get('name', 'Blue')} vs {fs[1].get('name', 'Red')}")[:60],
            "fighters": [{"name": str(f.get("name") or "Fighter")[:20], "color": f.get("color") or "#888888"} for f in fs], "beats": beats}


BRIEF_PROMPT = """Write a short Alan Becker-style stickman fight as JSON (about 15-30 seconds). Allowed beat types: intro, approach,
close_up (who, emotion, optional text), taunt (who, text), combo (who, moves, blocked list), dodge (who), exchange (count),
slowmo (who, move), finisher (who, move), victory (who, text), pause (duration). Moves: {moves}. Emotions: {emotions}.
Use close-ups for emotion before big moments, mix blocks and dodges into combos, one slowmo moment, end with a finisher and victory.
Fighters are A (left) and B (right). Return JSON only: {{"title": "...", "fighters": [{{"name": "...", "color": "#rrggbb"}}, {{...}}], "beats": [...]}}
Brief: {brief}"""


def script_from_brief(brief: str, use_model: bool = True) -> dict[str, Any]:
    brief = " ".join(str(brief or "").split())[:600]
    if use_model and os.environ.get("PEDBOT_STICKMAN_NO_MODEL") != "1":
        try:
            import project_builder

            text, _m = project_builder.ask_once(BRIEF_PROMPT.format(moves=", ".join(MOVES), emotions=", ".join(EMOTIONS), brief=brief), "code")
            import llm

            return normalise_script(llm.json_from(text))
        except Exception:
            pass
    names = re.findall(r"\b([A-Z][a-z]{2,12})\b", brief)
    colors = [c for c in ("blue", "red", "green", "orange", "purple", "yellow", "pink", "cyan", "black") if c in brief.lower()]
    a = names[0] if names else (colors[0].title() if colors else "Blue")
    b = names[1] if len(names) > 1 else (colors[1].title() if len(colors) > 1 else "Red")
    ca = colors[0] if colors else "blue"
    cb = colors[1] if len(colors) > 1 else "red"
    big = "roundhouse" if "kick" in brief.lower() else "uppercut"
    return normalise_script({
        "title": f"{a} vs {b}",
        "fighters": [{"name": a, "color": ca}, {"name": b, "color": cb}],
        "beats": [{"type": "intro"}, {"type": "approach"}, {"type": "close_up", "who": "B", "emotion": "smirk", "text": "Is that all?"},
                  {"type": "close_up", "who": "A", "emotion": "angry"}, {"type": "combo", "who": "A", "moves": ["jab", "cross", "kick"], "blocked": [True, True, False]},
                  {"type": "dodge", "who": "A"}, {"type": "exchange", "count": 3}, {"type": "slowmo", "who": "B", "move": big},
                  {"type": "close_up", "who": "A", "emotion": "determined"}, {"type": "finisher", "who": "A", "move": "spin_kick"},
                  {"type": "victory", "who": "A"}]})


# ------------------------------------------------------------------ tools (background jobs)
_jobs: dict[str, dict[str, Any]] = {}
_jlock = threading.Lock()


def _default_dir(title: str) -> Path:
    try:
        import agent_config

        base = agent_config.default_output_dir()
    except Exception:
        base = Path.home() / "Videos"
    safe = re.sub(r"[^A-Za-z0-9 _-]+", "", title).strip()[:40] or "Stickman"
    return Path(base) / "Stickman" / f"{safe} {time.strftime('%Y-%m-%d %H%M')}"


def make_stickman_animation(brief: str = "", script: Any = None, title: str = "", output_folder: str = "", workers: int = 0) -> dict[str, Any]:
    """Start rendering a stickman fight video in the background. Returns a job id; stickman_status shows progress."""
    try:
        sc = normalise_script(script) if script else script_from_brief(brief or title or "two stickmen fight")
        if title:
            sc["title"] = title[:60]
        out = Path(output_folder).expanduser() if output_folder else _default_dir(sc["title"])
        jid = time.strftime("%H%M%S") + f"-{len(_jobs) + 1}"
        job = {"id": jid, "status": "running", "title": sc["title"], "folder": str(out), "log": [], "started": time.time()}
        with _jlock:
            _jobs[jid] = job

        def work():
            try:
                res = build(sc, out, workers=int(workers or 0), log=lambda m: job["log"].append(m))
                job.update(status="done", result=res)
                job["log"].append(f"Done: {res['video']}")
            except Exception as exc:
                job.update(status="failed", error=str(exc)[:600])
        threading.Thread(target=work, daemon=True, name=f"stickman-{jid}").start()
        return {"ok": True, "job": jid, "folder": str(out), "beats": len(sc["beats"]), "title": sc["title"],
                "message": f"Rendering '{sc['title']}' (1080x1920, 60 fps) into {out}. Check stickman_status."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def stickman_status(job: str = "") -> dict[str, Any]:
    with _jlock:
        jobs = list(_jobs.values())
    if not jobs:
        return {"ok": True, "message": "No stickman videos rendered in this session.", "jobs": []}
    j = next((x for x in jobs if x["id"] == job), jobs[-1]) if job else jobs[-1]
    out = {k: j[k] for k in ("id", "status", "title", "folder") if k in j}
    out["log"] = j["log"][-6:]
    if j.get("result"):
        out.update(j["result"])
    if j.get("error"):
        out["error"] = j["error"]
    return {"ok": True, **out}


DECLARATIONS = [
    {"name": "make_stickman_animation",
     "description": "Make an Alan Becker-style stickman fight video (1080x1920, 60 fps, music + SFX at -14 LUFS, thumbnail) from a brief or a "
                    "script (beats: intro, approach, close_up, taunt, combo, dodge, exchange, slowmo, finisher, victory). Slow motion is "
                    "rendered with extra frames; playback is never sped up. Runs in the background.",
     "parameters": {"type": "object", "properties": {
         "brief": {"type": "string", "description": "One or two sentences: who fights, colours, mood."},
         "script": {"type": "string", "description": "Optional full script as JSON text (title, fighters, beats)."},
         "title": {"type": "string"}, "output_folder": {"type": "string"}}, "required": []}},
    {"name": "stickman_status", "description": "Progress and result (video + thumbnail paths) of a stickman render.",
     "parameters": {"type": "object", "properties": {"job": {"type": "string"}}, "required": []}},
]
TOOLS = {"make_stickman_animation": make_stickman_animation, "stickman_status": stickman_status}


if __name__ == "__main__" and len(sys.argv) >= 6 and sys.argv[1] == "part":
    _spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    render_part(_spec["script"], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], _spec["w"], _spec["h"], _spec["fps"])
