<!-- keywords: example, worked example, blender, bpy, run_blender_task, product render, eevee, principled bsdf, gold, bevel, subdivision, area light, depth of field, glare, compositor, blender 5 -->
# Worked example: Blender product shot with bpy (tested on Blender 5.0)

Bevelled marble pedestal, subdivided gold torus, six glowing spheres, key/fill/rim lights with soft shadows, depth of field, EEVEE (engine name differs between 4.x and 5.x), AgX, compositor glare for bloom. In Ped Bot pass the script to run_blender_task (it passes the tool safety checks; the tool saves the file and renders a preview). Standalone: blender --background --python make_scene.py -- --out render.png [--performance].

### blender_bpy/make_scene.py
```python
"""Blender (bpy) script: a detailed product shot - bevelled pedestal, subdivided glossy sculpture, PBR materials,
3-point lighting with soft shadows, EEVEE with ambient occlusion + bloom-style glare, saved as PNG + .blend + .glb.

In Ped Bot: pass this as the script of run_blender_task (it saves/exports for you). Standalone:
    blender --background --python make_scene.py -- --out C:/Users/You/Desktop/render.png [--performance]
Works in Blender 4.2 to 5.x.
"""
import math
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[argv.index("--out") + 1] if "--out" in argv else "//render.png"
PERF = "--performance" in argv

# --- clean scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def pbr(name, color, metallic=0.0, roughness=0.4, emission=None, strength=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


# --- models
bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=1.6, depth=0.5, location=(0, 0, 0.25))
ped = bpy.context.object
bev = ped.modifiers.new("Bevel", "BEVEL")
bev.width, bev.segments = 0.06, 4 if PERF else 8
ped.data.materials.append(pbr("Marble", (0.85, 0.84, 0.82), roughness=0.25, coat=0.5))
bpy.ops.object.shade_smooth()

bpy.ops.mesh.primitive_torus_add(major_radius=0.8, minor_radius=0.28, major_segments=96, minor_segments=32, location=(0, 0, 1.45),
                                 rotation=(math.radians(70), 0, math.radians(25)))
knot = bpy.context.object
sub = knot.modifiers.new("Subdiv", "SUBSURF")
sub.levels = sub.render_levels = 1 if PERF else 2
knot.data.materials.append(pbr("Gold", (1.0, 0.77, 0.34), metallic=1.0, roughness=0.15))
bpy.ops.object.shade_smooth()

for i in range(6):
    a = i / 6 * math.tau
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3 if PERF else 5, radius=0.18, location=(math.cos(a) * 1.25, math.sin(a) * 1.25, 0.68))
    o = bpy.context.object
    o.data.materials.append(pbr(f"Glow{i}", (0.05, 0.05, 0.05), emission=(0.3, 0.7, 1.0), strength=6.0))
    bpy.ops.object.shade_smooth()

bpy.ops.mesh.primitive_plane_add(size=40)
bpy.context.object.data.materials.append(pbr("Floor", (0.06, 0.065, 0.08), roughness=0.35))

# --- lights: key, fill, rim (soft shadows from light size)
def light(name, kind, loc, energy, size, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, kind)
    d.energy, d.color = energy, color
    if hasattr(d, "shadow_soft_size"):
        d.shadow_soft_size = size
    o = bpy.data.objects.new(name, d)
    o.location = loc
    scene.collection.objects.link(o)
    c = o.constraints.new("TRACK_TO")
    c.target = knot
    return o


light("Key", "AREA", (4, -4, 5), 1200, 2.5, (1.0, 0.95, 0.88))
light("Fill", "AREA", (-5, -2, 3), 300, 4.0, (0.75, 0.85, 1.0))
light("Rim", "SPOT", (0, 5, 4), 1500, 0.4, (0.6, 0.8, 1.0))

world = bpy.data.worlds.new("World")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.04, 0.045, 0.06, 1)
scene.world = world

# --- camera
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(cam)
cam.location = (5.2, -5.2, 3.0)
cam.data.lens = 60
cam.data.dof.use_dof = not PERF
cam.data.dof.focus_object = knot
cam.data.dof.aperture_fstop = 2.8
cam.constraints.new("TRACK_TO").target = knot
scene.camera = cam

# --- render: EEVEE (named BLENDER_EEVEE_NEXT in 4.2-4.4, BLENDER_EEVEE again in 5.x)
for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        scene.render.engine = engine
        break
    except TypeError:
        continue
ee = scene.eevee
for attr, val in (("taa_render_samples", 16 if PERF else 128), ("use_shadows", True), ("use_raytracing", not PERF),
                  ("use_gtao", True), ("shadow_ray_count", 1 if PERF else 3)):
    if hasattr(ee, attr):
        setattr(ee, attr, val)
scene.render.resolution_x, scene.render.resolution_y = (960, 540) if PERF else (1920, 1080)
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"

# bloom-style glare in the compositor (EEVEE "Bloom" was replaced by the Glare node in 4.2+)
scene.use_nodes = True
tree = scene.node_tree if hasattr(scene, "node_tree") and scene.node_tree else None
if tree is not None and not PERF:
    rl = tree.nodes.get("Render Layers") or tree.nodes.new("CompositorNodeRLayers")
    comp = tree.nodes.get("Composite") or tree.nodes.new("CompositorNodeComposite")
    glare = tree.nodes.new("CompositorNodeGlare")
    if hasattr(glare, "glare_type"):
        glare.glare_type = "FOG_GLOW" if "FOG_GLOW" in [i.identifier for i in glare.bl_rna.properties["glare_type"].enum_items] else glare.glare_type
    tree.links.new(rl.outputs["Image"], glare.inputs[0])
    tree.links.new(glare.outputs[0], comp.inputs["Image"])

# run_blender_task saves the model and renders its own preview, so only render here when run standalone with --out
if "--out" in argv:
    scene.render.filepath = OUT
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", bpy.path.abspath(OUT))
```
