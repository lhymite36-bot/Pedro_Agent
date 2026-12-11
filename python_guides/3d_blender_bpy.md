<!-- keywords: blender, bpy, blender python, run_blender_task, blender script, 3d model, render, eevee, cycles, principled bsdf, material, modifier, bevel, subdivision, subsurf, camera, light, area light, compositor, glare, bloom, export, glb, fbx, obj, blend file, blender 5, blender 5.2, product render, asset for game -->
# Blender bpy scripting (Pedro has Blender 5.2)

In Ped Bot use **run_blender_task(name, script, output_path)**: the script only builds the scene; the tool adds the save/export (.blend/.fbx/.obj), writes a scene report and renders a preview to check. Rules the tool enforces: the script must use bpy; no file paths, no open(), no save/export calls, no os/subprocess/network, no "..". Check progress with blender_job_status.

## Building blocks (Blender 4.2 - 5.x)
```python
import bpy, math
bpy.ops.wm.read_factory_settings(use_empty=True)          # start clean
bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=1.6, depth=0.5)
obj = bpy.context.object
bev = obj.modifiers.new("Bevel", "BEVEL"); bev.width, bev.segments = 0.06, 8
sub = obj.modifiers.new("Subdiv", "SUBSURF"); sub.levels = sub.render_levels = 2
bpy.ops.object.shade_smooth()

mat = bpy.data.materials.new("Gold"); mat.use_nodes = True
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (1.0, 0.77, 0.34, 1)
bsdf.inputs["Metallic"].default_value = 1.0
bsdf.inputs["Roughness"].default_value = 0.15
# 4.x/5.x socket names: "Emission Color", "Emission Strength", "Coat Weight", "Transmission Weight", "Subsurface Weight"
obj.data.materials.append(mat)
```
- Lights: `bpy.data.lights.new(name, "AREA"|"SUN"|"SPOT"|"POINT")`, energy in watts (area key 1000-1500), `shadow_soft_size` = softer shadows; link with `bpy.data.objects.new(name, data)` + `scene.collection.objects.link(o)`; aim with a TRACK_TO constraint.
- Camera: `cam.data.lens = 60`, depth of field `cam.data.dof.use_dof = True; focus_object; aperture_fstop = 2.8`; `scene.camera = cam`.
- Engine: EEVEE id is "BLENDER_EEVEE_NEXT" in 4.2-4.4 and "BLENDER_EEVEE" in 5.x: try both. Cycles = "CYCLES" (slower, path traced; GPU via preferences).
- EEVEE quality: `scene.eevee.taa_render_samples = 128`, `use_raytracing = True` (screen-space reflections/GI in 4.2+), `shadow_ray_count = 3`. Bloom moved out of EEVEE in 4.2: add a compositor Glare node (FOG_GLOW).
- Colour: view_transform "AgX" (4.0+) or "Filmic".
- Animation: `obj.location = (0,0,0); obj.keyframe_insert("location", frame=1)`, `scene.frame_end = 120`, interpolation in fcurves.
- Use `use_nodes` today; Blender 5 warns it will go in 6.0 (nodes become default).
- For game assets: keep polygon counts sensible per object, apply modifiers, export .glb (for Ursina/Panda3D/three.js) when Pedro asks for a file the tool cannot export, or .fbx/.obj via run_blender_task.

## Standalone (outside Ped Bot)
`blender --background --python make_scene.py -- --out C:/Users/Pedro/Desktop/render.png` (arguments after "--" reach the script through sys.argv). See example_3d_blender_scene for a full tested product shot.
