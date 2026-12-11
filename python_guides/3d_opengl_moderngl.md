<!-- keywords: opengl, pyopengl, moderngl, glsl, shader, vertex shader, fragment shader, pygame opengl, vbo, vao, framebuffer, fbo, shadow map, pbr shader, cook-torrance, hdr, bloom, tone mapping, aces, msaa, standalone context, headless, egl, glreadpixels, matrix, perspective, look_at -->
# pygame + ModernGL (and PyOpenGL): your own 3D renderer

pip install pygame moderngl numpy pillow   (PyOpenGL: pip install PyOpenGL)

## ModernGL basics
- Window: `pygame.display.set_mode(size, pygame.OPENGL | pygame.DOUBLEBUF, vsync=0)` with GL 3.3 core attributes, then `ctx = moderngl.create_context()`; draw to `ctx.screen`; `pygame.display.flip()`.
- Headless (tests, screenshots): `ctx = moderngl.create_standalone_context(require=330)` (Linux: backend="egl"); `fbo = ctx.framebuffer(ctx.renderbuffer(size, 4))`; `Image.frombytes("RGBA", size, fbo.read(components=4)).transpose(Image.FLIP_TOP_BOTTOM)`.
- Program: `prog = ctx.program(vertex_shader=VS, fragment_shader=FS)`; uniforms `prog["albedo"] = (1, .5, .2)`; matrices `prog["mvp"].write(m.T.copy())` (numpy is row-major, GLSL wants column-major: send the transpose).
- Geometry: `vbo = ctx.buffer(np_array_f4)`; `vao = ctx.vertex_array(prog, [(vbo, "3f 3f", "in_pos", "in_norm")])`; `vao.render()`.
- Attributes the shader does not use are optimised away: skip them in the format ("3f 12x", "in_pos") or you get KeyError.
- State: `ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)`; counter-clockwise triangles face the camera.

## Full-quality pipeline (example_3d_moderngl_pbr has the tested code)
1. Shadow pass: depth texture 4096^2 from the sun's ortho camera (`ctx.depth_texture`, compare_func "<=", sampler2DShadow in GLSL), 5x5 PCF in the main shader, ignore samples outside the map.
2. Main pass into an HDR float buffer (dtype "f2"), 4x MSAA renderbuffer resolved with `ctx.copy_framebuffer`.
3. Cook-Torrance PBR: GGX distribution, Smith geometry, Schlick Fresnel, f0 = mix(0.04, albedo, metallic), hemisphere ambient.
4. Bloom: bright pass (smoothstep threshold) at half size, 3 rounds of separable Gaussian blur.
5. Final: hdr + bloom, ACES tone map, gamma 1/2.2.
Performance mode: 1024 shadows, no bloom/MSAA, fewer segments, vsync and a 60 FPS cap (`clock.tick(60)`; full quality uses `clock.tick(0)` = uncapped).

## PyOpenGL (old fixed-function style, quick demos)
```python
import pygame
from OpenGL.GL import *
from OpenGL.GLU import gluPerspective
pygame.init(); pygame.display.set_mode((800, 600), pygame.OPENGL | pygame.DOUBLEBUF)
gluPerspective(45, 800 / 600, 0.1, 50); glTranslatef(0, 0, -5); glEnable(GL_DEPTH_TEST)
glEnable(GL_LIGHTING); glEnable(GL_LIGHT0); glEnable(GL_COLOR_MATERIAL)
# each frame: glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT); glRotatef(1, 1, 1, 0); draw; pygame.display.flip()
# screenshot: data = glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE) -> Image.frombytes("RGB", (w, h), data).transpose(FLIP_TOP_BOTTOM)
```
Use ModernGL for anything good-looking (PBR, shadows, post effects); fixed-function GL has no per-pixel lighting.

## Math helpers
perspective(fov, aspect, near, far), look_at(eye, target, up), ortho(size, near, far), translate, rotate: see mathutil.py in the example (numpy only), or pip install pyrr / glm.
