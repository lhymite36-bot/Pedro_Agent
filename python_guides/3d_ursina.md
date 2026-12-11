<!-- keywords: ursina, 3d game, first person, firstpersoncontroller, fps game, entity, model, texture, collider, collision, raycast, boxcast, lighting, directionallight, shadows, lit_with_shadows_shader, sky, ui, text, button, input, update, held_keys, mouse, camera, ursina game, minecraft clone, platformer -->
# Ursina: 3D games in Python (the default for 3D games)

pip install ursina  (Panda3D comes with it). Docs: https://www.ursinaengine.org/api_reference.html

## Skeleton (full quality)
```python
from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.shaders import lit_with_shadows_shader, unlit_shader

app = Ursina(title="My Game", vsync=False)          # vsync off = uncapped FPS
Entity.default_shader = lit_with_shadows_shader     # every entity is lit + receives shadows
ground = Entity(model="plane", scale=60, texture="grass", texture_scale=(12, 12), collider="box")
sun = DirectionalLight(shadows=True, shadow_map_resolution=(4096, 4096))
sun.look_at(Vec3(1, -1.4, -0.8))
sun.update_bounds(ground)                           # shadow area covers the level
AmbientLight(color=color.rgba(0.35, 0.38, 0.45, 1))
Sky(texture="sky_sunset", shader=unlit_shader)      # the sky must stay unlit
player = FirstPersonController(position=(0, 1, 0), speed=7)

def update():                  # runs every frame; time.dt = seconds since last frame
    if held_keys["escape"]:
        application.quit()

def input(key):                # one call per key press: 'left mouse down', 'space', 'e' ...
    if key == "left mouse down" and mouse.hovered_entity:
        destroy(mouse.hovered_entity)

app.run()
```

## Entities
- `Entity(model="cube"|"sphere"|"plane"|"quad"|"icosphere"|"my_model.glb", texture="brick"|"white_cube"|"grass"|"file.png", color=color.azure, position=(x,y,z), rotation=(x,y,z), scale=..., collider="box"|"sphere"|"mesh")`
- Built-in textures: brick, grass, white_cube, shore, noise, sky_default, sky_sunset, heightmap_1. Your own: put PNGs next to main.py (or in textures/) and pass the file name.
- Models: .glb/.gltf/.obj/.bam next to main.py; `load_model("ship")`. Make detailed ones in Blender (run_blender_task) and export .glb or .obj.
- Parent/child: `Entity(parent=player, ...)`; animate with `e.animate_position(target, duration=0.5, curve=curve.out_expo)`, `e.shake()`, `invoke(fn, delay=1)`.
- `destroy(e)`, `e.enabled = False`, `e.visible = False`.

## Collisions
- Colliders: `collider="box"` on walls/floor. FirstPersonController already stops at colliders and handles gravity and jumping.
- Ray: `hit = raycast(origin, direction, distance=10, ignore=(player,))` -> hit.hit, hit.entity, hit.point, hit.normal.
- Overlap: `e.intersects(other).hit` or `boxcast(...)`. Simple pickups: distance check in plain Python (testable): `distance(player, coin) < 1.5`.

## Lighting and quality
- Full quality: DirectionalLight(shadows=True) 4096 map, AmbientLight, lit_with_shadows_shader, MSAA (`from panda3d.core import loadPrcFileData; loadPrcFileData("", "framebuffer-multisample 1\nmultisamples 4")` BEFORE Ursina(), then `app.render.setAntialias(AntialiasAttrib.MMultisample)`).
- Bloom: `from direct.filter.CommonFilters import CommonFilters; f = CommonFilters(app.win, app.cam); f.setBloom(intensity=1.2, size="large")`.
- SSAO: `f.setAmbientOcclusion(...)` is a Cg shader: works with NVIDIA/AMD drivers on Windows, breaks the sky on Linux Mesa. Guard it (`sys.platform == "win32"`) and offer `--no-ssao`.
- Performance mode: vsync=True, shadow map 1024, no CommonFilters, FPS cap 60 (`ClockObject.getGlobalClock().setMode(ClockObject.MLimited); setFrameRate(60)`).
- FPS counter: `window.fps_counter.enabled = True`.

## UI
`Text(text="Score: 0", position=window.top_left + Vec3(.03, -.03, 0), scale=1.4)`, `Button(text="Play", scale=(.3,.1), on_click=start)`, `WindowPanel`, `HealthBar(max_value=100)`. Pause: `application.paused = True`; show the mouse with `mouse.locked = False`.

## Screenshot check (tests)
```python
if "--screenshot" in sys.argv:
    n = {"f": 0}
    def shot(task):
        n["f"] += 1
        if n["f"] == 30:
            app.win.saveScreenshot(path); application.quit()
        return task.cont
    app.taskMgr.add(shot, "shot")
```
On the box it runs under xvfb-run; on Pedro's PC it opens a window for a second.

## Gotchas
- `from ursina import *` also exports `time` (with time.dt) and `color`; do not shadow them.
- Set Entity.default_shader BEFORE creating entities; give Sky and UI an unlit shader.
- A FirstPersonController needs a floor with a collider or the player falls forever.
- Large levels: combine static meshes (`e.combine()`) for speed.
