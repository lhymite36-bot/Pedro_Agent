<!-- keywords: example, worked example, moderngl, pygame, opengl, glsl, pbr shader, cook-torrance, shadow map, pcf, hdr, bloom, aces, msaa, headless, standalone context, screenshot, renderer -->
# Worked example: ModernGL renderer with PBR, shadows, HDR bloom (tested headless)

A pygame window (main.py) or a headless standalone context (render_png) drives one Renderer: shadow pass (4096 depth texture, 5x5 PCF), Cook-Torrance PBR into an HDR float buffer with 4x MSAA, bloom (bright pass + 3 blur rounds at half size), ACES tone mapping. Bugs found by looking at the screenshot: spheres were inside out (triangle winding vs back-face culling) and shadows repeated outside the shadow map (now ignored outside 0..1). Unused vertex attributes must be skipped ("3f 12x").

pip install pygame moderngl numpy pillow

### moderngl_pbr/mathutil.py
```python
"""Tiny 4x4 matrix helpers (row-major numpy; send .T to OpenGL)."""
from __future__ import annotations

import math

import numpy as np


def perspective(fov_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
    f = 1.0 / math.tan(math.radians(fov_deg) / 2)
    m = np.zeros((4, 4), "f4")
    m[0, 0], m[1, 1] = f / aspect, f
    m[2, 2], m[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def ortho(size: float, near: float, far: float) -> np.ndarray:
    m = np.eye(4, dtype="f4")
    m[0, 0] = m[1, 1] = 1 / size
    m[2, 2], m[2, 3] = -2 / (far - near), -(far + near) / (far - near)
    return m


def look_at(eye, target, up=(0, 1, 0)) -> np.ndarray:
    eye, target, up = (np.array(v, "f4") for v in (eye, target, up))
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4, dtype="f4")
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def translate(x: float, y: float, z: float) -> np.ndarray:
    m = np.eye(4, dtype="f4")
    m[:3, 3] = (x, y, z)
    return m


def rotate_y(deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    m = np.eye(4, dtype="f4")
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


def sphere(rings: int = 64, segments: int = 128) -> np.ndarray:
    """Interleaved position+normal triangles of a unit sphere (about 16k triangles by default)."""
    phi = np.linspace(0, math.pi, rings + 1)
    th = np.linspace(0, 2 * math.pi, segments + 1)
    p, t = np.meshgrid(phi, th, indexing="ij")
    pts = np.stack([np.sin(p) * np.cos(t), np.cos(p), np.sin(p) * np.sin(t)], -1).astype("f4")
    a, b, c, d = pts[:-1, :-1], pts[1:, :-1], pts[1:, 1:], pts[:-1, 1:]
    tri = np.stack([a, c, b, a, d, c], 2).reshape(-1, 3)
    return np.concatenate([tri, tri], 1).astype("f4")   # normal == position on a unit sphere


def plane(size: float = 20.0) -> np.ndarray:
    v = [(-size, 0, -size), (size, 0, size), (size, 0, -size), (-size, 0, -size), (-size, 0, size), (size, 0, size)]
    return np.array([(*p, 0, 1, 0) for p in v], "f4")
```

### moderngl_pbr/renderer.py
```python
"""Full-quality ModernGL renderer: Cook-Torrance PBR, PCF shadow map, HDR + bloom, ACES tone mapping, 4x MSAA.

Works with any moderngl context: a pygame window (main.py) or a headless standalone context (screenshots/tests).
performance=True: 1024 shadow map, no bloom, no MSAA, fewer triangles.
"""
from __future__ import annotations

import moderngl
import numpy as np

import mathutil as M

SHADOW_VS = """#version 330
uniform mat4 light_mvp; uniform mat4 model;
in vec3 in_pos; in vec3 in_norm;
void main() { gl_Position = light_mvp * model * vec4(in_pos, 1.0); }"""
SHADOW_FS = """#version 330
void main() {}"""

PBR_VS = """#version 330
uniform mat4 mvp; uniform mat4 model; uniform mat4 light_mvp;
in vec3 in_pos; in vec3 in_norm;
out vec3 v_world; out vec3 v_norm; out vec4 v_light;
void main() {
    vec4 w = model * vec4(in_pos, 1.0);
    v_world = w.xyz; v_norm = mat3(model) * in_norm; v_light = light_mvp * w;
    gl_Position = mvp * vec4(in_pos, 1.0);
}"""
PBR_FS = """#version 330
uniform vec3 albedo; uniform float metallic; uniform float roughness;
uniform vec3 cam_pos; uniform vec3 sun_dir; uniform vec3 sun_color; uniform sampler2DShadow shadow_map;
in vec3 v_world; in vec3 v_norm; in vec4 v_light;
out vec4 frag;
const float PI = 3.14159265;
float D_GGX(float nh, float a) { float a2 = a*a*a*a; float d = nh*nh*(a2-1.0)+1.0; return a2/(PI*d*d); }
float G_Smith(float nv, float nl, float r) { float k = (r+1.0)*(r+1.0)/8.0; return nv/(nv*(1.0-k)+k) * nl/(nl*(1.0-k)+k); }
vec3 F_Schlick(float c, vec3 f0) { return f0 + (1.0-f0)*pow(1.0-c, 5.0); }
float shadow() {
    vec3 p = v_light.xyz / v_light.w * 0.5 + 0.5;
    if (p.z > 1.0 || any(lessThan(p.xy, vec2(0.0))) || any(greaterThan(p.xy, vec2(1.0)))) return 1.0;
    vec2 texel = 1.0 / vec2(textureSize(shadow_map, 0)); float s = 0.0;
    for (int x = -2; x <= 2; x++) for (int y = -2; y <= 2; y++)
        s += texture(shadow_map, vec3(p.xy + vec2(x, y) * texel, p.z - 0.0015));
    return s / 25.0;   // 5x5 PCF soft shadows
}
void main() {
    vec3 n = normalize(v_norm); vec3 v = normalize(cam_pos - v_world); vec3 l = normalize(-sun_dir); vec3 h = normalize(v + l);
    float nl = max(dot(n, l), 0.0), nv = max(dot(n, v), 1e-4), nh = max(dot(n, h), 0.0);
    vec3 f0 = mix(vec3(0.04), albedo, metallic);
    vec3 F = F_Schlick(max(dot(h, v), 0.0), f0);
    vec3 spec = D_GGX(nh, roughness) * G_Smith(nv, nl, roughness) * F / (4.0 * nv * max(nl, 1e-4) + 1e-4);
    vec3 diff = (1.0 - F) * (1.0 - metallic) * albedo / PI;
    vec3 direct = (diff + spec) * sun_color * nl * shadow();
    vec3 sky = mix(vec3(0.05, 0.04, 0.035), vec3(0.25, 0.35, 0.55), n.y * 0.5 + 0.5);   // hemisphere ambient
    vec3 ambient = sky * mix(albedo * (1.0 - metallic), f0, F_Schlick(nv, f0)) ;
    frag = vec4(direct + ambient, 1.0);
}"""

QUAD_VS = """#version 330
in vec2 in_pos; out vec2 uv;
void main() { uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }"""
BRIGHT_FS = """#version 330
uniform sampler2D tex; in vec2 uv; out vec4 frag;
void main() { vec3 c = texture(tex, uv).rgb; float b = max(max(c.r, c.g), c.b); frag = vec4(c * smoothstep(1.0, 2.0, b), 1.0); }"""
BLUR_FS = """#version 330
uniform sampler2D tex; uniform vec2 dir; in vec2 uv; out vec4 frag;
const float w[5] = float[](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
void main() {
    vec2 o = dir / vec2(textureSize(tex, 0)); vec3 c = texture(tex, uv).rgb * w[0];
    for (int i = 1; i < 5; i++) { c += texture(tex, uv + o * float(i) * 1.5).rgb * w[i]; c += texture(tex, uv - o * float(i) * 1.5).rgb * w[i]; }
    frag = vec4(c, 1.0);
}"""
FINAL_FS = """#version 330
uniform sampler2D hdr; uniform sampler2D bloom; uniform float bloom_strength; uniform float exposure;
in vec2 uv; out vec4 frag;
vec3 aces(vec3 x) { return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14), 0.0, 1.0); }
void main() {
    vec3 c = texture(hdr, uv).rgb + texture(bloom, uv).rgb * bloom_strength;
    frag = vec4(pow(aces(c * exposure), vec3(1.0/2.2)), 1.0);
}"""


class Renderer:
    def __init__(self, ctx: moderngl.Context, size=(1280, 720), performance: bool = False):
        self.ctx, self.size, self.perf = ctx, size, performance
        w, h = size
        self.shadow_size = 1024 if performance else 4096
        samples = 0 if performance else min(4, ctx.max_samples)
        self.shadow_prog = ctx.program(vertex_shader=SHADOW_VS, fragment_shader=SHADOW_FS)
        self.pbr = ctx.program(vertex_shader=PBR_VS, fragment_shader=PBR_FS)
        self.bright = ctx.program(vertex_shader=QUAD_VS, fragment_shader=BRIGHT_FS)
        self.blur = ctx.program(vertex_shader=QUAD_VS, fragment_shader=BLUR_FS)
        self.final = ctx.program(vertex_shader=QUAD_VS, fragment_shader=FINAL_FS)

        quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1], "f4"))
        self.quads = {p: ctx.vertex_array(p, [(quad, "2f", "in_pos")]) for p in (self.bright, self.blur, self.final)}
        detail = (24, 48) if performance else (64, 128)
        self.meshes = {}
        for name, data in (("sphere", M.sphere(*detail)), ("plane", M.plane(30))):
            buf = ctx.buffer(data)
            self.meshes[name] = (ctx.vertex_array(self.pbr, [(buf, "3f 3f", "in_pos", "in_norm")]),
                                 ctx.vertex_array(self.shadow_prog, [(buf, "3f 12x", "in_pos")]))

        self.shadow_tex = ctx.depth_texture((self.shadow_size,) * 2)
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)

        self.hdr_tex = ctx.texture((w, h), 4, dtype="f2")
        self.hdr_fbo = ctx.framebuffer(self.hdr_tex, ctx.depth_renderbuffer((w, h)))
        self.msaa_fbo = (ctx.framebuffer(ctx.renderbuffer((w, h), 4, samples=samples, dtype="f2"),
                                         ctx.depth_renderbuffer((w, h), samples=samples)) if samples else None)
        hw, hh = w // 2, h // 2
        self.bloom_tex = [ctx.texture((hw, hh), 4, dtype="f2") for _ in range(2)]
        for t in self.bloom_tex + [self.hdr_tex]:
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
        self.bloom_fbo = [ctx.framebuffer(t) for t in self.bloom_tex]

        # scene: 3 rows x 6 spheres, metallic left->right, roughness front->back
        self.objects = [("plane", np.eye(4, dtype="f4"), (0.5, 0.5, 0.52), 0.0, 0.45)]
        colors = [(0.95, 0.64, 0.54), (0.97, 0.96, 0.91), (0.1, 0.35, 0.95)]
        for row in range(3):
            for col in range(6):
                model = M.translate((col - 2.5) * 2.3, 1.0, (row - 1) * 2.6)
                self.objects.append(("sphere", model, colors[row], col / 5, 0.1 + row * 0.35))
        self.sun_dir = np.array([-0.5, -1.0, -0.35], "f4")
        self.sun_dir /= np.linalg.norm(self.sun_dir)

    def render(self, t: float, target: moderngl.Framebuffer) -> None:
        ctx, (w, h) = self.ctx, self.size
        spin = M.rotate_y(t * 15)
        light_view = M.look_at(-self.sun_dir * 25, (0, 0, 0), (0, 1, 0))
        light_mvp = M.ortho(18, 1, 60) @ light_view
        eye = np.array([0, 7, 16], "f4")
        view_proj = M.perspective(40, w / h, 0.1, 100) @ M.look_at(eye, (0, 0.8, 0))
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)

        self.shadow_fbo.use()
        ctx.viewport = (0, 0, self.shadow_size, self.shadow_size)
        self.shadow_fbo.clear(depth=1.0)
        self.shadow_prog["light_mvp"].write(light_mvp.T.copy())
        ctx.disable(moderngl.CULL_FACE)
        for name, model, *_ in self.objects:
            self.shadow_prog["model"].write((spin @ model).T.copy())
            self.meshes[name][1].render()
        ctx.enable(moderngl.CULL_FACE)

        scene_fbo = self.msaa_fbo or self.hdr_fbo
        scene_fbo.use()
        ctx.viewport = (0, 0, w, h)
        scene_fbo.clear(0.02, 0.025, 0.04, 1.0, depth=1.0)
        self.shadow_tex.use(0)
        p = self.pbr
        p["shadow_map"] = 0
        p["light_mvp"].write(light_mvp.T.copy())
        p["cam_pos"] = tuple(eye)
        p["sun_dir"] = tuple(self.sun_dir)
        p["sun_color"] = (3.4, 3.2, 2.9)
        for name, model, col, metal, rough in self.objects:
            m = spin @ model
            p["model"].write(m.T.copy())
            p["mvp"].write((view_proj @ m).T.copy())
            p["albedo"], p["metallic"], p["roughness"] = col, metal, rough
            self.meshes[name][0].render()
        if self.msaa_fbo:
            ctx.copy_framebuffer(self.hdr_fbo, self.msaa_fbo)   # resolve MSAA

        ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        if not self.perf:
            hw, hh = w // 2, h // 2
            ctx.viewport = (0, 0, hw, hh)
            self.bloom_fbo[0].use()
            self.hdr_tex.use(0)
            self.bright["tex"] = 0
            self.quads[self.bright].render()
            for _ in range(3):
                for src, dst, d in ((0, 1, (1, 0)), (1, 0, (0, 1))):
                    self.bloom_fbo[dst].use()
                    self.bloom_tex[src].use(0)
                    self.blur["tex"], self.blur["dir"] = 0, d
                    self.quads[self.blur].render()
        target.use()
        ctx.viewport = (0, 0, w, h)
        self.hdr_tex.use(0)
        self.bloom_tex[0].use(1)
        f = self.final
        f["hdr"], f["bloom"] = 0, 1
        f["bloom_strength"] = 0.0 if self.perf else 0.8
        f["exposure"] = 1.0
        self.quads[self.final].render()


def render_png(path: str, size=(1280, 720), performance: bool = False, t: float = 0.5) -> str:
    """Headless render to a PNG (EGL on Linux, hidden window on Windows). Used by --screenshot and the tests."""
    from PIL import Image

    try:
        ctx = moderngl.create_standalone_context(require=330, backend="egl")
    except Exception:
        ctx = moderngl.create_standalone_context(require=330)
    r = Renderer(ctx, size, performance)
    out = ctx.framebuffer(ctx.renderbuffer(size, 4))
    r.render(t, out)
    Image.frombytes("RGBA", size, out.read(components=4)).transpose(Image.FLIP_TOP_BOTTOM).convert("RGB").save(path)
    return path
```

### moderngl_pbr/main.py
```python
"""PBR sphere gallery: pygame window + ModernGL (full quality by default).

python main.py                 full quality, uncapped FPS (vsync off)
python main.py --performance   fallback: no bloom/MSAA, 1024 shadows, 60 FPS cap
python main.py --screenshot shot.png   headless render to a PNG and quit
pip install pygame moderngl numpy pillow
"""
from __future__ import annotations

import argparse
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--performance", action="store_true")
ap.add_argument("--screenshot", default="")
opts, _ = ap.parse_known_args()

if opts.screenshot:
    from renderer import render_png

    print("saved", render_png(opts.screenshot, performance=opts.performance))
    sys.exit(0)

import moderngl  # noqa: E402
import pygame  # noqa: E402

from renderer import Renderer  # noqa: E402

SIZE = (1280, 720)
pygame.init()
pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
pygame.display.set_mode(SIZE, pygame.OPENGL | pygame.DOUBLEBUF, vsync=1 if opts.performance else 0)
pygame.display.set_caption("PBR gallery")
ctx = moderngl.create_context()
renderer = Renderer(ctx, SIZE, opts.performance)
clock = pygame.time.Clock()
t = 0.0
while True:
    for e in pygame.event.get():
        if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
            pygame.quit()
            sys.exit()
    dt = clock.tick(60 if opts.performance else 0) / 1000   # 0 = no cap
    t += dt
    renderer.render(t, ctx.screen)
    pygame.display.set_caption(f"PBR gallery - {clock.get_fps():.0f} FPS")
    pygame.display.flip()
```
