<!-- keywords: panda3d, showbase, simplepbr, pbr, gltf, glb, panda3d-gltf, material, metallic, roughness, shadow caster, directionallight, offscreen, headless render, taskmgr, task, loader, loadmodel, egg, bam, commonfilters, bloom, collision traverser -->
# Panda3D: full 3D engine (PBR with simplepbr)

pip install panda3d panda3d-simplepbr panda3d-gltf   (free; Windows wheels include everything)

## Skeleton
```python
from panda3d.core import loadPrcFileData
loadPrcFileData("", "win-size 1280 720\nsync-video 0\nframebuffer-multisample 1\nmultisamples 8")
import simplepbr
from direct.showbase.ShowBase import ShowBase
from panda3d.core import DirectionalLight, AmbientLight, Material, Vec4

class Game(ShowBase):
    def __init__(self):
        super().__init__()
        simplepbr.init(msaa_samples=8, enable_shadows=True, exposure=0.6, use_330=True)
        model = self.loader.loadModel("scene.glb")      # panda3d-gltf loads .glb/.gltf
        model.reparentTo(self.render)
        sun = DirectionalLight("sun"); sun.setColor(Vec4(4, 3.8, 3.4, 1))
        sun.setShadowCaster(True, 4096, 4096); sun.getLens().setFilmSize(22, 22); sun.getLens().setNearFar(1, 60)
        np = self.render.attachNewNode(sun); np.setPos(10, -12, 18); np.lookAt(0, 0, 0); self.render.setLight(np)
        self.taskMgr.add(self.update, "update")
    def update(self, task):
        dt = globalClock.getDt()
        return task.cont
Game().run()
```
- Panda3D is Z-up: x right, y forward, z up.
- Materials: `m = Material(); m.setBaseColor((r,g,b,1)); m.setMetallic(1); m.setRoughness(0.2); node.setMaterial(m)`.
- Input: `self.accept("space", self.jump)`, `self.accept("w", ...)`/"w-up"; mouse: `self.mouseWatcherNode.getMouse()`.
- Collisions: CollisionTraverser + CollisionHandlerPusher, or Bullet physics (`from panda3d.bullet import ...`, included).
- Procedural meshes: GeomVertexData + GeomTriangles (see example_3d_panda3d_pbr).
- Post effects: CommonFilters (bloom, cartoon ink, AO; Cg shaders). simplepbr has its own tone-mapping pass; add CommonFilters only after testing.

## Offscreen render / screenshot (tests)
`loadPrcFileData("", "window-type offscreen")` before ShowBase, then `for _ in range(4): app.taskMgr.step()` and `app.win.saveScreenshot("shot.png")`. Use taskMgr.step (not graphicsEngine.renderFrame) with simplepbr, or it fails with "Shader input camera_world_position is not present".

## Performance mode
msaa_samples=0, shadow 1024, sync-video 1, `ClockObject.getGlobalClock().setMode(ClockObject.MLimited); setFrameRate(60)`, fewer segments.
