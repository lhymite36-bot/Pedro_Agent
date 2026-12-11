<!-- keywords: example, worked example, three.js, threejs, webgl, 3d web page, pbr, physical material, glass, transmission, clearcoat, shadows, gtao, bloom, roomenvironment, orbitcontrols, screenshot, headless browser -->
# Worked example: three.js "Crystal Garden" (full quality web 3D, tested in headless Chrome)

Gold, glass (transmission), car paint (clearcoat), glowing emissive shapes and an iridescent torus knot, image-based lighting from RoomEnvironment, 4096 soft shadows, GTAO + UnrealBloom + OutputPass, ACES. ?performance=1 is the fallback. Serve the folder with python -m http.server and open http://127.0.0.1:8000/. Tested: a headless browser waited for 20 frames (window.__frames) and saved a screenshot. Lesson: too much environment light + bloom washes everything out; environmentIntensity 0.5, exposure 0.8, bloom 0.35 looked right.

### threejs_scene/index.html
```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Crystal Garden (three.js, full quality)</title>
<style>
  html, body { margin: 0; height: 100%; background: #0b0d12; overflow: hidden; font-family: system-ui, sans-serif; }
  #hud { position: fixed; left: 12px; top: 10px; color: #dfe6f3; font-size: 14px; text-shadow: 0 1px 2px #000; }
  #hud a { color: #8fc1ff; }
</style>
<!-- three.js from a CDN. For offline use: npm install three, then point these at node_modules/three/... -->
<script type="importmap">
{ "imports": {
  "three": "https://unpkg.com/three@0.170.0/build/three.module.js",
  "three/addons/": "https://unpkg.com/three@0.170.0/examples/jsm/"
} }
</script>
</head>
<body>
<div id="hud">Drag to orbit, scroll to zoom. <span id="mode"></span> <span id="fps"></span></div>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

// Full quality by default. ?performance=1 is the fallback for slow PCs.
const PERF = new URLSearchParams(location.search).has('performance');
document.getElementById('mode').textContent = PERF ? '(performance mode)' : '(full quality: PBR, soft shadows, GTAO, bloom)';

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(PERF ? 1 : Math.min(window.devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.8;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = PERF ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b0d12);
scene.fog = new THREE.Fog(0x0b0d12, 18, 45);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.5;   // image-based lighting for PBR reflections

const camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.1, 200);
camera.position.set(7, 5, 10);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 1, 0);
controls.enableDamping = true;

const sun = new THREE.DirectionalLight(0xfff1dd, 3.0);
sun.position.set(6, 10, 4);
sun.castShadow = true;
sun.shadow.mapSize.set(PERF ? 1024 : 4096, PERF ? 1024 : 4096);
sun.shadow.camera.left = sun.shadow.camera.bottom = -10;
sun.shadow.camera.right = sun.shadow.camera.top = 10;
sun.shadow.bias = -0.0002;
sun.shadow.radius = 4;
scene.add(sun);

const floor = new THREE.Mesh(new THREE.CircleGeometry(16, 128),
  new THREE.MeshStandardMaterial({ color: 0x2a2f3a, roughness: 0.55, metalness: 0.1 }));
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);

const seg = PERF ? 1 : 3;
const items = [];
const shapes = [new THREE.IcosahedronGeometry(0.8, seg), new THREE.TorusKnotGeometry(0.55, 0.2, PERF ? 96 : 256, PERF ? 12 : 32),
                new THREE.SphereGeometry(0.8, PERF ? 32 : 96, PERF ? 16 : 64), new THREE.DodecahedronGeometry(0.8, 0)];
const mats = [
  new THREE.MeshPhysicalMaterial({ color: 0xffd27a, metalness: 1, roughness: 0.18 }),                         // gold
  new THREE.MeshPhysicalMaterial({ color: 0x9ad7ff, metalness: 0, roughness: 0.05, transmission: PERF ? 0 : 1, thickness: 0.8, ior: 1.5 }), // glass
  new THREE.MeshPhysicalMaterial({ color: 0xc0303a, metalness: 0, roughness: 0.3, clearcoat: 1, clearcoatRoughness: 0.05 }), // car paint
  new THREE.MeshStandardMaterial({ color: 0x222222, emissive: 0x55ccff, emissiveIntensity: 2.5, roughness: 0.4 }),           // glowing
];
for (let i = 0; i < 12; i++) {
  const a = i / 12 * Math.PI * 2;
  const m = new THREE.Mesh(shapes[i % 4], mats[i % 4]);
  m.position.set(Math.cos(a) * 5, 1.1, Math.sin(a) * 5);
  m.castShadow = m.receiveShadow = true;
  scene.add(m); items.push(m);
}
const core = new THREE.Mesh(new THREE.TorusKnotGeometry(1.1, 0.35, PERF ? 128 : 400, PERF ? 16 : 48),
  new THREE.MeshPhysicalMaterial({ color: 0xffffff, metalness: 1, roughness: 0.08, iridescence: 1 }));
core.position.y = 2; core.castShadow = true; scene.add(core);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
if (!PERF) {
  const gtao = new GTAOPass(scene, camera, innerWidth, innerHeight);
  gtao.output = GTAOPass.OUTPUT.Default;
  composer.addPass(gtao);
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.35, 0.4, 0.92));
}
composer.addPass(new OutputPass());

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight); composer.setSize(innerWidth, innerHeight);
});

const clock = new THREE.Clock();
let frames = 0, last = performance.now();
renderer.setAnimationLoop(() => {      // runs at the display rate (no extra cap)
  const t = clock.getElapsedTime();
  items.forEach((m, i) => { m.rotation.y = t * 0.6 + i; m.position.y = 1.1 + Math.sin(t * 1.5 + i) * 0.15; });
  core.rotation.y = t * 0.3;
  controls.update();
  composer.render();
  frames++;
  if (performance.now() - last > 1000) { document.getElementById('fps').textContent = frames + ' FPS'; frames = 0; last = performance.now(); }
  window.__frames = (window.__frames || 0) + 1;   // tests wait for this before taking a screenshot
});
</script>
</body>
</html>
```
