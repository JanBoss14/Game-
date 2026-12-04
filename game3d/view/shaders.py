"""Shadery GLSL: oświetlenie świata (latarka, żarówki, księżyc, świece, mgła), Widmo, postproces retro."""
from ursina import Shader, Vec2

MAX_LIGHTS = 10

WORLD_VERT = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
uniform mat3 p3d_NormalMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec2 p3d_MultiTexCoord0;
in vec4 p3d_Color;
out vec2 uv;
out vec3 wpos;
out vec3 wnorm;
out vec4 vcol;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
    wpos = (p3d_ModelMatrix * p3d_Vertex).xyz;
    wnorm = normalize(mat3(p3d_ModelMatrix) * p3d_Normal);
    vcol = p3d_Color;
}
"""

WORLD_FRAG = """
#version 150
#define MAX_LIGHTS %d
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform vec3 u_ambient;
uniform vec3 u_flash_pos;
uniform vec3 u_flash_dir;
uniform vec4 u_flash;       // natężenie, cos zewn., cos wewn., zasięg
uniform vec4 u_lights[MAX_LIGHTS];   // xyz pozycja, w promień
uniform vec4 u_lcolor[MAX_LIGHTS];   // rgb kolor * natężenie
uniform int u_nlights;
uniform vec4 u_fog;          // rgb, gęstość
uniform vec3 u_emit;
uniform float u_highlight;
uniform float u_time;
uniform float u_alpha_cut;
in vec2 uv;
in vec3 wpos;
in vec3 wnorm;
in vec4 vcol;
out vec4 color;

void main() {
    vec4 tex = texture(p3d_Texture0, uv) * p3d_ColorScale * vcol;
    if (tex.a < u_alpha_cut) discard;
    vec3 n = normalize(wnorm);
    if (!gl_FrontFacing) n = -n;
    vec3 light = u_ambient * (0.75 + 0.25 * max(n.y, 0.0));

    // latarka: stożek z gorącym środkiem i słabszym pierścieniem
    vec3 L = u_flash_pos - wpos;
    float d = length(L);
    vec3 l = L / max(d, 1e-4);
    float c = dot(-l, normalize(u_flash_dir));
    float cone = smoothstep(u_flash.y, u_flash.z, c);
    float hot = smoothstep(u_flash.z, 1.0, c);
    float spill = smoothstep(u_flash.y - 0.12, u_flash.y, c);
    float ring = 0.95 + 0.05 * sin(clamp((c - u_flash.y) / (1.0 - u_flash.y), 0.0, 1.0) * 7.0);
    float att = 1.0 / (1.0 + d * d / (u_flash.w * u_flash.w) * 3.0);
    float lam = max(dot(n, l), 0.0) * 0.8 + 0.2;
    light += vec3(1.0, 0.94, 0.82) * u_flash.x * (spill * 0.12 + cone * ring * 0.75 + hot * 0.45) * att * lam * 2.2;

    for (int i = 0; i < MAX_LIGHTS; i++) {
        if (i >= u_nlights) break;
        vec3 P = u_lights[i].xyz - wpos;
        float pd = length(P);
        float r = u_lights[i].w;
        float fall = clamp(1.0 - pd / r, 0.0, 1.0);
        fall *= fall;
        float pl = max(dot(n, P / max(pd, 1e-4)), 0.0) * 0.8 + 0.2;
        light += u_lcolor[i].rgb * fall * pl;
    }

    vec3 col = tex.rgb * light + u_emit * tex.rgb + u_highlight * vec3(0.10, 0.09, 0.07);
    float cam_d = length(u_flash_pos - wpos);
    float fog = 1.0 - exp(-cam_d * u_fog.w);
    col = mix(col, u_fog.rgb, clamp(fog, 0.0, 1.0));
    color = vec4(col, tex.a);
}
""" % MAX_LIGHTS

UNLIT_FRAG = """
#version 150
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform float u_alpha_cut;
in vec2 uv;
in vec4 vcol;
out vec4 color;
void main() {
    vec4 t = texture(p3d_Texture0, uv) * p3d_ColorScale * vcol;
    if (t.a < u_alpha_cut) discard;
    color = t;
}
"""

ENTITY_FRAG = """
#version 150
uniform sampler2D p3d_Texture0;
uniform vec4 u_frame;     // u0, u1 klatki w atlasie
uniform float u_alpha;
uniform float u_dissolve;
uniform float u_dark;     // 1 = sylwetka (zerknięcie w świetle), 0 = blada poświata
uniform float u_time;
in vec2 uv;
out vec4 color;
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
    vec2 st = vec2(mix(u_frame.x, u_frame.y, uv.x), uv.y);
    vec4 t = texture(p3d_Texture0, st);
    if (t.a < 0.5) discard;
    vec2 cell = floor(vec2(uv.x * 40.0, uv.y * 64.0));
    float h = hash(cell + floor(u_time * 9.0) * 0.0);
    if (h < u_dissolve) discard;
    float scan = 0.85 + 0.15 * sin(uv.y * 120.0 + u_time * 7.0);
    float jitter = step(0.985, hash(vec2(floor(u_time * 24.0), cell.y)));
    vec3 pale = t.rgb * vec3(0.78, 0.86, 0.95) * 1.15 * scan + vec3(0.04, 0.06, 0.09);
    vec3 col = mix(pale, t.rgb * 0.05, u_dark);
    float a = u_alpha * (1.0 - jitter * 0.7);
    if (hash(cell * 1.7 + floor(u_time * 30.0)) > a + 0.08) discard;
    color = vec4(col, 1.0);
}
"""

GLOW_FRAG = """
#version 150
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
in vec2 uv;
out vec4 color;
void main() {
    vec4 t = texture(p3d_Texture0, uv);
    color = vec4(p3d_ColorScale.rgb * t.a * p3d_ColorScale.a, 0.0);
}
"""

POST_FRAG = """
#version 150
uniform sampler2D tex;
uniform vec2 window_size;
uniform vec2 u_pixels;
uniform float u_time;
uniform float u_fade;
uniform float u_flash;
uniform float u_fear;
uniform float u_red;
uniform float u_vignette;
uniform float u_glitch;
in vec2 uv;
out vec4 color;
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
const float bayer[16] = float[16](0., 8., 2., 10., 12., 4., 14., 6., 3., 11., 1., 9., 15., 7., 13., 5.);
void main() {
    vec2 px = floor(uv * u_pixels);
    vec2 q = (px + 0.5) / u_pixels;
    // zakłócenia: przesunięte pasy obrazu, gdy Widmo jest blisko
    float band = floor(q.y * 34.0 + floor(u_time * 18.0) * 3.0);
    float g = step(1.0 - u_glitch * 0.35, hash(vec2(band, floor(u_time * 20.0))));
    q.x += g * (hash(vec2(band, 3.1)) - 0.5) * 0.06 * u_glitch;
    float ca = (0.0015 + u_fear * 0.006 + g * 0.01);
    vec3 c;
    c.r = texture(tex, q + vec2(ca, 0.0)).r;
    c.g = texture(tex, q).g;
    c.b = texture(tex, q - vec2(ca, 0.0)).b;
    // posteryzacja z ditheringiem Bayera
    int bi = int(mod(px.x, 4.0)) + int(mod(px.y, 4.0)) * 4;
    float th = (bayer[bi] / 16.0 - 0.5) / 56.0;
    c = floor((c + th) * 56.0 + 0.5) / 56.0;
    // ziarno
    float grain = hash(px + fract(u_time * 13.7) * 91.0) - 0.5;
    c += grain * (0.035 + u_fear * 0.05);
    // strach: odbarwienie
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    c = mix(c, vec3(lum), u_fear * 0.55);
    // winieta
    vec2 v = uv - 0.5;
    float vig = 1.0 - dot(v, v) * (1.15 + u_vignette * 1.8);
    c *= clamp(vig, 0.0, 1.0);
    c = mix(c, vec3(lum * 0.9, lum * 0.1, lum * 0.08) + vec3(0.18, 0.0, 0.0), u_red);
    c = mix(c, vec3(1.0, 0.97, 0.9), u_flash);
    c *= 1.0 - u_fade;
    color = vec4(c, 1.0);
}
"""

POST_VERT = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
}
"""

world_shader = Shader(language=Shader.GLSL, vertex=WORLD_VERT, fragment=WORLD_FRAG,
                      default_input={"u_emit": (0, 0, 0), "u_highlight": 0.0, "u_alpha_cut": 0.5})
unlit_shader = Shader(language=Shader.GLSL, vertex=WORLD_VERT, fragment=UNLIT_FRAG,
                      default_input={"u_alpha_cut": 0.02})
entity_shader = Shader(language=Shader.GLSL, vertex=WORLD_VERT, fragment=ENTITY_FRAG,
                       default_input={"u_frame": (0, 1, 0, 0), "u_alpha": 1.0, "u_dissolve": 0.0, "u_dark": 0.0,
                                      "u_time": 0.0})
glow_shader = Shader(language=Shader.GLSL, vertex=WORLD_VERT, fragment=GLOW_FRAG)
post_shader = Shader(language=Shader.GLSL, vertex=POST_VERT, fragment=POST_FRAG,
                     default_input={"u_pixels": Vec2(480, 270), "u_time": 0.0, "u_fade": 0.0, "u_flash": 0.0,
                                    "u_fear": 0.0, "u_red": 0.0, "u_vignette": 0.0, "u_glitch": 0.0})
