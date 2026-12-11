<!-- keywords: example, worked example, 3d game, ursina, first person, coin game, collect, shadows, bloom, ssao, msaa, performance mode, screenshot, game logic, pytest, build a 3d game -->
# Worked example: first-person 3D coin game in Ursina (full quality, tested)

**Task:** "Make me a 3D game where I walk around and collect coins."

## Plan
1. game_logic.py: coins, score, pickup radius, win check (no 3D imports, pytest-tested).
2. main.py: Ursina world (textured ground, brick walls, pillars), sun with 4096 shadows, ambient light, unlit sky, bloom (+SSAO on Windows), 4x MSAA, uncapped FPS, FirstPersonController, HUD.
3. Flags: --performance (fallback), --screenshot shot.png (render 30 frames, save, quit).
4. Run tests, take the screenshot, LOOK at it (on the box this caught a black sky caused by the Cg SSAO filter on Mesa: SSAO is now Windows-only with --no-ssao).

Run: pip install ursina, then python main.py. Tested: 2 pytest tests pass, screenshots rendered under xvfb (full and performance).

### ursina_game/game_logic.py
```python
"""Game rules with no 3D imports, so they can be tested without a window."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass
class Coin:
    x: float
    z: float
    taken: bool = False


@dataclass
class GameState:
    coins: list[Coin] = field(default_factory=list)
    score: int = 0
    pickup_radius: float = 1.5

    @classmethod
    def new(cls, count: int = 12, size: float = 20.0, seed: int | None = 1) -> "GameState":
        rng = random.Random(seed)
        coins = [Coin(rng.uniform(-size, size), rng.uniform(-size, size)) for _ in range(count)]
        return cls(coins=coins)

    def try_pickup(self, px: float, pz: float) -> list[int]:
        """Collect every coin within pickup_radius of the player; return their indexes."""
        got = []
        for i, c in enumerate(self.coins):
            if not c.taken and math.hypot(c.x - px, c.z - pz) <= self.pickup_radius:
                c.taken = True
                self.score += 1
                got.append(i)
        return got

    @property
    def won(self) -> bool:
        return all(c.taken for c in self.coins)
```

### ursina_game/test_game_logic.py
```python
from game_logic import GameState, Coin


def test_pickup_and_win():
    g = GameState(coins=[Coin(0, 0), Coin(10, 10)])
    assert g.try_pickup(0.5, 0.5) == [0]
    assert g.try_pickup(0.5, 0.5) == []      # cannot take twice
    assert g.score == 1 and not g.won
    g.try_pickup(10, 10)
    assert g.won


def test_new_is_repeatable():
    a, b = GameState.new(seed=3), GameState.new(seed=3)
    assert [(c.x, c.z) for c in a.coins] == [(c.x, c.z) for c in b.coins]
```

### ursina_game/main.py
```python
"""Coin Hunt: a first-person 3D game in Ursina, full quality by default.

Run:  python main.py                 (full quality: PBR-style lit shader, real-time shadows, bloom + SSAO, no FPS cap)
      python main.py --performance   (fallback for slow PCs: no post effects, small shadow map, 60 FPS cap)
      python main.py --screenshot shot.png   (renders a few frames, saves a picture, quits: used by tests)
Controls: WASD move, mouse look, Space jump, Esc quit.
"""
from __future__ import annotations

import argparse
import math
import sys

from ursina import (AmbientLight, DirectionalLight, Entity, Sky, Text, Ursina, Vec3, application, camera, color,
                    destroy, held_keys, time, window)
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.shaders import lit_with_shadows_shader, unlit_shader

from game_logic import GameState

args = argparse.ArgumentParser()
args.add_argument("--performance", action="store_true", help="lower settings for slow PCs")
args.add_argument("--screenshot", default="", help="save a picture after a few frames and quit")
args.add_argument("--no-ssao", action="store_true", help="turn ambient occlusion off if the sky turns black")
opts, _ = args.parse_known_args()
PERF = opts.performance
if not PERF:   # 4x multisample anti-aliasing (must be set before the window opens)
    from panda3d.core import loadPrcFileData
    loadPrcFileData("", "framebuffer-multisample 1\nmultisamples 4")

app = Ursina(title="Coin Hunt", vsync=PERF, borderless=False, development_mode=False,
             size=(1280, 720) if opts.screenshot else None)
window.fps_counter.enabled = not opts.screenshot
if PERF:
    from panda3d.core import ClockObject
    ClockObject.getGlobalClock().setMode(ClockObject.MLimited)
    ClockObject.getGlobalClock().setFrameRate(60)

Entity.default_shader = lit_with_shadows_shader

# --- world: detailed ground, walls, pillars and props
ground = Entity(model="plane", scale=(60, 1, 60), texture="grass", texture_scale=(12, 12), collider="box")
for x, z, sx, sz in [(0, 30, 60, 1), (0, -30, 60, 1), (30, 0, 1, 60), (-30, 0, 1, 60)]:
    Entity(model="cube", position=(x, 2, z), scale=(sx, 4, sz), texture="brick", texture_scale=(sx / 2, 2),
           color=color.rgb(0.85, 0.8, 0.75), collider="box")
for i in range(16):
    a = i / 16 * math.tau
    Entity(model="cube", position=(math.cos(a) * 14, 3, math.sin(a) * 14), scale=(1.2, 6, 1.2), texture="white_cube",
           color=color.hsv(30 + i * 8, 0.25, 0.9), collider="box")
    Entity(model="sphere", position=(math.cos(a) * 14, 6.6, math.sin(a) * 14), scale=1.3, color=color.rgb(1, 0.85, 0.5))

# --- light: a sun with real-time shadows over the whole arena
sun = DirectionalLight(shadows=True, shadow_map_resolution=(1024, 1024) if PERF else (4096, 4096))
sun.look_at(Vec3(1, -1.4, -0.8))
sun.update_bounds(ground)
AmbientLight(color=color.rgba(0.35, 0.38, 0.45, 1))
Sky(texture="sky_sunset", shader=unlit_shader)   # the sky must not be lit or shadowed

# --- post-processing: bloom + ambient occlusion (off in performance mode)
if not PERF:
    try:
        from direct.filter.CommonFilters import CommonFilters
        filters = CommonFilters(app.win, app.cam)
        filters.setBloom(blend=(0.3, 0.4, 0.3, 0.0), mintrigger=0.6, maxtrigger=1.0, desat=0.4, intensity=1.2, size="large")
        # SSAO is a Cg shader: NVIDIA/AMD drivers on Windows run it; Linux Mesa cannot (it blacks out the sky)
        if sys.platform == "win32" and not opts.no_ssao:
            filters.setAmbientOcclusion(numsamples=32, radius=0.08, amount=2.0, strength=0.01, falloff=0.000002)
    except Exception as exc:          # a GPU without Cg support refuses SSAO: keep playing without it
        print("post effects off:", exc)

# --- game objects
state = GameState.new(count=12, size=24)
coins = [Entity(model="sphere", scale=(0.9, 0.9, 0.25), position=(c.x, 1.2, c.z), color=color.gold) for c in state.coins]
player = FirstPersonController(position=(0, 1, -10), speed=7)
score = Text(text="Coins: 0 / 12", position=window.top_left + Vec3(0.03, -0.03, 0), scale=1.4, color=color.white)


def update():
    for e, c in zip(coins, state.coins):
        if not c.taken:
            e.rotation_y += 120 * time.dt
            e.y = 1.2 + math.sin(time.time() * 3 + c.x) * 0.15
    for i in state.try_pickup(player.x, player.z):
        destroy(coins[i])
    score.text = f"Coins: {state.score} / {len(state.coins)}" + ("  - You win!" if state.won else "")
    if held_keys["escape"]:
        application.quit()


if opts.screenshot:
    camera.rotation_x = 12
    frames = {"n": 0}

    def shoot():
        frames["n"] += 1
        if frames["n"] == 30:
            app.win.saveScreenshot(opts.screenshot)
            print("saved", opts.screenshot)
            sys.stdout.flush()
            application.quit()
        return shoot

    from direct.task import Task  # noqa: F401
    app.taskMgr.add(lambda task: (shoot(), task.cont)[1], "shot")

if not PERF:
    from panda3d.core import AntialiasAttrib
    app.render.setAntialias(AntialiasAttrib.MMultisample)

app.run()
```
