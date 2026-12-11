<!-- keywords: three.js, threejs, webgl, 3d website, 3d web app, browser 3d, scene, camera, renderer, meshstandardmaterial, meshphysicalmaterial, pbr, shadows, pcfsoftshadowmap, orbitcontrols, gltfloader, roomenvironment, pmrem, effectcomposer, unrealbloompass, gtaopass, ssaopass, outputpass, aces, importmap, cdn, vite, electron 3d -->
# three.js: 3D on the web (and in Electron or a Flask page)

No install: an importmap pointing at a CDN (unpkg/jsdelivr). Offline/bundled: `npm install three` and import from node_modules (or Vite). Free, MIT.

## Full-quality setup
```js
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; // reflections for PBR
scene.environmentIntensity = 0.5;
const sun = new THREE.DirectionalLight(0xfff1dd, 3); sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096);
mesh.castShadow = mesh.receiveShadow = true;
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new GTAOPass(scene, camera, innerWidth, innerHeight));        // ambient occlusion
composer.addPass(new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.35, 0.4, 0.92)); // bloom
composer.addPass(new OutputPass());                                              // tone mapping + sRGB
renderer.setAnimationLoop(() => { controls.update(); composer.render(); });      // display rate, no extra cap
```
- Materials: MeshStandardMaterial (metalness/roughness, maps: map, normalMap, roughnessMap, aoMap), MeshPhysicalMaterial (clearcoat, transmission for glass, iridescence, sheen).
- Models: `new GLTFLoader().load('model.glb', g => scene.add(g.scene))` (export .glb from Blender). Serve over http (python -m http.server) - file:// blocks loading.
- Controls: OrbitControls (viewer), PointerLockControls (first person).
- Resize: update camera.aspect, renderer.setSize and composer.setSize.
- Performance mode (`?performance=1`): pixel ratio 1, PCFShadowMap 1024, no composer passes except OutputPass, fewer segments, no transmission.
- Screenshot check: preserveDrawingBuffer true + `window.__frames++` in the loop; a headless browser waits for __frames >= 20 and captures (Ped Bot's Project Builder does this for web 3D projects).
- Escaping: inside Python strings that write HTML, close tags as "</script>" (never write a backslash before the slash).
