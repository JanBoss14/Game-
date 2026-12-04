"""Tekstury 3D. Najpierw szukamy assets/textures3d/<nazwa>.png (można podmienić własną grafiką),
a gdy pliku nie ma, generujemy teksturę proceduralnie (numpy). Brak pliku nigdy nie kończy się wyjątkiem.

Ściany: 64 x 160 px na 1 m szerokości i całą wysokość ściany (dół obrazu = podłoga).
Podłogi i sufity: 64 x 64 px na 1 m.
"""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from game.engine.config import ASSETS_DIR

TEX_DIR = ASSETS_DIR / "textures3d"
SPRITES = ASSETS_DIR / "sprites"
UI = ASSETS_DIR / "ui"
FONT = ASSETS_DIR / "fonts" / "main.ttf"
WALL_H = 160


# --- szum -------------------------------------------------------------------------------------

def _rng(seed):
    return np.random.default_rng(seed)


def noise(w, h, scale, seed=0, wrap=True):
    """Gładki szum 0..1 (powiększone ziarno, bezszwowo zawijane)."""
    r = _rng(seed)
    gw, gh = max(2, int(w / scale)), max(2, int(h / scale))
    g = r.random((gh, gw)).astype(np.float32)
    if wrap:
        g = np.pad(g, ((0, 1), (0, 1)), mode="wrap")
    img = Image.fromarray((g * 255).astype(np.uint8), "L")
    big = img.resize((int((gw + 1) * w / gw), int((gh + 1) * h / gh)), Image.BICUBIC)
    a = np.asarray(big, dtype=np.float32)[:h, :w] / 255.0
    return a


def fbm(w, h, seed=0, octaves=4, base=32.0):
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        out += noise(w, h, max(1.0, base / (2 ** o)), seed + o * 17) * amp
        tot += amp
        amp *= 0.5
    return out / tot


def speckle(w, h, density, seed=0):
    return (_rng(seed).random((h, w)) < density).astype(np.float32)


def rgb(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def rgba(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def colorize(t, c0, c1):
    t = t[..., None]
    return np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t


def stains(w, h, seed, strength=0.35, scale=26.0):
    n = fbm(w, h, seed, 3, scale)
    s = np.clip((n - 0.58) * 4.0, 0, 1)
    return 1.0 - s * strength


def grime_vertical(h, w, top=0.12, bottom=0.25):
    y = np.linspace(0, 1, h)[:, None]
    g = 1.0 - top * np.clip((0.12 - y) / 0.12, 0, 1) - bottom * np.clip((y - 0.8) / 0.2, 0, 1) ** 1.5
    return np.repeat(g, w, axis=1)


def skirting(a, px=6, color=(70, 48, 32)):
    h = a.shape[0]
    a[h - px:, :] = color
    a[h - px, :] = np.array(color) * 1.35
    return a


# --- ściany -----------------------------------------------------------------------------------

def wall_flat():
    w, h = 64, WALL_H
    base = colorize(fbm(w, h, 1, 3, 24), (150, 136, 108), (178, 164, 132))
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    stripe = ((x % 16) < 2).astype(np.float32) * 0.1
    dots = (((x + (y // 12 % 2) * 8) % 16 == 8) & (y % 12 == 6)).astype(np.float32)
    damask = (((x - 8) % 16) ** 2 / 9 + ((y % 24) - 12) ** 2 / 30 < 1.0).astype(np.float32) * 0.06
    a = base * (1 - stripe)[..., None] * (1 - damask)[..., None]
    a = a * (1 - dots * 0.12)[..., None]
    a *= stains(w, h, 3, 0.3)[..., None]
    a *= grime_vertical(h, w)[..., None]
    peel = np.clip((fbm(w, h, 9, 3, 16) - 0.74) * 8, 0, 1)
    a = a * (1 - peel[..., None]) + np.array([190, 186, 176]) * peel[..., None]
    return rgb(skirting(a))


def wall_kitchen():
    w, h = 64, WALL_H
    a = colorize(fbm(w, h, 11, 3, 20), (150, 160, 140), (170, 178, 158))
    tiles_top = int(h * (1 - 1.45 / 2.6))
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    tile = colorize(fbm(w, h, 12, 2, 8), (196, 192, 170), (214, 210, 190))
    grout = ((x % 8 == 0) | (y % 8 == 0)).astype(np.float32)
    tile = tile * (1 - grout * 0.28)[..., None]
    var = _rng(13).random((h // 8 + 1, w // 8 + 1))[(y // 8), (x // 8)]
    tile *= (0.94 + var * 0.08)[..., None]
    mask = (y >= tiles_top)[..., None] * np.ones((1, w, 1))
    a = a * (1 - mask) + tile * mask
    a[tiles_top:tiles_top + 2, :] = (120, 120, 104)
    a *= stains(w, h, 14, 0.25)[..., None]
    a *= grime_vertical(h, w)[..., None]
    return rgb(a)


def wall_stair():
    w, h = 64, WALL_H
    split = int(h * (1 - 1.5 / 2.8))
    y = np.arange(h)[:, None]
    upper = colorize(fbm(w, h, 21, 4, 22), (150, 150, 140), (186, 184, 172))
    upper *= stains(w, h, 22, 0.35, 18)[..., None]
    soot = np.clip(1 - y / (h * 0.25), 0, 1) * 0.35
    upper *= (1 - soot)[..., None]
    lower = colorize(fbm(w, h, 23, 3, 16), (46, 84, 70), (62, 104, 86))
    gloss = (noise(w, h, 3, 24) > 0.93).astype(np.float32) * 0.15
    lower = lower * (1 + gloss)[..., None]
    chips = np.clip((fbm(w, h, 25, 3, 10) - 0.72) * 6, 0, 1)
    lower = lower * (1 - chips[..., None]) + np.array([168, 160, 146]) * chips[..., None]
    scratches = np.zeros((h, w), np.float32)
    r = _rng(26)
    for _ in range(9):
        sx, sy, ln = r.integers(0, w), r.integers(split, h), r.integers(4, 14)
        for i in range(ln):
            scratches[min(h - 1, sy + i // 3), (sx + i) % w] = 1
    lower = lower * (1 - scratches[..., None] * 0.35)
    mask = (y >= split)[..., None] * np.ones((1, w, 1))
    a = upper * (1 - mask) + lower * mask
    a[split - 1:split + 1, :] = (92, 40, 34)
    a *= grime_vertical(h, w, 0.05, 0.3)[..., None]
    return rgb(a)


def wall_halina():
    w, h = 64, WALL_H
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    base = colorize(fbm(w, h, 31, 3, 24), (120, 70, 58), (146, 92, 72))
    cx = ((x + (y // 16 % 2) * 8) % 16) - 8
    cy = (y % 16) - 8
    flower = (np.abs(cx) + np.abs(cy) < 5).astype(np.float32)
    core = (cx ** 2 + cy ** 2 < 3).astype(np.float32)
    a = base * (1 - flower * 0.18)[..., None]
    a = a * (1 - core[..., None]) + np.array([178, 140, 90]) * core[..., None] * 0.9
    a *= (1 - ((x % 32) < 1) * 0.15)[..., None]
    a *= stains(w, h, 33, 0.32)[..., None]
    a *= grime_vertical(h, w)[..., None]
    return rgb(skirting(a, 6, (58, 40, 28)))


def wall_tile():
    w, h = 64, WALL_H
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    top = int(h * (1 - 1.8 / 2.5))
    paint = colorize(fbm(w, h, 41, 3, 20), (150, 160, 162), (170, 180, 180))
    tile = colorize(fbm(w, h, 42, 2, 6), (150, 176, 188), (170, 196, 206))
    var = _rng(43).random((h // 10 + 1, w // 10 + 1))[(y // 10), (x // 10)]
    tile *= (0.92 + var * 0.1)[..., None]
    grout = ((x % 10 == 0) | (y % 10 == 0)).astype(np.float32)
    mold = np.clip((fbm(w, h, 44, 3, 12) - 0.55) * 3, 0, 1) * np.clip((y - h * 0.7) / (h * 0.3), 0, 1)
    tile = tile * (1 - grout * (0.3 + mold * 0.5))[..., None]
    crack = np.zeros((h, w), np.float32)
    px, py = 37, top + 30
    r = _rng(45)
    for _ in range(22):
        crack[py % h, px % w] = 1
        px += r.integers(-1, 2)
        py += 1
    tile *= (1 - crack * 0.5)[..., None]
    mask = (y >= top)[..., None] * np.ones((1, w, 1))
    a = paint * (1 - mask) + tile * mask
    a[top:top + 2, :] = (90, 110, 118)
    a *= stains(w, h, 46, 0.2)[..., None]
    return rgb(a)


def wall_laundry():
    w, h = 64, WALL_H
    y = np.arange(h)[:, None]
    split = int(h * (1 - 1.4 / 2.6))
    upper = colorize(fbm(w, h, 51, 4, 24), (136, 140, 140), (166, 168, 164))
    lower = colorize(fbm(w, h, 52, 3, 18), (70, 92, 110), (88, 108, 124))
    mask = (y >= split)[..., None] * np.ones((1, w, 1))
    a = upper * (1 - mask) + lower * mask
    a[split:split + 1, :] = (50, 60, 70)
    damp = np.clip((fbm(w, h, 53, 4, 20) - 0.45) * 2.2, 0, 1) * np.clip((y - h * 0.4) / (h * 0.6), 0, 1)
    a *= (1 - damp * 0.45)[..., None]
    peel = np.clip((fbm(w, h, 54, 3, 12) - 0.74) * 8, 0, 1)
    a = a * (1 - peel[..., None]) + np.array([118, 112, 100]) * peel[..., None]
    a *= grime_vertical(h, w, 0.08, 0.35)[..., None]
    return rgb(a)


def wall_concrete():
    w, h = 64, WALL_H
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    a = colorize(fbm(w, h, 61, 4, 14), (78, 76, 72), (110, 106, 98))
    a *= (0.85 + speckle(w, h, 0.08, 62) * 0.2)[..., None]
    row = y // 20
    mortar = ((y % 20 == 0) | (((x + row * 20) % 40) == 0)).astype(np.float32)
    a = a * (1 - mortar * 0.35)[..., None]
    damp = np.clip((fbm(w, h, 63, 3, 20) - 0.4) * 2, 0, 1) * np.clip((y - h * 0.5) / (h * 0.5), 0, 1)
    a *= (1 - damp * 0.5)[..., None]
    salt = np.clip((fbm(w, h, 64, 3, 8) - 0.78) * 8, 0, 1) * np.clip((y - h * 0.6) / (h * 0.4), 0, 1)
    a = a * (1 - salt[..., None]) + np.array([150, 150, 140]) * salt[..., None]
    return rgb(a)


def wall_room7():
    w, h = 64, WALL_H
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    base = colorize(fbm(w, h, 71, 3, 22), (130, 104, 106), (152, 126, 124))
    star = ((((x + (y // 20 % 2) * 10) % 20) - 10) ** 2 + ((y % 20) - 10) ** 2 < 4).astype(np.float32)
    a = base * (1 - star * 0.12)[..., None]
    peel = np.clip((fbm(w, h, 72, 3, 14) - 0.62) * 6, 0, 1)
    a = a * (1 - peel[..., None]) + np.array([92, 88, 80]) * peel[..., None]
    a *= stains(w, h, 73, 0.45, 18)[..., None]
    a *= grime_vertical(h, w, 0.1, 0.4)[..., None]
    return rgb(a)


# --- podłogi i sufity ---------------------------------------------------------------------------

def floor_parquet():
    w = h = 64
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    plank = (x // 8)
    off = _rng(81).integers(0, 64, 16)[plank % 16]
    seg = ((y + off) // 32)
    tone = _rng(82).random((8, 16))[seg % 8, plank % 16]
    grain = noise(w, h, 2, 83) * 0.25 + np.sin((y + off) * 0.9 + x * 0.2) * 0.04
    a = colorize(np.clip(tone * 0.6 + grain, 0, 1), (86, 54, 32), (132, 88, 52))
    seam = ((x % 8 == 0) | ((y + off) % 32 == 0)).astype(np.float32)
    a *= (1 - seam * 0.35)[..., None]
    a *= stains(w, h, 84, 0.18)[..., None]
    return rgb(a)


def floor_kitchen():
    w = h = 64
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    chk = ((x // 16 + y // 16) % 2).astype(np.float32)
    a = colorize(chk, (176, 160, 128), (104, 70, 48))
    a *= (0.9 + fbm(w, h, 91, 3, 12) * 0.2)[..., None]
    a *= stains(w, h, 92, 0.25)[..., None]
    return rgb(a)


def floor_linoleum():
    w = h = 64
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    cx, cy = (x % 32) - 16, (y % 32) - 16
    pat = ((np.abs(cx) + np.abs(cy)) % 12 < 2).astype(np.float32)
    a = colorize(fbm(w, h, 101, 3, 16), (108, 82, 58), (130, 100, 70))
    a = a * (1 - pat * 0.2)[..., None]
    wear = np.clip((fbm(w, h, 102, 3, 20) - 0.5) * 2, 0, 1)
    a = a * (1 - wear[..., None] * 0.25) + np.array([150, 140, 120]) * wear[..., None] * 0.25
    return rgb(a)


def floor_terrazzo():
    w = h = 64
    a = colorize(fbm(w, h, 111, 3, 18), (112, 108, 100), (132, 126, 116))
    for seed, col, dens in ((112, (60, 56, 52), 0.08), (113, (190, 184, 170), 0.06), (114, (140, 90, 70), 0.02)):
        s = speckle(w, h, dens, seed)
        a = a * (1 - s[..., None]) + np.array(col) * s[..., None]
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    seam = ((x % 32 == 0) | (y % 32 == 0)).astype(np.float32)
    a *= (1 - seam * 0.3)[..., None]
    a *= stains(w, h, 115, 0.2)[..., None]
    return rgb(a)


def floor_tile():
    w = h = 64
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    var = _rng(121).random((9, 9))[(y // 8), (x // 8)]
    a = colorize(var, (150, 120, 90), (176, 146, 110))
    grout = ((x % 8 == 0) | (y % 8 == 0)).astype(np.float32)
    a *= (1 - grout * 0.35)[..., None]
    a *= stains(w, h, 122, 0.25)[..., None]
    return rgb(a)


def floor_concrete():
    w = h = 64
    a = colorize(fbm(w, h, 131, 4, 20), (84, 84, 80), (116, 114, 108))
    a *= (0.92 + speckle(w, h, 0.1, 132) * 0.12)[..., None]
    a *= stains(w, h, 133, 0.35, 20)[..., None]
    crack = np.zeros((h, w), np.float32)
    px, py = 5, 20
    r = _rng(134)
    for _ in range(70):
        crack[py % h, px % w] = 1
        px += 1
        py += r.integers(-1, 2)
    a *= (1 - crack * 0.4)[..., None]
    return rgb(a)


def floor_dirt():
    w = h = 64
    a = colorize(fbm(w, h, 141, 4, 16), (60, 54, 46), (92, 84, 70))
    dirt = np.clip((fbm(w, h, 142, 3, 20) - 0.45) * 3, 0, 1)
    a = a * (1 - dirt[..., None] * 0.5) + np.array([70, 56, 40]) * dirt[..., None] * 0.5
    a *= (0.9 + speckle(w, h, 0.12, 143) * 0.15)[..., None]
    return rgb(a)


def ceil_plaster():
    w = h = 64
    a = colorize(fbm(w, h, 151, 4, 24), (150, 148, 140), (176, 174, 166))
    a *= stains(w, h, 152, 0.4, 30)[..., None]
    return rgb(a)


def ceil_concrete():
    w = h = 64
    a = colorize(fbm(w, h, 161, 4, 18), (70, 70, 68), (94, 92, 88))
    x = np.arange(w)[None, :]
    seam = (x % 64 == 0).astype(np.float32)
    a *= (1 - seam * 0.4)[..., None]
    a *= stains(w, h, 162, 0.35, 20)[..., None]
    return rgb(a)


# --- materiały mebli ------------------------------------------------------------------------------

def wood():
    w = h = 64
    y = np.arange(h)[:, None]
    g = noise(w, h, 3, 171) * 0.4 + np.sin(y * 0.7 + noise(w, h, 12, 172) * 6) * 0.1 + 0.4
    return rgb(colorize(np.clip(g, 0, 1), (88, 56, 34), (136, 92, 56)))


def wood_dark():
    w = h = 64
    y = np.arange(h)[:, None]
    g = noise(w, h, 3, 181) * 0.4 + np.sin(y * 0.6 + noise(w, h, 12, 182) * 6) * 0.1 + 0.4
    return rgb(colorize(np.clip(g, 0, 1), (46, 30, 22), (84, 56, 38)))


def metal():
    w = h = 64
    a = colorize(fbm(w, h, 191, 3, 10), (96, 100, 98), (128, 132, 128))
    a *= stains(w, h, 192, 0.3, 12)[..., None]
    return rgb(a)


def rust():
    w = h = 64
    base = colorize(fbm(w, h, 201, 3, 10), (90, 92, 88), (118, 120, 114))
    r = np.clip((fbm(w, h, 202, 4, 12) - 0.45) * 3, 0, 1)
    a = base * (1 - r[..., None]) + colorize(fbm(w, h, 203, 2, 4), (96, 50, 28), (140, 76, 40)) * r[..., None]
    return rgb(a)


def enamel():
    w = h = 64
    a = colorize(fbm(w, h, 211, 3, 20), (196, 194, 184), (222, 220, 210))
    a *= stains(w, h, 212, 0.18, 14)[..., None]
    return rgb(a)


def cloth_red():
    w = h = 64
    x = np.arange(w)[None, :]
    fold = (np.sin(x / 64 * math.tau * 4) * 0.5 + 0.5) * 0.35
    a = colorize(fbm(w, h, 221, 2, 6), (92, 22, 24), (124, 34, 34)) * (0.7 + fold)[..., None]
    return rgb(a)


def sheet():
    w = h = 64
    x = np.arange(w)[None, :]
    fold = (np.sin(x / 64 * math.tau * 3 + 1) * 0.5 + 0.5) * 0.15
    a = colorize(fbm(w, h, 231, 3, 14), (176, 178, 172), (204, 206, 198)) * (0.88 + fold)[..., None]
    a *= stains(w, h, 232, 0.22, 16)[..., None]
    return rgb(a)


def fabric():
    w = h = 64
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    weave = (((x + y) % 4) < 2).astype(np.float32) * 0.06
    a = colorize(fbm(w, h, 241, 3, 12), (74, 84, 58), (96, 104, 74)) * (1 - weave)[..., None]
    return rgb(a)


def rug():
    w, h = 128, 96
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    cx, cy = x - w / 2, y - h / 2
    d = np.maximum(np.abs(cx) / (w / 2), np.abs(cy) / (h / 2))
    ring = (np.sin(d * 28) > 0.6).astype(np.float32)
    medal = ((np.abs(cx) / 30 + np.abs(cy) / 22) < 1).astype(np.float32)
    a = colorize(fbm(w, h, 251, 3, 10), (110, 26, 30), (140, 40, 38))
    a = a * (1 - ring[..., None]) + np.array([50, 30, 50]) * ring[..., None]
    a = a * (1 - medal[..., None] * 0.6) + np.array([180, 140, 70]) * medal[..., None] * 0.6
    pat = ((np.abs(cx) + np.abs(cy)) % 10 < 2).astype(np.float32) * (d < 0.75)
    a = a * (1 - pat[..., None] * 0.25)
    border = (d > 0.9).astype(np.float32)
    a = a * (1 - border[..., None]) + np.array([60, 20, 26]) * border[..., None]
    return rgb(a)


def slats():
    """Kraty komórek lokatorskich: deski z przerwami (kanał alfa)."""
    w, h = 64, 128
    x = np.arange(w)[None, :]
    a = np.zeros((h, w, 4), np.float32)
    wood_c = colorize(noise(w, h, 3, 261) * 0.6 + 0.2, (70, 48, 30), (112, 78, 46))
    board = ((x % 16) < 11).astype(np.float32)
    rail = np.zeros((h, w), np.float32)
    rail[18:26, :] = 1
    rail[100:108, :] = 1
    m = np.clip(board + rail, 0, 1)
    a[..., :3] = wood_c * (1 - 0.25 * ((x % 16) == 0))[..., None]
    a[..., 3] = m * 255
    return rgba(a)


def steps():
    w = h = 64
    a = colorize(fbm(w, h, 271, 3, 16), (110, 106, 98), (136, 130, 120))
    a *= (0.9 + speckle(w, h, 0.08, 272) * 0.15)[..., None]
    a[:4, :] = a[:4, :] * 0.7
    return rgb(a)


def paper():
    w, h = 64, 88
    a = colorize(fbm(w, h, 281, 3, 14), (196, 188, 160), (218, 212, 186))
    img = rgb(a)
    d = ImageDraw.Draw(img)
    r = _rng(282)
    y = 10
    while y < h - 8:
        x0 = 6
        x1 = int(w - 8 - r.integers(0, 18))
        d.line((x0, y, x1, y), fill=(70, 66, 90))
        if r.random() < 0.3:
            d.line((x0 + 4, y + 1, x1 - 10, y + 1), fill=(90, 86, 104))
        y += 6
    return img.filter(ImageFilter.SMOOTH)


def black():
    return Image.new("RGB", (8, 8), (4, 4, 6))


def white():
    return Image.new("RGB", (8, 8), (255, 255, 255))


def glow():
    w = h = 64
    x = np.linspace(-1, 1, w)[None, :]
    y = np.linspace(-1, 1, h)[:, None]
    d = np.sqrt(x * x + y * y)
    a = np.clip(1 - d, 0, 1) ** 2.2
    arr = np.zeros((h, w, 4), np.float32)
    arr[..., :3] = 255
    arr[..., 3] = a * 255
    return rgba(arr)


def snow_scene():
    """Widok za oknem: zaśnieżone podwórko, blok naprzeciwko, ciemne okna. 128 x 96."""
    w, h = 128, 96
    y = np.arange(h)[:, None]
    sky = colorize(np.clip(y / h * 1.4, 0, 1), (16, 22, 40), (40, 50, 74))
    a = np.repeat(sky, 1, axis=0) * np.ones((1, w, 1))
    stars = speckle(w, h, 0.006, 291) * (y < h * 0.4)
    a = a * (1 - stars[..., None]) + np.array([180, 190, 220]) * stars[..., None]
    img = rgb(a)
    d = ImageDraw.Draw(img)
    d.rectangle((14, 26, 114, 74), fill=(30, 34, 46))
    r = _rng(292)
    for row in range(5):
        for col in range(10):
            x0, y0 = 18 + col * 10, 30 + row * 9
            c = (22, 24, 32)
            if r.random() < 0.04:
                c = (150, 120, 70)
            d.rectangle((x0, y0, x0 + 5, y0 + 5), fill=c)
    d.rectangle((0, 72, w, h), fill=(150, 160, 182))
    d.ellipse((90, 6, 104, 20), fill=(214, 216, 200))
    for i in range(14):
        x = int(r.integers(0, w))
        d.line((x, 60, x, 74), fill=(26, 28, 36))
        d.line((x - 3, 64, x + 3, 64), fill=(26, 28, 36))
    arr = np.asarray(img).astype(np.float32)
    flakes = speckle(w, h, 0.02, 293)
    arr = arr * (1 - flakes[..., None]) + 230 * flakes[..., None]
    return rgb(arr)


def frost():
    w, h = 64, 64
    n = fbm(w, h, 301, 4, 10)
    edge = np.maximum(np.abs(np.linspace(-1, 1, w))[None, :], np.abs(np.linspace(-1, 1, h))[:, None])
    a = np.clip((n * 0.6 + edge * 0.7) - 0.5, 0, 1) * 1.6
    arr = np.zeros((h, w, 4), np.float32)
    arr[..., :3] = (200, 214, 230)
    arr[..., 3] = np.clip(a, 0, 1) * 210 + 25
    return rgba(arr)


def clock_face():
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((1, 1, 30, 30), fill=(196, 188, 164), outline=(60, 44, 30), width=2)
    for i in range(12):
        a = i / 12 * math.tau
        d.point((16 + math.sin(a) * 11, 16 - math.cos(a) * 11), fill=(40, 30, 24))
    d.line((16, 16, 16, 7), fill=(30, 24, 20), width=1)
    d.line((16, 16, 22, 19), fill=(30, 24, 20), width=1)
    return img


def washer_front():
    img = Image.new("RGB", (40, 56), (190, 188, 180))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 39, 9), fill=(170, 168, 160))
    d.rectangle((4, 3, 14, 6), fill=(60, 60, 60))
    d.ellipse((6, 16, 34, 44), fill=(110, 112, 110))
    d.ellipse((10, 20, 30, 40), fill=(40, 46, 52))
    d.arc((12, 22, 26, 36), 200, 260, fill=(140, 150, 160))
    return img


def icon():
    img = Image.new("RGB", (24, 32), (150, 110, 40))
    d = ImageDraw.Draw(img)
    d.rectangle((2, 2, 21, 29), fill=(60, 34, 20))
    d.ellipse((7, 5, 16, 14), fill=(200, 160, 60))
    d.ellipse((9, 7, 14, 12), fill=(170, 130, 100))
    d.rectangle((6, 14, 17, 27), fill=(80, 30, 34))
    return img


def chalk_ring():
    w = h = 96
    x = np.linspace(-1, 1, w)[None, :]
    y = np.linspace(-1, 1, h)[:, None]
    d = np.sqrt(x * x + y * y)
    ring = (np.abs(d - 0.85) < 0.035).astype(np.float32)
    ang = np.arctan2(y, x)
    marks = ((np.abs(d - 0.7) < 0.08) & (np.abs(np.sin(ang * 6)) < 0.08)).astype(np.float32)
    a = np.clip(ring + marks, 0, 1) * (0.4 + noise(w, h, 2, 311) * 0.6)
    arr = np.zeros((h, w, 4), np.float32)
    arr[..., :3] = 214
    arr[..., 3] = a * 255
    return rgba(arr)


def grate():
    w = h = 32
    x = np.arange(w)[None, :]
    y = np.arange(h)[:, None]
    bars = ((x % 6) < 3).astype(np.float32)
    rim = ((x < 2) | (x > w - 3) | (y < 2) | (y > h - 3)).astype(np.float32)
    m = np.clip(bars + rim, 0, 1)
    base = colorize(noise(w, h, 3, 321), (40, 40, 40), (80, 76, 70))
    arr = base * m[..., None] + np.array([6, 6, 8]) * (1 - m[..., None])
    return rgb(arr)


def lampshade():
    w = h = 32
    a = colorize(fbm(w, h, 331, 2, 8), (180, 150, 100), (210, 180, 120))
    return rgb(a)


def glass():
    w = h = 16
    arr = np.zeros((h, w, 4), np.float32)
    arr[..., :3] = (120, 140, 150)
    arr[..., 3] = 90
    return rgba(arr)


GENERATORS = {name: fn for name, fn in globals().items()
              if callable(fn) and name.split("_")[0] in ("wall", "floor", "ceil")}
GENERATORS.update({n: globals()[n] for n in ("wood", "wood_dark", "metal", "rust", "enamel", "cloth_red", "sheet",
                                             "fabric", "rug", "slats", "steps", "paper", "black", "white", "glow",
                                             "snow_scene", "frost", "clock_face", "washer_front", "icon",
                                             "chalk_ring", "grate", "lampshade", "glass")})


@lru_cache(maxsize=None)
def image(name: str) -> Image.Image:
    """Tekstura po nazwie: plik z assets/textures3d albo wygenerowana."""
    path = TEX_DIR / f"{name}.png"
    if path.exists():
        try:
            return Image.open(path).convert("RGBA")
        except OSError:
            pass
    fn = GENERATORS.get(name)
    if fn:
        return fn().convert("RGBA")
    return Image.new("RGBA", (8, 8), (255, 0, 255, 255))


# --- sprite'y z wersji 2D -------------------------------------------------------------------------

SPRITE_FRAMES = {
    "entity": 13, "prop_wardrobe": 2, "prop_closet": 2, "prop_dresser": 2, "prop_sink_cabinet": 2,
    "prop_mirror": 2, "prop_radio": 2, "prop_basket": 2, "prop_chest": 2, "prop_fusebox": 2,
    "prop_mailboxes": 2, "prop_curtain": 2, "prop_shower": 2, "prop_washer_stack": 2, "prop_cage": 2,
    "prop_door": 2, "prop_door_4": 2, "prop_door_ajar": 2, "prop_door_metal": 2, "prop_door7": 2,
    "prop_stairs_down": 2, "prop_stairs_up": 2,
}


@lru_cache(maxsize=None)
def sprite(name: str, frame: int = 0) -> Image.Image | None:
    """Klatka sprite'a z assets/sprites (wersja 2D). None, gdy pliku brak."""
    path = SPRITES / f"{name}.png"
    if not path.exists():
        path = UI / f"{name}.png"
        if not path.exists():
            return None
    try:
        img = Image.open(path).convert("RGBA")
    except OSError:
        return None
    n = SPRITE_FRAMES.get(name, 1)
    fw = img.width // n
    frame = min(frame, n - 1)
    return img.crop((frame * fw, 0, frame * fw + fw, img.height))


def sprite_or(name: str, frame: int, fallback: str) -> Image.Image:
    return sprite(name, frame) or image(fallback)


# --- napisy na ścianach ---------------------------------------------------------------------------

def graffiti(text: str, style: str, size_px: int = 18) -> Image.Image:
    """Napis farbą (zacieki), kredą albo fosforem; przezroczyste tło."""
    try:
        font = ImageFont.truetype(str(FONT), size_px)
    except OSError:
        font = ImageFont.load_default()
    dummy = ImageDraw.Draw(Image.new("L", (1, 1)))
    box = dummy.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0] + 8, box[3] - box[1] + 16
    mask = Image.new("L", (tw, th), 0)
    d = ImageDraw.Draw(mask)
    d.text((4 - box[0], 4 - box[1]), text, font=font, fill=255)
    m = np.asarray(mask).astype(np.float32) / 255.0
    r = _rng(abs(hash(text)) % 10000)
    if style == "paint":
        for _ in range(max(3, tw // 14)):
            x = int(r.integers(4, tw - 4))
            ys = np.nonzero(m[:, x] > 0.5)[0]
            if len(ys):
                y0 = ys.max()
                ln = int(r.integers(3, 12))
                m[y0:min(th, y0 + ln), x] = np.maximum(m[y0:min(th, y0 + ln), x], 0.85)
        col = (150, 22, 20)
        alpha = m * (0.75 + noise(tw, th, 3, 7, False) * 0.25)
    elif style == "chalk":
        col = (214, 212, 200)
        alpha = m * (0.35 + noise(tw, th, 1.5, 8, False) * 0.6)
    elif style == "phosphor":
        col = (150, 255, 170)
        soft = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32) / 255.0
        alpha = np.clip(m + soft * 0.45, 0, 1)
        shade = np.clip(m + soft * 0.22, 0, 1)  # rdzeń jasny, poświata ciemna
        arr = np.zeros((th, tw, 4), np.float32)
        arr[..., :3] = np.asarray(col, np.float32) * shade[..., None]
        arr[..., 3] = alpha * 255
        return rgba(arr)
    else:  # fresh: świeża czerwień
        col = (190, 20, 18)
        for _ in range(max(4, tw // 10)):
            x = int(r.integers(4, tw - 4))
            ys = np.nonzero(m[:, x] > 0.5)[0]
            if len(ys):
                y0 = ys.max()
                ln = int(r.integers(4, 15))
                m[y0:min(th, y0 + ln), x] = 1.0
        alpha = m
    arr = np.zeros((th, tw, 4), np.float32)
    arr[..., :3] = col
    arr[..., 3] = np.clip(alpha, 0, 1) * 255
    return rgba(arr)
