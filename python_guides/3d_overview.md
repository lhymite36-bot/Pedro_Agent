<!-- keywords: 3d, 3d game, 3d app, game engine, ursina, panda3d, pygame, opengl, moderngl, pyopengl, three.js, threejs, blender, bpy, pbr, shadows, bloom, ssao, post processing, quality, performance mode, fps, screenshot, which engine -->
# 3D apps and games in Python: which tool, and the quality rules

## Pick the tool
| Want | Use | Why |
|---|---|---|
| A 3D game (first person, collect, shoot, platformer, sandbox) | **Ursina** (default) | Python-first, FirstPersonController, colliders, UI, shadows in a few lines; built on Panda3D |
| A bigger engine, more control, glTF models, PBR pipeline | **Panda3D** + panda3d-simplepbr (+ panda3d-gltf) | full engine, PBR, shadows, offscreen rendering |
| Your own renderer / shaders / visualiser | **pygame + ModernGL** (modern) or PyOpenGL (old style) | full GPU control: PBR, shadow maps, HDR, bloom |
| A 3D model, product render, animation or asset | **Blender bpy** through run_blender_task | Pedro has Blender 5.2; best quality, exports .blend/.fbx/.obj |
| 3D in a web page or a web app | **three.js** | runs in the browser; PBR, shadows, post effects, GLTF |

All free and open source: pip install ursina / panda3d panda3d-simplepbr / pygame moderngl numpy pillow; three.js from a CDN or npm.

## Quality: full quality is the default (Pedro wants it to "go all out")
- **PBR materials**: metallic + roughness (Ursina lit_with_shadows_shader; Panda3D simplepbr Material.setMetallic/setRoughness; ModernGL Cook-Torrance shader; three.js MeshStandardMaterial/MeshPhysicalMaterial; Blender Principled BSDF).
- **Real-time shadows**: a directional "sun" with a 4096 shadow map and soft (PCF) filtering.
- **Post-processing**: bloom/glow and ambient occlusion (SSAO/GTAO), ACES or AgX tone mapping, MSAA anti-aliasing (4-8x).
- **Detailed models**: smooth shading, enough segments (spheres 64x128, torus knots 256+), bevels and subdivision in Blender, image-based lighting (environment map) for reflections.
- **FPS**: vsync off and no frame cap by default (uncapped / as high as the GPU gives); show an FPS counter.

## Always add a performance mode (fallback toggle)
Every 3D app gets a `--performance` flag (web: `?performance=1`) that switches to: 1024 shadow map, no post effects, no MSAA, fewer segments, vsync on and a 60 FPS cap. Mention it in the README: "If it runs slowly, start it with --performance". Pedro's PC has an NVIDIA GeForce MX130 (entry level), so the fallback matters there, but full quality stays the default.

## Prove it renders: the screenshot check
Every 3D program gets `--screenshot out.png`: render a few frames, save a picture, quit. Then look at the picture (not just the exit code): is the scene visible, lit, not black, nothing missing?
- Ursina/Panda3D: `app.win.saveScreenshot(path)` after ~30 frames (with Panda3D + simplepbr call `app.taskMgr.step()` per frame, not graphicsEngine.renderFrame, or simplepbr's inputs are missing).
- Panda3D headless: `loadPrcFileData("", "window-type offscreen")`.
- ModernGL headless: `moderngl.create_standalone_context(require=330)` (backend="egl" on Linux), render to a framebuffer, `fbo.read()` -> Pillow.
- three.js: `preserveDrawingBuffer: true` and a `window.__frames` counter; screenshot with a headless browser after enough frames.
- Blender: run_blender_task renders a preview next to the file; standalone `bpy.ops.render.render(write_still=True)`.

## Separate logic from rendering
Keep rules (score, health, spawning, collisions on plain numbers, level data) in a module with no 3D imports, and test it with pytest. The 3D file only draws and reads input.

## Common 3D problems
| Symptom | Cause | Fix |
|---|---|---|
| Black screen | camera inside/behind objects, no light, wrong near/far | move camera back, add sun + ambient, near 0.1 far 200 |
| Objects look inside out / dark on the lit side | wrong triangle winding with back-face culling | swap two vertex indices or disable culling |
| Sky goes black with post effects | a filter shader failed (e.g. Cg SSAO on Mesa/Linux) | turn that one filter off (keep bloom), or use --no-ssao |
| Shadow acne / stripes | depth bias too small | raise shadow bias a little (0.0015 in GLSL, -0.0002 in three.js) |
| Shadows cut off | shadow camera too small | widen the ortho shadow camera to cover the play area |
| Metals look black | no environment to reflect | add an environment map (three.js RoomEnvironment/PMREM, simplepbr env_map, Blender world) |
| Very slow | 4096 shadows + SSAO + MSAA on a weak GPU | --performance |
