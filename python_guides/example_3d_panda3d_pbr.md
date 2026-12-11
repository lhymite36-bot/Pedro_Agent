<!-- keywords: example, worked example, panda3d, simplepbr, pbr, metallic, roughness, spheres, shadows, offscreen, screenshot, procedural mesh, geomvertexdata, showroom -->
# Worked example: PBR showroom in Panda3D + simplepbr (tested offscreen)

15 detailed spheres (48x96 segments) with metallic rising left to right and roughness front to back, a 4096 shadow-casting sun, a blue rim light, 8x MSAA, HDR exposure, no FPS cap. --performance and --screenshot as usual. Lesson learned: with simplepbr call app.taskMgr.step() before saveScreenshot (renderFrame alone fails with "camera_world_position is not present").

pip install panda3d panda3d-simplepbr

### panda3d_showroom/meshes.py
```python
"""Procedural meshes with smooth normals (no files needed)."""
from __future__ import annotations

import math

from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter


def uv_sphere(radius: float = 1.0, rings: int = 48, segments: int = 96, name: str = "sphere") -> GeomNode:
    """A smooth sphere. 48 x 96 = about 9,000 triangles: detailed enough for close-ups."""
    vdata = GeomVertexData(name, GeomVertexFormat.getV3n3t2(), Geom.UHStatic)
    vdata.setNumRows((rings + 1) * (segments + 1))
    pos, nrm, uv = GeomVertexWriter(vdata, "vertex"), GeomVertexWriter(vdata, "normal"), GeomVertexWriter(vdata, "texcoord")
    for r in range(rings + 1):
        phi = math.pi * r / rings
        for s in range(segments + 1):
            theta = 2 * math.pi * s / segments
            x, y, z = math.sin(phi) * math.cos(theta), math.sin(phi) * math.sin(theta), math.cos(phi)
            pos.addData3(x * radius, y * radius, z * radius)
            nrm.addData3(x, y, z)
            uv.addData2(s / segments, 1 - r / rings)
    tris = GeomTriangles(Geom.UHStatic)
    for r in range(rings):
        for s in range(segments):
            a = r * (segments + 1) + s
            b = a + segments + 1
            tris.addVertices(a, b, a + 1)
            tris.addVertices(a + 1, b, b + 1)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def plane(size: float = 20.0, name: str = "plane") -> GeomNode:
    vdata = GeomVertexData(name, GeomVertexFormat.getV3n3t2(), Geom.UHStatic)
    pos, nrm, uv = GeomVertexWriter(vdata, "vertex"), GeomVertexWriter(vdata, "normal"), GeomVertexWriter(vdata, "texcoord")
    for x, y, u, v in [(-1, -1, 0, 0), (1, -1, 1, 0), (1, 1, 1, 1), (-1, 1, 0, 1)]:
        pos.addData3(x * size, y * size, 0)
        nrm.addData3(0, 0, 1)
        uv.addData2(u * size / 2, v * size / 2)
    tris = GeomTriangles(Geom.UHStatic)
    tris.addVertices(0, 1, 2)
    tris.addVertices(0, 2, 3)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return node
```

### panda3d_showroom/main.py
```python
"""PBR showroom in Panda3D + simplepbr: metal/roughness spheres, real-time shadows, MSAA, HDR exposure.

Run:  python main.py                    full quality (PBR, 4096 shadow map, 8x MSAA, no FPS cap)
      python main.py --performance      fallback (1024 shadows, no MSAA, 60 FPS cap)
      python main.py --screenshot a.png render offscreen, save a picture, quit (used by tests)
pip install panda3d panda3d-simplepbr
"""
from __future__ import annotations

import argparse
import sys

from panda3d.core import loadPrcFileData

ap = argparse.ArgumentParser()
ap.add_argument("--performance", action="store_true")
ap.add_argument("--screenshot", default="")
opts, _ = ap.parse_known_args()
PERF = opts.performance

loadPrcFileData("", "window-title PBR Showroom\nwin-size 1280 720\nsync-video %s\n" % ("1" if PERF else "0"))
if opts.screenshot:
    loadPrcFileData("", "window-type offscreen\naudio-library-name null\n")
if not PERF:
    loadPrcFileData("", "framebuffer-multisample 1\nmultisamples 8\n")

import simplepbr  # noqa: E402
from direct.showbase.ShowBase import ShowBase  # noqa: E402
from panda3d.core import AmbientLight, ClockObject, DirectionalLight, Material, NodePath, PointLight, Vec4  # noqa: E402

from meshes import plane, uv_sphere  # noqa: E402


class Showroom(ShowBase):
    def __init__(self):
        super().__init__()
        self.disableMouse()
        simplepbr.init(msaa_samples=0 if PERF else 8, enable_shadows=True, exposure=0.6, max_lights=4, use_330=True)
        if PERF:
            ClockObject.getGlobalClock().setMode(ClockObject.MLimited)
            ClockObject.getGlobalClock().setFrameRate(60)
        self.setBackgroundColor(0.02, 0.025, 0.035, 1)

        floor = self.render.attachNewNode(plane(14))
        floor.setMaterial(self._mat((0.55, 0.55, 0.58, 1), metallic=0.0, roughness=0.35))

        # 5 x 3 spheres: metallic grows left->right, roughness grows front->back
        self.balls = NodePath("balls")
        self.balls.reparentTo(self.render)
        colors = [(0.95, 0.64, 0.54, 1), (0.91, 0.92, 0.92, 1), (0.2, 0.45, 0.9, 1)]
        for row in range(3):
            for col in range(5):
                ball = self.balls.attachNewNode(uv_sphere(0.8, 24 if PERF else 48, 48 if PERF else 96))
                ball.setPos((col - 2) * 2.0, row * 2.2 - 1.5, 0.8)
                ball.setMaterial(self._mat(colors[row], metallic=col / 4, roughness=0.08 + row * 0.35))

        sun = DirectionalLight("sun")
        sun.setColor(Vec4(4.0, 3.8, 3.4, 1))
        size = 1024 if PERF else 4096
        sun.setShadowCaster(True, size, size)
        lens = sun.getLens()
        lens.setFilmSize(22, 22)
        lens.setNearFar(1, 60)
        self.sun = self.render.attachNewNode(sun)
        self.sun.setPos(10, -12, 18)
        self.sun.lookAt(0, 0, 0)
        self.render.setLight(self.sun)

        rim = PointLight("rim")
        rim.setColor(Vec4(2.0, 3.0, 6.0, 1))
        self.rim = self.render.attachNewNode(rim)
        self.rim.setPos(-6, 8, 4)
        self.render.setLight(self.rim)

        amb = AmbientLight("amb")
        amb.setColor(Vec4(0.12, 0.13, 0.16, 1))
        self.render.setLight(self.render.attachNewNode(amb))

        self.camera.setPos(0, -15, 7)
        self.camera.lookAt(0, 0.5, 0.5)
        self.taskMgr.add(self.spin, "spin")
        self.accept("escape", sys.exit)

    @staticmethod
    def _mat(color, metallic: float, roughness: float) -> Material:
        m = Material()
        m.setBaseColor(color)
        m.setMetallic(metallic)
        m.setRoughness(roughness)
        return m

    def spin(self, task):
        self.balls.setH(task.time * 10)
        return task.cont


app = Showroom()
if opts.screenshot:
    for _ in range(4):
        app.taskMgr.step()   # runs simplepbr's per-frame task too (renderFrame alone would not)
    app.win.saveScreenshot(opts.screenshot)
    print("saved", opts.screenshot)
    sys.exit(0)
app.run()
```
