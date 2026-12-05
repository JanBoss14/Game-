"""Generator grafik (rola C): maluje proceduralnie wszystkie pliki PNG z ASSETS.md.

Uruchom:  python tools/gen_assets.py   (tworzy assets/images, assets/sprites, assets/ui)
Gra działa też bez tych plików (prostokąty zastępcze). Ręcznie narysowany plik o tej samej nazwie
po prostu nadpisze wygenerowany: wtedy nie uruchamiaj ponownie generatora albo użyj --keep.

Styl: ciemny pixel art, widok z boku, zimowa, wyprana z koloru paleta, postsowiecki blok z wielkiej płyty.
Kolory są dość jasne, bo w grze obraz jest mnożony przez mapę światła (latarka, księżyc, lampy).
"""
import json
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import numpy as np  # noqa: E402
import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
FLOOR = 220
KEEP = "--keep" in sys.argv

pygame.init()
pygame.display.set_mode((1, 1))
FONT = str(ROOT / "assets" / "fonts" / "main.ttf")


# --------------------------------------------------------------------------------------------
# narzędzia
# --------------------------------------------------------------------------------------------

def save(surf: pygame.Surface, folder: str, name: str) -> None:
    path = OUT / folder / f"{name}.png"
    if KEEP and path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(path))


def surf(w, h, color=None):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0) if color is None else (*color, 255))
    return s


def clamp(c):
    return tuple(max(0, min(255, int(v))) for v in c)


def shade(c, k):
    return clamp((c[0] * k, c[1] * k, c[2] * k))


def mix(a, b, t):
    return clamp((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t))


def R(s, c, rect):
    pygame.draw.rect(s, c, rect)


def L(s, c, a, b, w=1):
    pygame.draw.line(s, c, a, b, w)


def P(s, c, x, y):
    if 0 <= x < s.get_width() and 0 <= y < s.get_height():
        s.set_at((int(x), int(y)), c)


def noise_fill(s, rect, base, amount=10, seed=0, blotch=0.0, scale=40):
    """Wypełnia prostokąt kolorem z szumem pikselowym i dużymi plamami (zacieki, brud)."""
    x0, y0, w, h = rect
    rng = np.random.default_rng(seed)
    n = rng.normal(0, amount, (w, h))
    if blotch:
        lw, lh = max(2, w // scale + 2), max(2, h // scale + 2)
        low = rng.normal(0, 1, (lw, lh))
        small = pygame.Surface((lw, lh))
        a = pygame.surfarray.pixels3d(small)
        a[:, :, 0] = np.clip(128 + low * 45, 0, 255).astype(np.uint8)
        del a
        big = pygame.transform.smoothscale(small, (w + scale, h + scale))
        big = pygame.transform.smoothscale(big, (w, h))
        n += (pygame.surfarray.array3d(big)[:, :, 0].astype(np.float32) - 128) / 45 * blotch
    sub = pygame.Surface((w, h))
    arr = pygame.surfarray.pixels3d(sub)
    for i in range(3):
        arr[:, :, i] = np.clip(base[i] + n, 0, 255).astype(np.uint8)
    del arr
    s.blit(sub, (x0, y0))


def outline(s, color=(14, 12, 16)):
    """Obrys 1 px wokół nieprzezroczystych pikseli (czytelność sprite'ów w ciemności)."""
    w, h = s.get_size()
    a = pygame.surfarray.array_alpha(s) > 0
    o = np.zeros_like(a)
    o[1:, :] |= a[:-1, :]
    o[:-1, :] |= a[1:, :]
    o[:, 1:] |= a[:, :-1]
    o[:, :-1] |= a[:, 1:]
    o &= ~a
    for x, y in zip(*np.nonzero(o)):
        s.set_at((int(x), int(y)), (*color, 255))
    return s


def dither_gradient(s, rect, top, bottom, seed=1):
    x0, y0, w, h = rect
    rng = random.Random(seed)
    for y in range(h):
        t = y / max(1, h - 1)
        for x in range(w):
            tt = t + (rng.random() - 0.5) * 0.08
            s.set_at((x0 + x, y0 + y), (*mix(top, bottom, max(0, min(1, tt))), 255))


def text(s, string, pos, color, size=10):
    f = pygame.font.Font(FONT, size)
    s.blit(f.render(string, False, color), pos)


def rooms():
    out = {}
    for p in sorted((ROOT / "data" / "rooms").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        out[d["id"]] = d
    return out


# --------------------------------------------------------------------------------------------
# elementy wspólne teł
# --------------------------------------------------------------------------------------------

def ceiling(s, w, color, h=22, seed=0):
    noise_fill(s, (0, 0, w, h), color, 6, seed, 8)
    for y in range(h, h + 10):  # cień pod sufitem
        k = (y - h) / 10
        line = pygame.Surface((w, 1), pygame.SRCALPHA)
        line.fill((0, 0, 0, int(70 * (1 - k))))
        s.blit(line, (0, y))
    L(s, shade(color, 0.7), (0, h), (w, h))
    rng = random.Random(seed)
    for _ in range(w // 160):  # pęknięcia
        x = rng.randrange(w)
        y = rng.randrange(2, h - 2)
        for _ in range(rng.randint(6, 16)):
            P(s, shade(color, 0.6), x, y)
            x += rng.choice((1, 1, 2))
            y += rng.choice((-1, 0, 0, 1))
            y = max(1, min(h - 1, y))


def baseboard(s, w, color, y=FLOOR - 6):
    R(s, color, (0, y, w, 6))
    L(s, shade(color, 1.25), (0, y), (w, y))
    L(s, shade(color, 0.6), (0, FLOOR - 1), (w, FLOOR - 1))


def floor_planks(s, w, color, seed=0):
    noise_fill(s, (0, FLOOR, w, 270 - FLOOR), color, 7, seed, 6)
    rng = random.Random(seed)
    y = FLOOR
    row = 0
    while y < 270:
        hgt = 5 + row
        L(s, shade(color, 0.62), (0, y), (w, y))
        off = rng.randrange(60)
        for x in range(off, w, 60 + row * 6):
            L(s, shade(color, 0.6), (x, y), (x, min(269, y + hgt)))
        y += hgt
        row += 1
    # perspektywiczne przyciemnienie przy ścianie
    for i in range(8):
        line = pygame.Surface((w, 1), pygame.SRCALPHA)
        line.fill((0, 0, 0, 90 - i * 11))
        s.blit(line, (0, FLOOR + i))


def floor_tiles(s, w, color, size=8, seed=0, alt=None):
    noise_fill(s, (0, FLOOR, w, 270 - FLOOR), color, 6, seed, 5)
    y = FLOOR
    row = 0
    while y < 270:
        hgt = size // 2 + row
        for x in range(-(row * 3) % size, w, size + row):
            if alt and ((x // (size + row)) + row) % 2:
                R(s, alt, (x, y + 1, size + row - 1, hgt - 1))
            L(s, shade(color, 0.7), (x, y), (x, y + hgt))
        L(s, shade(color, 0.7), (0, y), (w, y))
        y += hgt
        row += 1
    for i in range(8):
        line = pygame.Surface((w, 1), pygame.SRCALPHA)
        line.fill((0, 0, 0, 90 - i * 11))
        s.blit(line, (0, FLOOR + i))


def door_frame(s, x, trim=(70, 60, 52)):
    R(s, shade(trim, 0.5), (x - 4, FLOOR - 68, 40, 68))
    R(s, trim, (x - 3, FLOOR - 67, 38, 67))
    L(s, shade(trim, 1.3), (x - 3, FLOOR - 67), (x + 34, FLOOR - 67))
    R(s, (12, 10, 12), (x, FLOOR - 64, 32, 64))


def lamp(s, x, y_end, kind="bulb"):
    L(s, (30, 28, 28), (x, 22), (x, y_end - 6))
    if kind == "bulb":
        R(s, (60, 58, 54), (x - 2, y_end - 7, 5, 3))
        pygame.draw.circle(s, (170, 168, 150), (x, y_end - 1), 4)
        P(s, (220, 220, 200), x - 1, y_end - 2)
    elif kind == "shade":
        pygame.draw.polygon(s, (96, 72, 50), [(x - 12, y_end + 2), (x + 12, y_end + 2), (x + 6, y_end - 8), (x - 6, y_end - 8)])
        L(s, (130, 100, 70), (x - 12, y_end + 2), (x + 12, y_end + 2))
        L(s, (60, 46, 34), (x - 6, y_end - 8), (x + 6, y_end - 8))
    elif kind == "cage":
        R(s, (70, 70, 66), (x - 4, y_end - 8, 9, 3))
        pygame.draw.circle(s, (150, 150, 130), (x, y_end), 4)
        for dx in (-4, 0, 4):
            L(s, (50, 50, 48), (x + dx, y_end - 5), (x + dx // 2, y_end + 5))


def radiator(s, x, y, w=44, h=26, color=(150, 146, 136)):
    for i in range(0, w, 4):
        R(s, color, (x + i, y, 3, h))
        L(s, shade(color, 1.2), (x + i, y), (x + i, y + h))
        L(s, shade(color, 0.6), (x + i + 2, y + 2), (x + i + 2, y + h))
    R(s, shade(color, 0.7), (x - 2, y + h - 3, w + 2, 3))
    L(s, (80, 78, 72), (x + w, y + 6), (x + w + 6, y + 6))


def outlet(s, x, y):
    R(s, (180, 176, 164), (x, y, 7, 7))
    P(s, (40, 40, 40), x + 2, y + 3)
    P(s, (40, 40, 40), x + 4, y + 3)


def wire(s, pts, color=(28, 26, 26)):
    for a, b in zip(pts, pts[1:]):
        L(s, color, a, b)


def stain(s, x, y, w, h, color, alpha=60, seed=0):
    rng = random.Random(seed)
    st = pygame.Surface((w, h), pygame.SRCALPHA)
    for _ in range(w * h // 6):
        px, py = rng.randrange(w), rng.randrange(h)
        d = ((px - w / 2) / (w / 2)) ** 2 + ((py - h / 3) / (h / 1.4)) ** 2
        if d < 1:
            st.set_at((px, py), (*color, int(alpha * (1 - d))))
    s.blit(st, (x, y))


# --------------------------------------------------------------------------------------------
# tła pokoi
# --------------------------------------------------------------------------------------------

def wallpaper(s, x0, x1, y0, y1, base, motif, seed, step=14):
    noise_fill(s, (x0, y0, x1 - x0, y1 - y0), base, 5, seed, 10)
    for x in range(x0, x1, step):
        L(s, shade(base, 0.9), (x, y0), (x, y1))
        for y in range(y0 + (x // step % 2) * step // 2, y1, step):
            cx, cy = x + step // 2, y + step // 2
            P(s, motif, cx, cy - 2)
            P(s, motif, cx - 2, cy)
            P(s, motif, cx + 2, cy)
            P(s, motif, cx, cy + 2)
            P(s, shade(motif, 0.8), cx, cy)


def bg_mieszkanie(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    wallpaper(s, 0, w, 22, FLOOR, (132, 128, 102), (112, 104, 80), 11)
    ceiling(s, w, (150, 148, 138), seed=3)
    # dywan na ścianie nad wersalką
    rug = pygame.Rect(26, 78, 112, 78)
    R(s, (96, 34, 34), rug)
    for i in range(0, rug.width, 2):
        P(s, (200, 180, 140), rug.x + i, rug.y - 1)
        P(s, (200, 180, 140), rug.x + i, rug.bottom)
    R(s, (128, 46, 40), rug.inflate(-8, -8))
    R(s, (70, 26, 30), rug.inflate(-20, -20))
    cx, cy = rug.center
    for k, col in enumerate(((170, 120, 60), (40, 50, 80), (150, 60, 40))):
        r = 26 - k * 8
        pygame.draw.polygon(s, col, [(cx, cy - r), (cx + r + 10, cy), (cx, cy + r), (cx - r - 10, cy)], 0 if k == 2 else 2)
    for gx in range(rug.x + 6, rug.right - 6, 10):
        P(s, (170, 120, 60), gx, rug.y + 5)
        P(s, (170, 120, 60), gx + 5, rug.bottom - 6)
    # wersalka
    R(s, (88, 52, 46), (18, 178, 128, 36))
    R(s, (110, 66, 56), (18, 172, 128, 12))
    R(s, (70, 40, 36), (14, 168, 8, 46))
    R(s, (70, 40, 36), (142, 168, 8, 46))
    pygame.draw.polygon(s, (120, 118, 140), [(30, 176), (120, 170), (132, 186), (40, 190)])  # koc
    pygame.draw.ellipse(s, (180, 176, 164), (24, 166, 28, 12))  # poduszka
    R(s, (40, 30, 26), (24, 214, 4, 6))
    R(s, (40, 30, 26), (136, 214, 4, 6))
    floor_planks(s, w, (106, 80, 58), seed=5)
    baseboard(s, w, (86, 62, 44))
    # stół i krzesło
    R(s, (98, 70, 48), (198, 186, 86, 5))
    L(s, (130, 96, 66), (198, 186), (283, 186))
    pygame.draw.polygon(s, (200, 196, 186), [(200, 188), (282, 188), (284, 196), (198, 196)])  # cerata
    for lx in (204, 276):
        R(s, (78, 54, 38), (lx, 196, 4, 24))
    R(s, (84, 60, 42), (290, 168, 4, 52))
    R(s, (84, 60, 42), (288, 196, 20, 4))
    R(s, (84, 60, 42), (304, 198, 3, 22))
    # szafka pod radio
    R(s, (90, 64, 44), (318, 180, 60, 40))
    L(s, (120, 88, 60), (318, 180), (377, 180))
    R(s, (76, 54, 38), (322, 186, 25, 30))
    R(s, (76, 54, 38), (350, 186, 25, 30))
    P(s, (180, 160, 110), 344, 200)
    P(s, (180, 160, 110), 353, 200)
    # kuchnia: kafelki, lodówka, kuchenka
    for y in range(150, 214, 8):
        for x in range(400, 520, 8):
            R(s, (150, 158, 150) if (x // 8 + y // 8) % 2 else (140, 150, 144), (x, y, 7, 7))
    R(s, (196, 194, 184), (428, 134, 40, 86))
    pygame.draw.rect(s, (150, 150, 142), (428, 134, 40, 86), 1)
    L(s, (150, 150, 142), (428, 162), (467, 162))
    R(s, (120, 120, 114), (462, 140, 2, 14))
    R(s, (120, 120, 114), (462, 168, 2, 20))
    text(s, "MIŃSK", (434, 202), (150, 40, 36), 10)
    R(s, (176, 172, 160), (472, 186, 40, 34))
    R(s, (40, 40, 40), (472, 186, 40, 3))
    R(s, (60, 60, 60), (478, 196, 28, 16))
    for kx in (476, 492, 506):
        P(s, (30, 30, 30), kx, 190)
    # zegar ścienny (stoi)
    pygame.draw.circle(s, (70, 56, 44), (618, 72), 11)
    pygame.draw.circle(s, (200, 196, 180), (618, 72), 9)
    L(s, (30, 30, 30), (618, 72), (618, 65))
    L(s, (30, 30, 30), (618, 72), (623, 75))
    # kaloryfer pod oknem
    radiator(s, 682, 180)
    # przedpokój: wieszak, płaszcze, buty
    R(s, (70, 52, 40), (744, 110, 40, 4))
    for hx, col in ((750, (60, 64, 72)), (768, (90, 40, 40))):
        P(s, (150, 140, 120), hx, 115)
        pygame.draw.polygon(s, col, [(hx - 6, 116), (hx + 6, 116), (hx + 8, 160), (hx - 8, 160)])
        L(s, shade(col, 0.7), (hx, 118), (hx, 160))
    R(s, (60, 46, 36), (742, 206, 40, 14))
    R(s, (36, 32, 30), (746, 200, 10, 6))
    R(s, (36, 32, 30), (760, 200, 10, 6))
    # wyłącznik, gniazdka, kable
    R(s, (186, 182, 170), (880, 146, 6, 9))
    P(s, (70, 70, 70), 883, 149)
    outlet(s, 300, 200)
    outlet(s, 650, 202)
    wire(s, [(0, 26), (w, 26)], (90, 88, 80))
    stain(s, 520, 22, 90, 60, (80, 70, 40), 70, 4)
    stain(s, 820, 22, 60, 90, (70, 60, 40), 60, 5)
    for door in d["doors"]:
        door_frame(s, door["x"])
    for lp in d.get("lamps", []):
        lamp(s, lp["x"], lp["y"], "shade")
    return s


def bg_klatka(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    noise_fill(s, (0, 22, w, 118), (152, 150, 138), 6, 21, 14)
    noise_fill(s, (0, 140, w, FLOOR - 140), (70, 106, 94), 5, 22, 10)
    R(s, (120, 60, 48), (0, 138, w, 2))
    L(s, (110, 150, 136), (0, 141), (w, 141))
    rng = random.Random(9)
    for _ in range(26):  # odpryski farby olejnej
        x, y = rng.randrange(w), rng.randrange(146, 210)
        pygame.draw.ellipse(s, (150, 146, 132), (x, y, rng.randint(3, 9), rng.randint(2, 5)))
    for _ in range(40):  # rysy i podpisy
        x, y = rng.randrange(w), rng.randrange(150, 210)
        L(s, (50, 80, 70), (x, y), (x + rng.randint(2, 10), y + rng.randint(-2, 2)))
    ceiling(s, w, (146, 144, 134), seed=8)
    floor_tiles(s, w, (98, 96, 90), 8, 7, (88, 70, 62))
    baseboard(s, w, (60, 84, 74))
    # rury i kable pod sufitem
    R(s, (90, 92, 86), (0, 28, w, 5))
    L(s, (130, 130, 122), (0, 28), (w, 28))
    for x in range(40, w, 120):
        R(s, (60, 60, 56), (x, 26, 4, 9))
    wire(s, [(0, 36), (w, 36)], (34, 32, 30))
    # tablica ogłoszeń
    R(s, (120, 90, 60), (160, 142, 56, 44))
    noise_fill(s, (162, 144, 52, 40), (150, 112, 74), 10, 31)
    for px, py, pw, ph, col in ((196, 148, 14, 12, (200, 196, 180)), (164, 170, 12, 10, (180, 190, 200))):
        R(s, col, (px, py, pw, ph))
        for k in range(2, ph - 1, 3):
            L(s, (120, 120, 120), (px + 2, py + k), (px + pw - 3, py + k))
    # zabite deskami drzwi nr 6
    door_frame(s, 640, (60, 70, 64))
    R(s, (80, 64, 50), (640, 156, 32, 64))
    for y, ang in ((168, 6), (190, -5), (206, 4)):
        pygame.draw.line(s, (120, 94, 66), (636, y), (676, y + ang), 5)
    text(s, "6", (651, 142), (200, 196, 180), 10)
    text(s, "4", (91, 142), (200, 196, 180), 10)
    text(s, "5", (431, 142), (200, 196, 180), 10)
    # schody w dół z poręczą
    for i in range(7):
        R(s, (84, 82, 78), (800 + i * 20, 150 + i * 10, 100, 10))
        L(s, (120, 118, 110), (800 + i * 20, 150 + i * 10), (900 + i * 20, 150 + i * 10))
    L(s, (60, 46, 36), (780, 126), (w, 200), 3)
    for x in range(790, w, 14):
        L(s, (50, 50, 48), (x, 130 + (x - 780) * 0.42), (x, 210))
    # kaloryfer, gniazdka
    radiator(s, 732, 182, 48, 24, (130, 140, 132))
    outlet(s, 380, 160)
    stain(s, 0, 22, 140, 80, (90, 80, 50), 70, 11)
    stain(s, 470, 22, 110, 100, (80, 70, 50), 60, 12)
    for door in d["doors"]:
        if door.get("kind", "door") == "door":
            door_frame(s, door["x"], (60, 70, 64))
    for lp in d.get("lamps", []):
        lamp(s, lp["x"], lp["y"], "bulb")
    return s


def bg_sasiadka(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    noise_fill(s, (0, 22, w, FLOOR - 22), (130, 96, 84), 5, 41, 10)
    for x in range(0, w, 20):  # adamaszek
        for y in range(30 + (x // 20 % 2) * 12, FLOOR - 10, 24):
            pygame.draw.ellipse(s, (148, 112, 96), (x + 4, y, 10, 14), 1)
            P(s, (150, 116, 98), x + 9, y + 7)
    ceiling(s, w, (152, 146, 136), seed=42)
    # linoleum
    noise_fill(s, (0, FLOOR, w, 50), (112, 94, 70), 6, 43, 6)
    for y in range(FLOOR + 4, 270, 8):
        for x in range((y // 8 % 2) * 8, w, 16):
            pygame.draw.polygon(s, (100, 82, 60), [(x, y), (x + 4, y - 3), (x + 8, y), (x + 4, y + 3)])
    for i in range(8):
        line = pygame.Surface((w, 1), pygame.SRCALPHA)
        line.fill((0, 0, 0, 90 - i * 11))
        s.blit(line, (0, FLOOR + i))
    baseboard(s, w, (90, 66, 50))
    # stół z obrusem i serwetką
    R(s, (210, 204, 190), (268, 184, 76, 14))
    for x in range(268, 344, 4):
        P(s, (230, 226, 214), x, 198)
    for lx in (274, 336):
        R(s, (80, 56, 40), (lx, 198, 4, 22))
    # zegar wahadłowy (tyka)
    R(s, (80, 54, 38), (296, 54, 22, 60))
    pygame.draw.circle(s, (210, 200, 170), (307, 68), 8)
    L(s, (30, 30, 30), (307, 68), (307, 62))
    L(s, (30, 30, 30), (307, 68), (311, 70))
    R(s, (60, 40, 28), (300, 80, 14, 30))
    L(s, (190, 160, 90), (307, 82), (307, 102))
    pygame.draw.circle(s, (190, 160, 90), (307, 103), 3)
    # stolik z telefonem
    R(s, (100, 70, 48), (374, 182, 62, 4))
    for lx in (378, 430):
        R(s, (80, 56, 40), (lx, 186, 3, 34))
    # fotel z serwetką
    R(s, (96, 76, 58), (448, 176, 44, 34))
    R(s, (110, 88, 66), (452, 160, 36, 22))
    R(s, (90, 70, 54), (444, 172, 8, 40))
    R(s, (90, 70, 54), (488, 172, 8, 40))
    R(s, (220, 214, 200), (460, 162, 20, 8))
    # obraz z jeleniem
    R(s, (110, 86, 40), (540, 80, 44, 32))
    R(s, (60, 80, 70), (543, 83, 38, 26))
    pygame.draw.polygon(s, (90, 70, 50), [(556, 104), (566, 104), (566, 96), (556, 96)])
    L(s, (90, 70, 50), (560, 96), (556, 90))
    L(s, (90, 70, 50), (564, 96), (568, 90))
    # telewizor Rubin
    R(s, (80, 56, 40), (656, 186, 52, 34))
    R(s, (70, 50, 36), (662, 150, 42, 36))
    R(s, (40, 46, 50), (666, 154, 30, 26))
    pygame.draw.ellipse(s, (60, 70, 74), (667, 155, 28, 24))
    P(s, (180, 180, 160), 700, 160)
    P(s, (180, 180, 160), 700, 166)
    L(s, (40, 40, 40), (676, 150), (668, 136))
    L(s, (40, 40, 40), (686, 150), (694, 136))
    # wieszak przy drzwiach
    R(s, (70, 52, 40), (806, 120, 26, 3))
    pygame.draw.polygon(s, (60, 54, 50), [(812, 123), (824, 123), (828, 168), (808, 168)])
    radiator(s, 598, 182, 44, 26, (150, 140, 128))
    outlet(s, 360, 196)
    stain(s, 700, 22, 100, 70, (90, 70, 50), 60, 44)
    for door in d["doors"]:
        door_frame(s, door["x"], (90, 66, 50))
    for lp in d.get("lamps", []):
        lamp(s, lp["x"], lp["y"], "shade")
    return s


def bg_lazienka(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    noise_fill(s, (0, 22, w, 100), (150, 160, 150), 5, 51, 14)
    noise_fill(s, (0, 122, w, FLOOR - 122), (150, 172, 166), 4, 52, 6)
    rng = random.Random(53)
    for y in range(122, FLOOR, 10):
        L(s, (110, 126, 122), (0, y), (w, y))
    for x in range(0, w, 10):
        L(s, (110, 126, 122), (x, 122), (x, FLOOR))
    for _ in range(14):  # pęknięte i brakujące kafle
        x, y = rng.randrange(0, w, 10), rng.randrange(122, FLOOR - 10, 10)
        if rng.random() < 0.4:
            R(s, (96, 96, 88), (x + 1, y + 1, 9, 9))
        else:
            L(s, (90, 100, 98), (x + 2, y + 1), (x + 7, y + 8))
    R(s, (100, 124, 120), (0, 120, w, 3))
    ceiling(s, w, (148, 152, 146), seed=54)
    floor_tiles(s, w, (120, 124, 120), 6, 55, (150, 150, 144))
    # junkers
    R(s, (200, 198, 190), (110, 60, 30, 46))
    pygame.draw.rect(s, (140, 140, 134), (110, 60, 30, 46), 1)
    R(s, (60, 60, 60), (118, 88, 14, 5))
    P(s, (60, 100, 200), 125, 90)
    L(s, (120, 120, 116), (118, 106), (118, 140))
    L(s, (120, 120, 116), (132, 106), (132, 120))
    # umywalka
    pygame.draw.ellipse(s, (214, 214, 206), (186, 176, 60, 14))
    R(s, (214, 214, 206), (190, 178, 52, 8))
    R(s, (160, 160, 156), (214, 168, 4, 9))
    L(s, (160, 160, 156), (214, 168), (220, 168), 2)
    # sedes
    R(s, (210, 210, 202), (276, 150, 22, 30))
    R(s, (210, 210, 202), (270, 190, 34, 10))
    R(s, (200, 200, 192), (278, 200, 18, 20))
    L(s, (120, 120, 116), (287, 120), (287, 150))
    # wanna
    R(s, (206, 206, 198), (320, 186, 144, 30))
    R(s, (230, 230, 222), (320, 186, 144, 3))
    R(s, (120, 90, 60), (440, 196, 16, 14))
    for fx in (326, 456):
        R(s, (150, 150, 140), (fx, 216, 4, 4))
    L(s, (160, 160, 150), (320, 140), (464, 140), 2)
    stain(s, 380, 190, 40, 20, (150, 90, 50), 90, 56)
    # rury
    L(s, (110, 110, 104), (0, 108), (w, 108), 3)
    L(s, (90, 90, 86), (460, 108), (460, 186), 3)
    for door in d["doors"]:
        door_frame(s, door["x"], (120, 120, 112))
    for lp in d.get("lamps", []):
        lamp(s, lp["x"], lp["y"], "cage")
    return s


def bg_pralnia(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    noise_fill(s, (0, 22, w, FLOOR - 22), (120, 124, 126), 7, 61, 18)
    for y in range(30, FLOOR, 16):  # bloczki betonowe
        L(s, (98, 102, 104), (0, y), (w, y))
        for x in range((y // 16 % 2) * 20, w, 40):
            L(s, (98, 102, 104), (x, y), (x, y + 16))
    noise_fill(s, (0, 150, w, FLOOR - 150), (86, 96, 106), 5, 62, 10)
    R(s, (70, 78, 86), (0, 148, w, 2))
    ceiling(s, w, (110, 112, 112), seed=63)
    noise_fill(s, (0, FLOOR, w, 50), (90, 90, 88), 8, 64, 12)
    rng = random.Random(65)
    for _ in range(9):  # kałuże
        x = rng.randrange(w)
        pygame.draw.ellipse(s, (70, 76, 82), (x, rng.randrange(226, 262), rng.randint(20, 60), rng.randint(3, 6)))
    for i in range(8):
        line = pygame.Surface((w, 1), pygame.SRCALPHA)
        line.fill((0, 0, 0, 90 - i * 11))
        s.blit(line, (0, FLOOR + i))
    # kratka odpływu (tam leży bezpiecznik)
    R(s, (50, 50, 50), (420, 222, 26, 8))
    for x in range(422, 444, 3):
        L(s, (90, 90, 88), (x, 223), (x, 228))
    # rury pod sufitem
    for y, col in ((30, (80, 84, 80)), (40, (110, 74, 50))):
        R(s, col, (0, y, w, 6))
        L(s, shade(col, 1.3), (0, y), (w, y))
    # pralki w rzędzie
    for i, x in enumerate(range(130, 250, 40)):
        R(s, (176, 180, 176), (x, 178, 36, 42))
        pygame.draw.rect(s, (120, 124, 120), (x, 178, 36, 42), 1)
        pygame.draw.circle(s, (60, 66, 70), (x + 18, 202), 10)
        pygame.draw.circle(s, (100, 110, 116), (x + 18, 202), 7)
        R(s, (90, 90, 90), (x + 4, 182, 10, 3))
    # sznury z praniem
    for y0 in (52, 60):
        L(s, (60, 56, 50), (290, y0), (640, y0 + 6))
    rng = random.Random(66)
    x = 300
    while x < 620:
        ww = rng.randint(16, 34)
        hh = rng.randint(26, 60)
        col = rng.choice(((180, 176, 166), (150, 160, 170), (170, 150, 150), (160, 168, 150)))
        y0 = 53 + (x - 290) * 6 // 350
        pygame.draw.polygon(s, col, [(x, y0), (x + ww, y0), (x + ww - 2, y0 + hh), (x + 2, y0 + hh + 3)])
        L(s, shade(col, 0.75), (x + ww // 2, y0 + 2), (x + ww // 2, y0 + hh))
        for k in range(0, ww, 4):
            P(s, shade(col, 0.8), x + k, y0 + hh + (k % 3))
        x += ww + rng.randint(6, 20)
    # tablica korkowa na notatkę konserwatora
    R(s, (120, 90, 60), (502, 140, 46, 40))
    noise_fill(s, (504, 142, 42, 36), (150, 112, 74), 10, 67)
    # betonowe zlewy
    R(s, (130, 130, 126), (780, 182, 64, 22))
    R(s, (100, 100, 96), (784, 186, 56, 8))
    for lx in (784, 834):
        R(s, (110, 110, 106), (lx, 204, 6, 16))
    L(s, (100, 100, 96), (812, 150), (812, 182), 2)
    stain(s, 0, 22, 200, 120, (70, 70, 50), 70, 68)
    stain(s, 600, 22, 160, 100, (70, 70, 50), 60, 69)
    for door in d["doors"]:
        if door.get("kind", "door") == "door":
            door_frame(s, door["x"], (70, 74, 76))
    for lp in d.get("lamps", []):
        lamp(s, lp["x"], lp["y"], "cage")
    return s


def bg_piwnica(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    noise_fill(s, (0, 22, w, FLOOR - 22), (118, 70, 54), 8, 71, 18)
    rng = random.Random(72)
    for y in range(24, FLOOR, 7):  # cegły
        L(s, (84, 70, 62), (0, y), (w, y))
        off = (y // 7 % 2) * 8
        for x in range(off, w, 16):
            L(s, (84, 70, 62), (x, y), (x, y + 7))
            if rng.random() < 0.15:
                R(s, shade((118, 70, 54), rng.uniform(0.75, 1.15)), (x + 1, y + 1, 15, 6))
    for _ in range(10):  # wilgoć i wykwity
        stain(s, rng.randrange(w), rng.randrange(60, 180), rng.randint(40, 90), rng.randint(30, 60), (150, 150, 130), 70, rng.randrange(999))
    ceiling(s, w, (90, 86, 82), 18, seed=73)
    noise_fill(s, (0, FLOOR, w, 50), (78, 72, 66), 9, 74, 14)
    for _ in range(7):
        x = rng.randrange(w)
        pygame.draw.ellipse(s, (54, 56, 60), (x, rng.randrange(228, 264), rng.randint(30, 70), rng.randint(3, 6)))
    for i in range(8):
        line = pygame.Surface((w, 1), pygame.SRCALPHA)
        line.fill((0, 0, 0, 100 - i * 12))
        s.blit(line, (0, FLOOR + i))
    # grube rury w otulinie
    R(s, (120, 116, 104), (0, 24, w, 10))
    for x in range(0, w, 12):
        L(s, (96, 92, 82), (x, 24), (x + 4, 34))
    R(s, (70, 70, 70), (0, 38, w, 4))
    # kable od skrzynki do siódemki
    wire(s, [(434, 160), (434, 50), (440, 46), (880, 46), (884, 50), (884, 150)], (36, 30, 28))
    wire(s, [(436, 160), (436, 52), (442, 49), (878, 49)], (60, 30, 26))
    for x in range(460, 880, 60):
        R(s, (90, 90, 86), (x, 44, 3, 6))
    # komórki lokatorskie z drewnianych listew
    for x0, x1 in ((520, 640), (700, 850)):
        R(s, (30, 26, 24), (x0, 70, x1 - x0, FLOOR - 70))
        for x in range(x0, x1, 7):
            R(s, (110, 86, 58), (x, 70, 4, FLOOR - 70))
            L(s, (130, 104, 70), (x, 70), (x, FLOOR))
        R(s, (100, 78, 52), (x0, 70, x1 - x0, 4))
        R(s, (100, 78, 52), (x0, 140, x1 - x0, 4))
        # rupiecie za listwami
        for jx in range(x0 + 10, x1 - 20, 26):
            R(s, (60, 70, 60), (jx, 200, 12, 18))
            pygame.draw.circle(s, (80, 80, 76), (jx + 18, 206), 8, 2)
    # tabliczka ZAKAZ WSTĘPU nad siódemką
    R(s, (200, 190, 160), (856, 118, 82, 15))
    pygame.draw.rect(s, (150, 30, 26), (856, 118, 82, 15), 1)
    text(s, "ZAKAZ WSTĘPU", (860, 119), (150, 30, 26), 10)
    text(s, "7", (890, 84), (200, 196, 180), 20)
    for door in d["doors"]:
        door_frame(s, door["x"], (60, 56, 54))
    for lp in d.get("lamps", []):
        lamp(s, lp["x"], lp["y"], "cage")
    return s


def bg_pokoj7(d):
    w = d["width"]
    s = surf(w, 270, (0, 0, 0))
    wallpaper(s, 0, w, 22, FLOOR, (112, 112, 120), (130, 120, 90), 81, 18)
    rng = random.Random(82)
    for _ in range(10):  # odklejona tapeta
        x = rng.randrange(w - 30)
        y = rng.randrange(40, 180)
        pygame.draw.polygon(s, (80, 76, 70), [(x, y), (x + rng.randint(10, 30), y), (x + 6, y + rng.randint(10, 40))])
    for k in range(6):  # kreski odliczania dni
        x0 = 200 + k * 16
        for i in range(4):
            L(s, (60, 56, 60), (x0 + i * 3, 110), (x0 + i * 3, 124))
        L(s, (60, 56, 60), (x0 - 1, 122), (x0 + 11, 112))
    ceiling(s, w, (96, 94, 96), seed=83)
    floor_planks(s, w, (84, 66, 52), seed=84)
    baseboard(s, w, (60, 48, 40))
    # zabite okienko
    R(s, (20, 22, 30), (250, 54, 46, 30))
    for y in (58, 68, 78):
        pygame.draw.line(s, (90, 70, 50), (246, y), (300, y + 2), 4)
    # miś na podłodze i ogarki
    pygame.draw.circle(s, (130, 96, 60), (430, 210), 8)
    pygame.draw.circle(s, (130, 96, 60), (430, 198), 6)
    pygame.draw.circle(s, (130, 96, 60), (425, 193), 2)
    pygame.draw.circle(s, (130, 96, 60), (435, 193), 2)
    P(s, (20, 20, 20), 428, 197)
    for cx in (180, 194, 456):
        R(s, (200, 194, 170), (cx, 212, 4, 8))
        stain(s, cx - 6, 216, 16, 6, (200, 194, 170), 120, cx)
    stain(s, 0, 22, 120, 150, (40, 30, 30), 90, 85)
    stain(s, 380, 22, 100, 120, (40, 30, 30), 80, 86)
    for door in d["doors"]:
        door_frame(s, door["x"], (50, 46, 46))
    return s


BG = {"mieszkanie": bg_mieszkanie, "klatka": bg_klatka, "sasiadka": bg_sasiadka, "lazienka": bg_lazienka,
      "pralnia": bg_pralnia, "piwnica": bg_piwnica, "pokoj7": bg_pokoj7}


# --------------------------------------------------------------------------------------------
# postacie
# --------------------------------------------------------------------------------------------

SKIN = (206, 176, 156)
COAT = (70, 78, 70)
HAT = (110, 44, 42)
SCARF = (160, 70, 56)
PANTS = (46, 50, 64)
BOOT = (36, 30, 28)
HAIR = (54, 42, 34)
TORCH = (80, 84, 90)


def leg(s, hip, foot, color, width=4):
    L(s, color, hip, foot, width)
    R(s, BOOT, (foot[0] - 2, foot[1] - 1, 7, 3))


def person(kind: str, phase: float = 0.0) -> pygame.Surface:
    """Gracz 32x56, przodem w prawo. kind: idle, walk, hide, idle_dark."""
    s = surf(32, 56)
    cx = 15
    bob = 0
    if kind == "walk":
        bob = int(abs(math.sin(phase * math.pi * 2)) * 1.2)
    breathe = 1 if (kind in ("idle", "idle_dark") and phase > 0.5) else 0
    top = 4 + bob
    if kind == "hide":
        top += 10
    # nogi
    hip_y = top + 32
    if kind == "walk":
        sw = math.sin(phase * math.pi * 2)
        leg(s, (cx - 1, hip_y), (cx - 1 - int(sw * 6), 53), shade(PANTS, 0.75))
        leg(s, (cx + 1, hip_y), (cx + 1 + int(sw * 6), 53), PANTS)
    elif kind == "hide":
        leg(s, (cx, hip_y), (cx + 6, hip_y + 6), PANTS)
        leg(s, (cx + 6, hip_y + 6), (cx + 2, 53), PANTS)
    else:
        leg(s, (cx - 2, hip_y), (cx - 3, 53), shade(PANTS, 0.8))
        leg(s, (cx + 2, hip_y), (cx + 2, 53), PANTS)
    # płaszcz
    body = [(cx - 6, top + 13 + breathe), (cx + 6, top + 13 + breathe), (cx + 8, top + 36), (cx - 7, top + 37)]
    pygame.draw.polygon(s, COAT, body)
    L(s, shade(COAT, 1.25), (cx + 5, top + 14), (cx + 7, top + 35))
    L(s, shade(COAT, 0.7), (cx - 5, top + 15), (cx - 6, top + 36))
    for by in (top + 20, top + 26, top + 32):
        P(s, (40, 40, 36), cx + 3, by)
    R(s, shade(COAT, 0.75), (cx - 6, top + 28, 14, 2))  # pasek
    # szalik
    R(s, SCARF, (cx - 5, top + 11, 11, 4))
    R(s, SCARF, (cx - 5, top + 14, 3, 8))
    P(s, shade(SCARF, 1.3), cx + 3, top + 12)
    # głowa
    R(s, SKIN, (cx - 3, top + 3, 9, 9))
    R(s, HAIR, (cx - 4, top + 5, 3, 7))
    P(s, (40, 30, 30), cx + 3, top + 7)  # oko
    P(s, shade(SKIN, 0.85), cx + 5, top + 9)
    P(s, (170, 120, 110), cx + 3, top + 10)
    # czapka
    R(s, HAT, (cx - 4, top, 10, 5))
    R(s, shade(HAT, 1.2), (cx - 4, top + 4, 10, 2))
    P(s, shade(HAT, 1.4), cx - 2, top - 1)
    P(s, shade(HAT, 1.4), cx - 1, top - 1)
    # ręce
    sh = (cx + 2, top + 16)
    if kind in ("idle", "walk"):
        sway = int(math.sin(phase * math.pi * 2) * 1) if kind == "walk" else 0
        hand = (cx + 10, top + 21 + sway)
        L(s, shade(COAT, 0.9), sh, hand, 3)
        R(s, TORCH, (hand[0], hand[1] - 2, 6, 4))
        R(s, (200, 200, 180), (hand[0] + 5, hand[1] - 2, 1, 4))
        P(s, SKIN, hand[0], hand[1])
    elif kind == "idle_dark":
        hand = (cx + 4, top + 30)
        L(s, shade(COAT, 0.9), sh, hand, 3)
        R(s, TORCH, (hand[0] - 1, hand[1], 4, 6))
        P(s, SKIN, hand[0], hand[1])
    elif kind == "hide":
        L(s, shade(COAT, 0.9), sh, (cx + 7, top + 26), 3)
    # tylna ręka
    if kind == "walk":
        sw = math.sin(phase * math.pi * 2)
        L(s, shade(COAT, 0.6), (cx - 3, top + 16), (cx - 3 - int(sw * 4), top + 30), 3)
    return outline(s)


def player_sheet() -> pygame.Surface:
    frames = [person("idle", 0.0), person("idle", 0.9)]
    frames += [person("walk", i / 6) for i in range(6)]
    frames += [person("hide")]
    frames += [person("idle_dark", 0.0), person("idle_dark", 0.9)]
    sheet = surf(32 * len(frames), 56)
    for i, f in enumerate(frames):
        sheet.blit(f, (i * 32, 0))
    return sheet


GOWN = (214, 218, 226)
GOWN_D = (160, 166, 182)
PALE = (226, 228, 234)
BLACK = (14, 12, 18)


def widmo(kind: str, phase: float = 0.0) -> pygame.Surface:
    """Widmo 40x64, przodem w prawo: wysoka, chuda postać w koszuli nocnej, twarz zasłonięta włosami."""
    s = surf(40, 64)
    cx = 18
    sway = math.sin(phase * math.pi * 2)
    tilt = int(round(sway * 1.2)) if kind == "idle" else 0
    lean = 2 if kind == "walk" else (3 if kind == "reach" else 0)
    arm = (150, 156, 176)
    # koszula nocna: wąskie ramiona, rozszerza się do kostek, brudny rąbek
    hem = int(round(sway * 2)) if kind == "walk" else int(round(sway * 0.6))
    gown = [(cx - 3 + lean, 18), (cx + 4 + lean, 18), (cx + 6 + hem, 40), (cx + 8 + hem, 58),
            (cx - 7 + hem, 59), (cx - 5 + lean // 2, 40)]
    pygame.draw.polygon(s, GOWN, gown)
    L(s, GOWN_D, (cx - 2 + lean, 20), (cx - 6 + hem, 57))
    L(s, GOWN_D, (cx + 2 + lean, 24), (cx + 1 + hem, 57))
    L(s, shade(GOWN, 1.05), (cx + 4 + lean, 20), (cx + 7 + hem, 56))
    for x in range(cx - 7 + hem, cx + 9 + hem):
        P(s, (120, 112, 108) if x % 3 else GOWN_D, x, 58 + (x % 2))
    # stopy, bose
    if kind == "walk":
        R(s, PALE, (cx - 3 + int(sway * 4), 59, 5, 2))
        R(s, shade(PALE, 0.8), (cx + 1 - int(sway * 4), 59, 4, 2))
    else:
        R(s, PALE, (cx - 4, 60, 4, 2))
        R(s, PALE, (cx + 2, 60, 5, 2))
    # długa szyja i głowa
    hx = cx + lean + tilt
    R(s, shade(PALE, 0.9), (hx, 12, 3, 7))
    R(s, PALE, (hx - 2, 3, 8, 10))
    # włosy: czarne, długie, pasma zasłaniają twarz
    pygame.draw.polygon(s, BLACK, [(hx - 4, 2), (hx + 2, 0), (hx + 7, 3), (hx + 7, 8), (hx - 1, 6), (hx - 3, 8)])
    pygame.draw.polygon(s, BLACK, [(hx - 4, 3), (hx - 1, 6), (hx - 1, 22), (hx - 3, 34), (hx - 6, 30), (hx - 6, 12)])
    for i, (sx, length) in enumerate(((hx + 1, 20), (hx + 3, 24), (hx + 5, 16), (hx + 6, 13))):
        L(s, BLACK, (sx, 5), (sx + (i % 2), 5 + length))
    P(s, (90, 10, 10), hx + 4, 9)  # oko między pasmami
    P(s, shade(PALE, 0.7), hx + 2, 12)
    # ręce: chude, za długie
    if kind == "reach":
        ext = phase
        hand = (cx + 7 + lean + int(ext * 14), 24 - int(ext * 6))
        L(s, arm, (cx + 3 + lean, 19), hand, 2)
        for f in range(4):
            L(s, arm, hand, (hand[0] + 3 + (f % 2), hand[1] - 3 + f * 2))
        L(s, shade(arm, 0.8), (cx - 2 + lean, 19), (cx - 1 + int(ext * 6), 44 - int(ext * 10)), 2)
    else:
        sw = sway * (2 if kind == "walk" else 0.6)
        for side, col in ((-1, shade(arm, 0.8)), (1, arm)):
            top = (cx + side * 3 + lean, 19)
            hand = (cx + side * 5 + int(sw * side), 47)
            L(s, col, top, hand, 2)
            for f in range(3):
                L(s, col, hand, (hand[0] - 1 + f, hand[1] + 4))
    return outline(s, (6, 6, 10))


def entity_sheet() -> pygame.Surface:
    frames = [widmo("idle", i / 4) for i in range(4)]
    frames += [widmo("walk", i / 6) for i in range(6)]
    frames += [widmo("reach", i / 2) for i in range(3)]
    sheet = surf(40 * len(frames), 64)
    for i, f in enumerate(frames):
        sheet.blit(f, (i * 40, 0))
    return sheet


def jumpscare_face() -> pygame.Surface:
    """Twarz Widma z bliska do jumpscare'a: 2 klatki 120x136 (usta otwarte / szerzej, oko jaśniej)."""
    frames = []
    for k in range(2):
        s = surf(120, 136)
        rnd = random.Random(77)
        cx = 60
        # włosy z tyłu: czarna masa szersza niż twarz, postrzępiony dół
        pts = [(cx - 50, 136), (cx - 54, 70), (cx - 44, 20), (cx - 20, 2), (cx + 18, 0), (cx + 44, 16),
               (cx + 54, 66), (cx + 50, 136)]
        pygame.draw.polygon(s, BLACK, pts)
        # twarz: wydłużony owal, cieniowany ku brzegom
        for y in range(26, 124):
            v = (y - 26) / 98
            half = int(27 * math.sqrt(max(0.0, 1 - (2 * v - 0.9) ** 2)) + 3 * (1 - v))
            for x in range(cx - half, cx + half + 1):
                edge = abs(x - cx) / max(1, half)
                c = shade(PALE, 1.0 - 0.45 * edge ** 2 - 0.12 * v)
                if 0.52 < v < 0.78 and 0.42 < edge < 0.82 and (x + y) % 2 == 0:  # zapadnięte policzki
                    c = shade(c, 0.8)
                P(s, c, x, y)
        # oczodoły: czarne, wielkie; w prawym czerwona źrenica
        jaw = 4 * k
        for ex, ey, w, h in ((cx - 15, 58, 16, 13), (cx + 14, 57, 17, 14)):
            pygame.draw.ellipse(s, (40, 34, 40), (ex - w // 2 - 2, ey - h // 2 - 2, w + 4, h + 4))
            pygame.draw.ellipse(s, (6, 4, 8), (ex - w // 2, ey - h // 2, w, h))
        red = (150, 14, 14) if k == 0 else (220, 26, 22)
        R(s, red, (cx + 13, 56, 4, 4))
        P(s, (255, 120, 110), cx + 14, 56)
        P(s, shade(red, 0.6), cx - 15, 59)
        # czarne łzy spod oczu
        for tx, ln in ((cx - 18, 26), (cx - 12, 18), (cx + 11, 22), (cx + 18, 30)):
            L(s, (30, 24, 30), (tx, 64), (tx + rnd.choice((-1, 0, 1)), 64 + ln))
        # nos: dwie szczeliny
        P(s, shade(PALE, 0.5), cx - 2, 76)
        P(s, shade(PALE, 0.5), cx + 2, 76)
        # usta: rozwarte za szeroko, ciemna studnia, szare zęby u góry
        mouth = pygame.Rect(cx - 10 - k * 2, 88, 20 + k * 4, 24 + jaw)
        pygame.draw.ellipse(s, (60, 30, 34), mouth.inflate(4, 4))
        pygame.draw.ellipse(s, (8, 4, 8), mouth)
        for tx in range(mouth.x + 3, mouth.right - 3, 3):
            R(s, (150, 146, 140), (tx, mouth.y + 2, 2, 3))
        for tx in range(mouth.x + 5, mouth.right - 5, 3):
            R(s, (110, 104, 100), (tx, mouth.bottom - 5, 2, 2))
        # pasma włosów na twarzy (lewe oko prawie zasłonięte)
        for sx, ex, top in ((cx - 26, cx - 24, 18), (cx - 21, cx - 14, 14), (cx - 16, cx - 9, 12),
                            (cx - 9, cx - 6, 16), (cx + 22, cx + 27, 16), (cx + 27, cx + 31, 20)):
            L(s, BLACK, (sx, top), (ex, 126 - rnd.randint(0, 30)), 2)
        L(s, BLACK, (cx + 6, 14), (cx + 8, 48))
        frames.append(outline(s, (6, 6, 10)))
    return sheet(frames)


# --------------------------------------------------------------------------------------------
# rekwizyty
# --------------------------------------------------------------------------------------------

def sheet(frames):
    w, h = frames[0].get_size()
    out = surf(w * len(frames), h)
    for i, f in enumerate(frames):
        out.blit(f, (i * w, 0))
    return out


def door(color=(110, 82, 58), number=None, ajar=False, metal=False, seven=False):
    frames = []
    for state in (0, 1):
        s = surf(32, 64)
        if state == 1 or ajar and state == 0:
            R(s, (6, 6, 8), (0, 0, 32, 64))
        if state == 0 and not ajar:
            noise_fill(s, (0, 0, 32, 64), color, 5, 7 + hash(str(color)) % 100)
            if metal:
                for y in (6, 30, 54):
                    L(s, shade(color, 1.3), (1, y), (30, y))
                for x in (3, 28):
                    for y in range(4, 62, 10):
                        P(s, shade(color, 0.6), x, y)
            else:
                pygame.draw.rect(s, shade(color, 0.75), (4, 4, 24, 26), 1)
                pygame.draw.rect(s, shade(color, 0.75), (4, 34, 24, 26), 1)
                # obicie z dermy (pikowane)
                if color[0] > color[2] + 20:
                    for y in range(8, 60, 8):
                        for x in range(8, 28, 8):
                            P(s, shade(color, 0.65), x, y)
            pygame.draw.rect(s, shade(color, 0.5), (0, 0, 32, 64), 1)
            R(s, (180, 170, 130), (25, 32, 4, 2))  # klamka
            R(s, (140, 130, 100), (26, 36, 2, 3))
            if number:
                R(s, (190, 180, 150), (12, 10, 8, 9))
                text(s, number, (13, 8), (40, 36, 30), 10)
            if seven:
                text(s, "7", (9, 6), (190, 40, 36), 20)
                R(s, (40, 40, 44), (22, 22, 8, 12))  # elektrozamek
                pygame.draw.rect(s, (90, 90, 90), (22, 22, 8, 12), 1)
                for k in range(8):  # zadrapania
                    L(s, shade(color, 1.4), (4 + k * 3, 40 + (k % 3) * 4), (6 + k * 3, 52 + (k % 2) * 3))
        elif ajar and state == 0:
            pygame.draw.polygon(s, color, [(0, 0), (8, 3), (8, 61), (0, 64)])
            L(s, shade(color, 1.3), (8, 3), (8, 61))
            for y in range(10, 60, 6):  # smuga szarości w szparze
                P(s, (40, 40, 44), 10, y)
        else:
            pygame.draw.polygon(s, shade(color, 0.8), [(0, 0), (5, 2), (5, 62), (0, 64)])
        frames.append(s)
    return sheet(frames)


def stairs(down=True):
    frames = []
    for state in (0, 1):
        s = surf(32, 64)
        R(s, (10, 10, 12), (0, 0, 32, 64))
        for i in range(8):
            y = 20 + i * 6 if down else 58 - i * 6
            col = shade((100, 98, 92), 1.0 - i * 0.1) if down else shade((100, 98, 92), 0.4 + i * 0.08)
            R(s, col, (0, y, 32, 3))
            L(s, shade(col, 1.3), (0, y), (31, y))
        L(s, (70, 54, 40), (0, 8 if down else 50), (31, 40 if down else 10), 2)
        if state == 1:
            R(s, (0, 0, 0, 200), (0, 0, 32, 64))
        frames.append(s)
    return sheet(frames)


def wardrobe(color=(112, 80, 54), w=40, h=72, mirror=False):
    frames = []
    for state in (0, 1):
        s = surf(w, h)
        noise_fill(s, (0, 4, w, h - 4), color, 5, 91)
        R(s, shade(color, 1.2), (0, 0, w, 5))
        L(s, shade(color, 0.6), (w // 2, 6), (w // 2, h - 6))
        pygame.draw.rect(s, shade(color, 0.7), (3, 8, w // 2 - 5, h - 18), 1)
        pygame.draw.rect(s, shade(color, 0.7), (w // 2 + 2, 8, w // 2 - 5, h - 18), 1)
        if mirror:
            R(s, (120, 136, 140), (w // 2 + 4, 12, w // 2 - 9, h - 28))
            L(s, (180, 196, 200), (w // 2 + 6, 14), (w - 8, 30))
        R(s, (190, 170, 120), (w // 2 - 3, h // 2, 2, 5))
        R(s, (190, 170, 120), (w // 2 + 1, h // 2, 2, 5))
        R(s, shade(color, 0.5), (2, h - 6, w - 4, 6))
        R(s, shade(color, 0.4), (2, h - 2, 4, 2))
        R(s, shade(color, 0.4), (w - 6, h - 2, 4, 2))
        if state == 1:  # uchylone, w szparze ciemność (i ktoś)
            R(s, (6, 6, 8), (w // 2 - 3, 8, 6, h - 16))
            P(s, (200, 200, 190), w // 2, 26)
        frames.append(s)
    return sheet(frames)


def curtain(color=(120, 50, 46), shower=False):
    frames = []
    for state in (0, 1):
        s = surf(40, 72)
        L(s, (150, 150, 140), (0, 1), (39, 1), 2)
        for x in range(0, 40, 4):
            col = shade(color, 0.8 + 0.25 * math.sin(x * 0.9))
            R(s, col, (x, 3, 4, 69 - (x % 8 == 0) * 2))
            P(s, (180, 176, 160), x + 1, 2)
        if shower:
            for y in range(10, 70, 12):
                for x in range(2, 40, 8):
                    pygame.draw.circle(s, shade(color, 1.2), (x + (y // 12 % 2) * 4, y), 2, 1)
        if state == 1:
            pygame.draw.polygon(s, (8, 8, 10), [(18, 4), (22, 4), (24, 70), (16, 70)])
            P(s, (200, 200, 190), 20, 24)
        frames.append(s)
    return sheet(frames)


def mailboxes():
    frames = []
    for state in (0, 1):
        s = surf(40, 72)
        R(s, (8, 8, 10), (0, 30, 40, 42))  # wnęka
        noise_fill(s, (0, 0, 40, 30), (90, 100, 96), 5, 93)
        for i in range(3):
            for j in range(2):
                bx, by = 2 + i * 12, 2 + j * 13
                R(s, (120, 130, 124), (bx, by, 11, 12))
                L(s, (60, 60, 58), (bx + 2, by + 3), (bx + 8, by + 3))
                P(s, (180, 170, 130), bx + 9, by + 8)
        R(s, (70, 76, 72), (0, 28, 40, 3))
        if state == 1:
            P(s, (200, 200, 190), 16, 46)
            P(s, (200, 200, 190), 20, 46)
        frames.append(s)
    return sheet(frames)


def washer_stack():
    frames = []
    for state in (0, 1):
        s = surf(40, 72)
        for i, (y, h) in enumerate(((0, 34), (36, 36))):
            R(s, (166, 170, 166), (2 + i, y, 36, h))
            pygame.draw.rect(s, (110, 114, 110), (2 + i, y, 36, h), 1)
            pygame.draw.circle(s, (60, 66, 70), (20 + i, y + h // 2 + 2), 9)
            pygame.draw.circle(s, (100, 110, 116), (20 + i, y + h // 2 + 2), 6)
            R(s, (90, 90, 90), (6 + i, y + 3, 10, 3))
        stain(s, 0, 10, 40, 40, (120, 80, 50), 90, 94)
        if state == 1:
            R(s, (6, 6, 8), (36, 6, 4, 64))
            P(s, (200, 200, 190), 38, 26)
        frames.append(s)
    return sheet(frames)


def cage():
    frames = []
    for state in (0, 1):
        s = surf(40, 72)
        R(s, (14, 12, 12), (0, 0, 40, 72))
        for x in range(0, 40, 7):
            R(s, (120, 94, 64), (x, 0, 4, 72))
            L(s, (140, 112, 76), (x, 0), (x, 71))
        R(s, (104, 80, 54), (0, 30, 40, 4))
        R(s, (70, 70, 70), (32, 34, 5, 8))  # kłódka
        pygame.draw.circle(s, (90, 90, 90), (34, 33), 3, 1)
        if state == 1:
            P(s, (200, 200, 190), 18, 22)
            P(s, (200, 200, 190), 21, 22)
        frames.append(s)
    return sheet(frames)


def mirror_prop():
    frames = []
    for state in (0, 1):
        s = surf(32, 48)
        R(s, (150, 140, 110), (0, 0, 32, 44))
        R(s, (40, 50, 56), (3, 3, 26, 37))
        L(s, (90, 110, 120), (6, 6), (12, 14))
        L(s, (90, 110, 120), (20, 6), (27, 16))
        R(s, (170, 170, 162), (8, 44, 16, 4))  # półka
        if state == 1:
            L(s, (150, 160, 170), (4, 30), (26, 12))
        frames.append(s)
    return sheet(frames)


def radio_prop():
    frames = []
    for state in (0, 1):
        s = surf(24, 16)
        R(s, (86, 60, 42), (0, 2, 24, 14))
        pygame.draw.rect(s, (60, 40, 28), (0, 2, 24, 14), 1)
        for y in range(5, 14, 2):
            L(s, (60, 46, 36), (2, y), (11, y))
        R(s, (190, 170, 110) if state else (120, 110, 80), (13, 5, 9, 4))
        P(s, (40, 40, 40), 16 + state * 2, 6)
        pygame.draw.circle(s, (50, 40, 30), (15, 12), 2)
        pygame.draw.circle(s, (50, 40, 30), (20, 12), 2)
        L(s, (100, 100, 100), (20, 2), (23, 0))
        frames.append(s)
    return sheet(frames)


def dresser():
    frames = []
    for state in (0, 1):
        s = surf(44, 34)
        noise_fill(s, (0, 2, 44, 32), (104, 74, 50), 5, 95)
        R(s, (130, 94, 64), (0, 0, 44, 3))
        for i in range(3):
            y = 5 + i * 9 + (3 if state and i == 1 else 0)
            R(s, (90, 64, 44), (3, y, 38, 8))
            pygame.draw.rect(s, (70, 50, 34), (3, y, 38, 8), 1)
            R(s, (190, 170, 120), (20, y + 3, 4, 2))
        if state:
            R(s, (8, 8, 8), (3, 14, 38, 3))
        # serwetka i lampka
        R(s, (210, 206, 196), (8, 0, 16, 2))
        frames.append(s)
    return sheet(frames)


def basket():
    frames = []
    for state in (0, 1):
        s = surf(28, 24)
        pygame.draw.polygon(s, (150, 120, 80), [(2, 6), (26, 6), (23, 24), (5, 24)])
        for y in range(8, 24, 3):
            L(s, (110, 86, 56), (4, y), (24, y))
        for x in range(6, 24, 4):
            L(s, (120, 94, 62), (x, 7), (x, 23))
        if not state:
            pygame.draw.ellipse(s, (170, 176, 180), (3, 0, 22, 10))
            pygame.draw.ellipse(s, (150, 140, 160), (8, 2, 10, 6))
        frames.append(s)
    return sheet(frames)


def chest():
    frames = []
    for state in (0, 1):
        s = surf(36, 24)
        noise_fill(s, (0, 8, 36, 16), (96, 70, 46), 6, 96)
        for x in (4, 31):
            R(s, (70, 70, 70), (x, 8, 2, 16))
        if state:
            pygame.draw.polygon(s, (86, 62, 40), [(0, 8), (36, 8), (32, 0), (4, 0)])
            R(s, (10, 10, 10), (2, 8, 32, 3))
        else:
            R(s, (110, 80, 52), (0, 4, 36, 6))
            R(s, (80, 80, 80), (16, 8, 4, 5))
        frames.append(s)
    return sheet(frames)


def sink_cabinet():
    frames = []
    for state in (0, 1):
        s = surf(40, 32)
        R(s, (196, 196, 188), (2, 0, 36, 32))
        pygame.draw.rect(s, (140, 140, 132), (2, 0, 36, 32), 1)
        L(s, (140, 140, 132), (20, 2), (20, 30))
        R(s, (150, 150, 140), (16, 14, 2, 4))
        R(s, (150, 150, 140), (22, 14, 2, 4))
        if state:
            R(s, (10, 10, 12), (3, 2, 17, 28))
            L(s, (120, 120, 116), (12, 2), (12, 20), 2)
        frames.append(s)
    return sheet(frames)


def fusebox_prop():
    frames = []
    for state in (0, 1):  # 0: puste gniazda, 1: bezpieczniki w środku
        s = surf(32, 40)
        R(s, (110, 116, 110), (0, 0, 32, 40))
        pygame.draw.rect(s, (70, 74, 70), (0, 0, 32, 40), 1)
        R(s, (40, 42, 40), (3, 8, 26, 26))
        cols = ((214, 182, 58), (196, 58, 52), (60, 104, 196))
        for i in range(3):
            R(s, (200, 196, 180), (6 + i * 8, 12, 5, 18))
            if state:
                R(s, cols[i], (7 + i * 8, 14, 3, 14))
            else:
                R(s, (20, 20, 20), (7 + i * 8, 14, 3, 14))
        R(s, (200, 170, 40), (4, 2, 24, 5))
        pygame.draw.polygon(s, (20, 20, 20), [(16, 2), (13, 7), (17, 5), (15, 9)])
        R(s, (150, 40, 34), (27, 30, 4, 8))
        frames.append(s)
    return sheet(frames)


def codelock():
    s = surf(24, 32)
    R(s, (60, 64, 60), (0, 0, 24, 32))
    pygame.draw.rect(s, (110, 114, 106), (0, 0, 24, 32), 1)
    R(s, (12, 20, 12), (3, 3, 18, 6))
    for i in range(12):
        x, y = 4 + (i % 3) * 6, 12 + (i // 3) * 5
        R(s, (160, 160, 150), (x, y, 4, 3))
    return s


def window_prop(w=40, h=52):
    s = surf(w, h)
    frame = (190, 186, 176)
    pygame.draw.rect(s, frame, (0, 0, w, h), 3)
    L(s, frame, (w // 2, 0), (w // 2, h), 2)
    L(s, frame, (0, h // 3), (w, h // 3), 2)
    pygame.draw.rect(s, shade(frame, 0.6), (0, 0, w, h), 1)
    R(s, shade(frame, 0.8), (-2 if w > 30 else 0, h - 3, w + 4, 3))
    # szron w rogach (półprzezroczysty)
    rng = random.Random(w * h)
    for corner in ((3, h - 4), (w - 4, h - 4), (3, 3), (w - 4, 3)):
        for _ in range(40):
            dx, dy = rng.randint(0, 9), rng.randint(0, 9)
            x = corner[0] + (dx if corner[0] < w / 2 else -dx)
            y = corner[1] + (dy if corner[1] < h / 2 else -dy)
            if 0 <= x < w and 0 <= y < h and s.get_at((x, y)).a == 0:
                s.set_at((x, y), (220, 230, 240, max(40, 190 - (dx + dy) * 14)))
    return s


def bed(with_kasia=True):
    s = surf(64, 34)
    R(s, (70, 70, 74), (0, 4, 4, 30))
    R(s, (70, 70, 74), (60, 12, 4, 22))
    for x in range(1, 4):
        P(s, (110, 110, 116), x, 6)
    R(s, (60, 60, 64), (0, 22, 64, 4))
    R(s, (150, 146, 136), (4, 16, 56, 7))
    pygame.draw.ellipse(s, (200, 196, 186), (5, 10, 16, 9))
    if with_kasia:  # zwinięta postać pod kocem
        pygame.draw.ellipse(s, (110, 96, 120), (14, 6, 40, 16))
        L(s, (90, 76, 100), (20, 12), (48, 12))
        R(s, (54, 42, 34), (10, 9, 6, 6))  # włosy na poduszce
    else:
        R(s, (110, 96, 120), (20, 14, 38, 8))
    for x in (2, 60):
        R(s, (50, 50, 54), (x, 30, 3, 4))
    return s


def small_props():
    out = {}
    s = surf(22, 18)
    R(s, (120, 100, 60), (0, 0, 22, 18))
    R(s, (170, 170, 160), (2, 2, 18, 14))
    R(s, (120, 130, 140), (3, 3, 16, 7))
    R(s, (60, 60, 60), (6, 9, 3, 5))
    R(s, (80, 40, 40), (11, 10, 3, 4))
    P(s, (20, 20, 20), 17, 8)
    P(s, (20, 20, 20), 17, 9)
    out["obj_zdjecie"] = s
    s = surf(8, 8)
    R(s, (190, 60, 50), (1, 2, 5, 6))
    R(s, (230, 220, 210), (1, 2, 5, 1))
    pygame.draw.circle(s, (190, 60, 50), (6, 5), 2, 1)
    P(s, (230, 230, 220), 3, 5)
    out["obj_kubek"] = s
    s = surf(18, 22)
    R(s, (214, 208, 190), (1, 1, 16, 20))
    text(s, "!!!", (4, 0), (150, 30, 26), 10)
    for y in range(9, 20, 2):
        L(s, (110, 110, 110), (3, y), (14, y))
    P(s, (180, 40, 40), 9, 1)
    out["obj_ogloszenie"] = s
    s = surf(24, 30)
    R(s, (60, 64, 60), (0, 0, 24, 30))
    R(s, (200, 200, 190), (3, 3, 18, 12))
    pygame.draw.circle(s, (40, 40, 40), (12, 9), 4, 1)
    R(s, (20, 20, 20), (5, 17, 14, 4))
    for x in range(6, 18, 3):
        P(s, (200, 200, 200), x, 18)
    L(s, (30, 30, 30), (12, 30), (12, 26), 2)
    out["obj_licznik"] = s
    s = surf(20, 14)
    pygame.draw.polygon(s, (50, 50, 52), [(2, 6), (18, 6), (19, 14), (1, 14)])
    pygame.draw.circle(s, (200, 196, 180), (10, 10), 3, 1)
    R(s, (40, 40, 42), (0, 2, 20, 3))
    R(s, (40, 40, 42), (0, 0, 3, 4))
    R(s, (40, 40, 42), (17, 0, 3, 4))
    out["obj_telefon"] = s
    s = surf(16, 24)
    R(s, (230, 226, 214), (0, 2, 16, 22))
    R(s, (160, 40, 36), (0, 2, 16, 5))
    P(s, (60, 60, 60), 7, 0)
    P(s, (60, 60, 60), 8, 1)
    for i in range(20):
        x, y = 2 + (i % 5) * 3, 9 + (i // 5) * 3
        P(s, (90, 90, 90), x, y)
    pygame.draw.circle(s, (210, 30, 30), (8, 15), 2, 1)
    out["prop_calendar"] = s
    s = surf(30, 40)
    pygame.draw.ellipse(s, (170, 176, 170), (0, 0, 30, 10))
    R(s, (170, 176, 170), (0, 5, 30, 30))
    pygame.draw.ellipse(s, (60, 66, 70), (4, 1, 22, 7))
    R(s, (120, 124, 120), (2, 35, 4, 5))
    R(s, (120, 124, 120), (24, 35, 4, 5))
    text(s, "Frania", (2, 14), (70, 70, 70), 10)
    out["obj_frania"] = s
    s = surf(26, 22)
    rng = random.Random(97)
    for k in range(5):
        x0 = 2 + k * 5
        L(s, (60, 46, 40), (x0, 2 + rng.randint(0, 3)), (x0 + 1, 19 - rng.randint(0, 3)))
    L(s, (60, 46, 40), (0, 14), (25, 6))
    text(s, "WHS", (5, 10), (70, 54, 44), 10)
    out["obj_naciecia"] = s
    s = surf(44, 30)
    for i, (x, col) in enumerate(((0, (220, 214, 196)), (23, (214, 208, 186)))):
        R(s, col, (x, i * 2, 21, 26))
        for fx in (x + 5, x + 11):  # postacie trzymające się za ręce
            pygame.draw.circle(s, (200, 60, 50) if fx < x + 8 else (60, 80, 180), (fx, 8 + i * 2), 2)
            L(s, (40, 40, 40), (fx, 10 + i * 2), (fx, 17 + i * 2))
        L(s, (40, 40, 40), (x + 5, 13 + i * 2), (x + 11, 13 + i * 2))
        R(s, (14, 12, 14), (x + 14, 6 + i * 2, 5, 14))
    out["obj_rysunki"] = s
    out["obj_okno"] = window_prop()
    out["obj_okienko"] = window_prop(40, 22)
    return out


def items():
    out = {}
    s = surf(16, 16)
    R(s, (60, 90, 160), (2, 5, 12, 9))
    R(s, (190, 60, 50), (2, 5, 12, 3))
    R(s, (200, 180, 100), (4, 2, 2, 3))
    R(s, (200, 180, 100), (10, 2, 2, 4))
    text(s, "+", (3, 5), (240, 240, 230), 10)
    out["item_battery"] = outline(s)
    s = surf(16, 16)
    pygame.draw.circle(s, (200, 164, 70), (5, 5), 3, 2)
    L(s, (200, 164, 70), (7, 7), (13, 13), 2)
    P(s, (200, 164, 70), 11, 13)
    P(s, (200, 164, 70), 12, 10)
    for k in range(5):
        P(s, (150, 120, 90), 2 + k, 11 + (k % 2))
    P(s, (230, 230, 220), 13, 3)
    out["item_key_7"] = outline(s)
    for name, col in (("item_fuse_a", (196, 58, 52)), ("item_fuse_b", (60, 104, 196)), ("item_fuse_c", (214, 182, 58))):
        s = surf(16, 16)
        R(s, (220, 216, 200), (3, 5, 10, 6))
        R(s, col, (6, 5, 4, 6))
        R(s, (170, 170, 160), (1, 6, 2, 4))
        R(s, (170, 170, 160), (13, 6, 2, 4))
        out[name] = outline(s)
    s = surf(16, 16)
    pygame.draw.polygon(s, (226, 220, 196), [(3, 3), (12, 2), (13, 13), (4, 14)])
    for y in (6, 8, 10):
        L(s, (120, 120, 140), (5, y), (11, y - 1))
    out["item_note"] = outline(s)
    s = surf(16, 16)
    R(s, (160, 40, 40), (5, 6, 6, 8))
    R(s, (180, 180, 180), (5, 3, 6, 3))
    out["item_lighter"] = outline(s)
    return out


# --------------------------------------------------------------------------------------------
# UI i ekrany
# --------------------------------------------------------------------------------------------

def ui():
    out = {}
    frames = []
    for level in range(5):
        s = surf(24, 10)
        R(s, (190, 190, 180), (0, 0, 21, 10))
        R(s, (20, 20, 22), (1, 1, 19, 8))
        R(s, (190, 190, 180), (21, 3, 3, 4))
        col = [(180, 40, 30), (200, 80, 40), (210, 180, 60), (140, 200, 90), (110, 210, 110)][level]
        for k in range(level):
            R(s, col, (2 + k * 5, 2, 4, 6))
        if level == 0:
            L(s, (200, 50, 40), (3, 2), (17, 7))
        frames.append(s)
    out["hud_battery"] = sheet(frames)
    s = surf(260, 180)
    noise_fill(s, (0, 0, 260, 180), (212, 202, 164), 6, 101, 14)
    for y in range(28, 172, 12):
        L(s, (176, 180, 196), (8, y + 11), (252, y + 11))
    L(s, (196, 130, 120), (10, 0), (10, 180))
    stain(s, 180, 120, 60, 50, (150, 120, 70), 90, 102)
    stain(s, 20, 10, 40, 30, (150, 120, 70), 60, 103)
    rng = random.Random(104)
    for x in range(260):  # postrzępiona krawędź
        for y in range(rng.randint(0, 2)):
            s.set_at((x, 179 - y), (0, 0, 0, 0))
    pygame.draw.rect(s, (150, 140, 110), (0, 0, 260, 180), 1)
    out["note_paper"] = s
    s = surf(440, 58)
    s.fill((12, 12, 16, 235))
    pygame.draw.rect(s, (64, 60, 56), (0, 0, 440, 58), 1)
    pygame.draw.rect(s, (30, 28, 28), (2, 2, 436, 54), 1)
    for x, y in ((4, 4), (435, 4), (4, 53), (435, 53)):
        P(s, (110, 104, 96), x, y)
    out["dialogue_box"] = s
    s = surf(12, 12)
    R(s, (40, 38, 36), (0, 1, 12, 11))
    R(s, (210, 204, 186), (0, 0, 12, 10))
    pygame.draw.rect(s, (120, 116, 106), (0, 0, 12, 10), 1)
    text(s, "E", (3, -2), (30, 28, 26), 10)
    out["prompt_e"] = s
    s = surf(64, 64)
    dither_gradient(s, (0, 0, 64, 64), (10, 14, 30), (40, 46, 70), 105)
    rng = random.Random(106)
    for _ in range(14):
        P(s, (180, 180, 200), rng.randrange(64), rng.randrange(40))
    out["sky_night"] = s
    return out


def title_bg():
    W, H = 480, 270
    s = surf(W, H)
    dither_gradient(s, (0, 0, W, H), (6, 8, 18), (34, 40, 62), 201)
    rng = random.Random(202)
    # bloki w tle
    for i in range(9):
        bw = rng.randint(50, 110)
        bx = rng.randint(-20, W - 20)
        bh = rng.randint(60, 120)
        R(s, (16, 18, 28), (bx, 210 - bh, bw, bh + 60))
        for wy in range(210 - bh + 6, 206, 9):
            for wx in range(bx + 4, bx + bw - 6, 8):
                if rng.random() < 0.04:
                    R(s, (70, 60, 40), (wx, wy, 4, 5))
    # nasz blok
    bx, by, bw = 160, 100, 220
    R(s, (40, 44, 54), (bx, by, bw, 210 - by + 60))
    for x in range(bx, bx + bw, 44):
        L(s, (32, 36, 44), (x, by), (x, 270))
    for y in range(by, 270, 28):
        L(s, (32, 36, 44), (bx, y), (bx + bw, y))
    for row, wy in enumerate(range(by + 10, 214, 28)):
        for col, wx in enumerate(range(bx + 10, bx + bw - 10, 22)):
            R(s, (14, 16, 24), (wx, wy, 9, 11))
            L(s, (60, 64, 76), (wx, wy + 11), (wx + 9, wy + 11))
    R(s, (24, 26, 34), (bx + 96, 188, 24, 26))  # klatka
    text(s, "12", (bx + 6, by + 2), (120, 120, 130), 10)
    # śnieg na ziemi
    pygame.draw.polygon(s, (170, 176, 190), [(0, 214), (W, 208), (W, H), (0, H)])
    noise_fill(s, (0, 216, W, 54), (176, 182, 196), 6, 203, 8)
    for x in range(0, W, 3):
        y = 214 - int(3 * math.sin(x * 0.04)) - (x * 6 // W)
        L(s, (176, 182, 196), (x, y), (x, 216))
    # latarnia (zgaszona) i autobus
    L(s, (20, 20, 24), (110, 214), (110, 140), 2)
    L(s, (20, 20, 24), (110, 140), (124, 136), 2)
    R(s, (60, 70, 70), (380, 196, 76, 22))
    for wx in range(386, 450, 12):
        R(s, (20, 24, 30), (wx, 200, 9, 7))
    pygame.draw.circle(s, (16, 16, 18), (392, 219), 4)
    pygame.draw.circle(s, (16, 16, 18), (444, 219), 4)
    return s


def ending_good():
    W, H = 480, 150
    s = surf(W, H)
    dither_gradient(s, (0, 0, W, H), (10, 12, 24), (60, 66, 90), 301)
    R(s, (30, 34, 44), (300, 20, 160, 130))
    for wy in range(28, 120, 14):
        for wx in range(306, 450, 14):
            R(s, (14, 16, 22), (wx, wy, 7, 8))
    R(s, (200, 160, 90), (370, 110, 20, 26))  # otwarte drzwi klatki ze światłem
    pygame.draw.polygon(s, (170, 176, 190), [(0, 132), (W, 126), (W, H), (0, H)])
    noise_fill(s, (0, 134, W, 16), (176, 182, 196), 5, 302)
    # ślady: dwie pary + trzecia
    for i in range(14):
        x = 360 - i * 18
        P(s, (120, 126, 140), x, 140)
        P(s, (120, 126, 140), x - 6, 143)
        P(s, (120, 126, 140), x + 4, 145)
        P(s, (120, 126, 140), x - 2, 147)
        if i > 3:
            P(s, (60, 60, 70), x + 10, 137)
    # dwie postacie trzymające się za ręce, idą w lewo
    for fx, h, col in ((150, 26, (70, 78, 70)), (164, 20, (110, 96, 120))):
        R(s, col, (fx - 3, 134 - h, 7, h - 6))
        R(s, (206, 176, 156), (fx - 2, 134 - h - 5, 5, 5))
        L(s, (30, 30, 30), (fx - 2, 128), (fx - 2, 135))
        L(s, (30, 30, 30), (fx + 2, 128), (fx + 2, 135))
    L(s, (70, 78, 70), (153, 120), (161, 122))
    pygame.draw.polygon(s, (255, 240, 200), [(146, 118), (60, 104), (60, 134)])  # snop latarki
    # trzecia sylweta, ledwo widoczna
    R(s, (22, 22, 30), (226, 100, 6, 34))
    R(s, (22, 22, 30), (226, 95, 6, 6))
    return s


def ending_bad():
    W, H = 480, 150
    s = surf(W, H)
    noise_fill(s, (0, 0, W, H), (14, 12, 16), 4, 401, 10)
    R(s, (24, 22, 26), (W // 2 - 26, 40, 52, 104))
    pygame.draw.rect(s, (40, 36, 40), (W // 2 - 26, 40, 52, 104), 2)
    text(s, "7", (W // 2 - 6, 50), (120, 30, 26), 20)
    R(s, (60, 50, 50), (W // 2 + 12, 92, 6, 3))
    for k in range(20):
        L(s, (30, 28, 32), (W // 2 - 20 + k * 2, 110 + (k % 3)), (W // 2 - 18 + k * 2, 140))
    return s


# --------------------------------------------------------------------------------------------

# --------------------------------------------------------------------------------------------
# film końcowy: widok z łóżka (pierwsza osoba), trochę dokładniej niż tła gry
# --------------------------------------------------------------------------------------------

def soft_light(s, poly, color, alpha):
    """Plama światła (np. słońce z okna) nakładana addytywnie."""
    layer = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(layer, (*color, alpha), poly)
    small = pygame.transform.smoothscale(layer, (s.get_width() // 4, s.get_height() // 4))
    layer = pygame.transform.smoothscale(small, s.get_size())
    s.blit(layer, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)


def fp_pokoj() -> pygame.Surface:
    """Pokój bohatera widziany z łóżka: okno ze śniegiem w słońcu, drzwi na wprost (x=300, podłoga y=200)."""
    W, H, F = 480, 270, 200
    s = surf(W, H, (0, 0, 0))
    # sufit z lampą
    noise_fill(s, (0, 0, W, 32), (214, 204, 186), 4, 801, 5)
    for y in range(32, 40):
        line = pygame.Surface((W, 1), pygame.SRCALPHA)
        line.fill((60, 40, 20, int(50 * (1 - (y - 32) / 8))))
        s.blit(line, (0, y))
    L(s, (176, 164, 146), (0, 32), (W, 32))
    L(s, (60, 50, 40), (240, 0), (240, 12))
    pygame.draw.polygon(s, (226, 150, 86), [(226, 24), (254, 24), (248, 12), (232, 12)])
    L(s, (250, 196, 130), (226, 24), (254, 24))
    L(s, (176, 108, 60), (232, 12), (248, 12))
    # tapeta: ciepły krem w drobne listki
    noise_fill(s, (0, 33, W, F - 33), (206, 186, 150), 4, 802, 8)
    rng = random.Random(803)
    for x in range(4, W, 12):
        L(s, (198, 178, 142), (x, 33), (x, F))
        for y in range(40 + (x // 12 % 2) * 6, F, 12):
            P(s, (176, 150, 112), x + 6, y)
            P(s, (184, 160, 120), x + 5, y + 1)
            P(s, (184, 160, 120), x + 7, y - 1)
    # lampki na sznurku pod sufitem
    for i, x in enumerate(range(8, W, 18)):
        y = 40 + int(5 * math.sin(i * 1.3) + 5 * abs(math.sin((x - 8) / 90 * math.pi)))
        if i:
            L(s, (90, 70, 50), (x - 18, py), (x, y))
        py = y
        col = ((255, 214, 140), (250, 180, 120), (255, 236, 180))[i % 3]
        pygame.draw.circle(s, shade(col, 0.85), (x, y + 2), 2)
        P(s, (255, 250, 230), x, y + 1)
    # okno: śnieg w słońcu, bloki w oddali
    win = pygame.Rect(36, 58, 116, 96)
    sky = pygame.Surface(win.size)
    for y in range(win.height):
        t = y / win.height
        L(sky, mix((156, 196, 232), (232, 232, 220), t), (0, y), (win.width, y))
    for bx, bw, bh, col in ((4, 30, 38, (150, 160, 180)), (40, 26, 30, (164, 172, 188)), (70, 40, 44, (144, 154, 176))):
        R(sky, col, (bx, win.height - 18 - bh, bw, bh))
        R(sky, (244, 246, 250), (bx - 1, win.height - 20 - bh, bw + 2, 3))
        for wy in range(win.height - 14 - bh, win.height - 22, 6):
            for wx in range(bx + 3, bx + bw - 3, 6):
                R(sky, shade(col, 0.82), (wx, wy, 3, 3))
    R(sky, (238, 240, 244), (0, win.height - 20, win.width, 20))
    for i in range(0, win.width, 7):  # zaspy
        pygame.draw.circle(sky, (248, 250, 252), (i, win.height - 19), 5)
    for tx in (26, 92):  # drzewa w szronie
        L(sky, (110, 96, 90), (tx, win.height - 18), (tx, win.height - 44), 2)
        for k in range(5):
            L(sky, (220, 226, 234), (tx, win.height - 26 - k * 4), (tx + (k % 2 * 2 - 1) * (8 - k), win.height - 32 - k * 4))
    pygame.draw.circle(sky, (255, 250, 226), (98, 14), 9)
    s.blit(sky, win.topleft)
    R(s, (236, 232, 222), (win.x - 5, win.y - 5, win.width + 10, 5))
    R(s, (236, 232, 222), (win.x - 5, win.bottom, win.width + 10, 6))
    R(s, (236, 232, 222), (win.x - 5, win.y, 5, win.height))
    R(s, (236, 232, 222), (win.right, win.y, 5, win.height))
    R(s, (228, 222, 210), (win.centerx - 2, win.y, 4, win.height))
    R(s, (228, 222, 210), (win.x, win.y + 34, win.width, 3))
    R(s, (250, 248, 240), (win.x - 8, win.bottom + 2, win.width + 16, 4))  # parapet
    L(s, (190, 184, 170), (win.x - 8, win.bottom + 6), (win.right + 8, win.bottom + 6))
    pygame.draw.ellipse(s, (180, 92, 62), (win.x + 6, win.bottom - 9, 12, 12))  # doniczka
    for k in range(5):
        L(s, (84, 140, 70), (win.x + 12, win.bottom - 4), (win.x + 6 + k * 3, win.bottom - 16 - (k % 2) * 4), 2)
    # zasłony
    for cx, d in ((win.x - 14, 1), (win.right + 2, -1)):
        pygame.draw.polygon(s, (204, 112, 70), [(cx, 46), (cx + 14, 46), (cx + 14 + d * 2, F - 34), (cx - d * 4, F - 30)])
        for k in range(3):
            L(s, (176, 90, 56), (cx + 3 + k * 4, 48), (cx + 2 + k * 4 + d, F - 32))
    L(s, (120, 90, 60), (win.x - 18, 46), (win.right + 18, 46), 2)
    # kaloryfer ze skarpetkami
    radiator(s, win.x + 22, 168, 72, 24, (232, 228, 216))
    for sx, col in ((win.x + 32, (200, 70, 60)), (win.x + 50, (70, 110, 170)), (win.x + 70, (230, 190, 70))):
        pygame.draw.polygon(s, col, [(sx, 166), (sx + 7, 166), (sx + 7, 182), (sx + 12, 186), (sx + 12, 190), (sx + 2, 190), (sx, 184)])
        R(s, shade(col, 1.25), (sx, 166, 7, 3))
    # plakaty
    R(s, (40, 46, 80), (172, 64, 54, 62))
    for k in range(40):
        P(s, (230, 230, 240), 174 + rng.randrange(50), 66 + rng.randrange(40))
    pygame.draw.circle(s, (224, 150, 80), (199, 92), 11)
    pygame.draw.ellipse(s, (240, 210, 150), (184, 89, 30, 6), 1)
    R(s, (230, 220, 200), (175, 112, 48, 11))
    text(s, "KOSMOS", (177, 111), (60, 50, 80), 10)
    R(s, (230, 226, 214), (356, 52, 40, 30))
    R(s, (120, 170, 120), (359, 55, 34, 18))
    pygame.draw.polygon(s, (90, 130, 90), [(359, 73), (372, 60), (384, 73)])
    for k in range(3):
        L(s, (110, 100, 90), (360, 76 + k * 2), (392 - k * 6, 76 + k * 2))
    # drzwi na wprost (same drzwi rysuje gra jako prop_door)
    R(s, (150, 112, 78), (294, F - 70, 44, 70))
    R(s, (178, 136, 96), (296, F - 68, 40, 68))
    L(s, (206, 164, 120), (296, F - 68), (335, F - 68))
    R(s, (54, 44, 40), (300, F - 64, 32, 64))
    R(s, (230, 220, 200), (342, 120, 6, 9))  # włącznik
    P(s, (150, 140, 120), 345, 123)
    # regał z książkami i grami
    sh = pygame.Rect(388, 88, 78, 112)
    R(s, (128, 88, 58), sh)
    R(s, (98, 66, 44), sh.inflate(-6, -6))
    for k, y in enumerate(range(sh.y + 3, sh.bottom - 4, 27)):
        R(s, (150, 106, 70), (sh.x, y + 24, sh.width, 3))
        x = sh.x + 4
        while x < sh.right - 8:
            bw = rng.randint(3, 6)
            bh = rng.randint(14, 22)
            col = rng.choice(((180, 60, 50), (60, 100, 150), (210, 170, 70), (80, 130, 80), (200, 120, 140), (230, 220, 200)))
            R(s, col, (x, y + 24 - bh, bw, bh))
            L(s, shade(col, 1.3), (x, y + 24 - bh), (x, y + 23))
            x += bw + rng.choice((0, 0, 1))
            if k == 1 and x > sh.x + 40:
                R(s, (40, 60, 120), (x + 2, y + 6, 16, 18))  # pudełko z grą
                R(s, (230, 80, 60), (x + 4, y + 9, 12, 5))
                break
    pygame.draw.circle(s, (90, 150, 80), (sh.x + 60, sh.y - 6), 8)
    R(s, (200, 110, 70), (sh.x + 55, sh.y - 2, 10, 6))
    # podłoga: deski zbiegające się w perspektywie, dywan
    noise_fill(s, (0, F, W, H - F), (176, 124, 78), 6, 804, 6)
    vx, vy = 240, 120
    for k in range(-14, 15):
        x0 = vx + k * 40
        x_at_f = vx + (x0 - vx) * (F - vy) / (H - vy)
        L(s, (140, 96, 58), (int(x_at_f), F), (x0, H))
    for y in (206, 214, 226, 242, 262):
        L(s, (156, 108, 66), (0, y), (W, y))
    R(s, (236, 230, 216), (0, F - 5, W, 5))
    L(s, (200, 190, 170), (0, F), (W, F))
    pygame.draw.ellipse(s, (170, 70, 70), (150, 214, 190, 52))
    pygame.draw.ellipse(s, (220, 170, 90), (162, 220, 166, 40))
    pygame.draw.ellipse(s, (90, 120, 160), (180, 226, 130, 28))
    pygame.draw.ellipse(s, (230, 220, 196), (206, 234, 78, 12))
    # słońce z okna na ścianie i podłodze
    soft_light(s, [(152, 70), (230, 96), (236, 196), (156, 160)], (90, 70, 30), 120)
    soft_light(s, [(120, 200), (230, 200), (330, 270), (150, 270)], (90, 66, 30), 110)
    soft_light(s, [(win.x, win.y), (win.right, win.y), (win.right, win.bottom), (win.x, win.bottom)], (60, 50, 30), 90)
    return s


def fp_koldra() -> pygame.Surface:
    """Brzeg kołdry na pierwszym planie (480x80), nad nim przezroczysto."""
    W, H = 480, 80
    s = surf(W, H)
    base = np.array((232, 218, 222), np.float32)
    arr = np.zeros((W, H, 4), np.uint8)
    xs = np.arange(W)
    top = 18 + 7 * np.sin(xs / 61.0) + 4 * np.sin(xs / 23.0 + 1.3) + 10 * ((xs - 240) / 240.0) ** 2
    fold = 0.82 + 0.12 * np.sin(xs / 17.0) + 0.08 * np.sin(xs / 7.0 + 2)
    rng = np.random.default_rng(805)
    for y in range(H):
        inside = y >= top
        depth = np.clip((y - top) / 30.0, 0, 1)
        k = fold * (0.86 + 0.14 * depth)
        check = ((xs // 14 + int(y // 9)) % 2 == 0)
        col = base * k[:, None] * np.where(check, 1.0, 0.93)[:, None]
        col += rng.normal(0, 2.5, (W, 1))
        edge = np.abs(y - top) < 1.5
        col = np.where(edge[:, None], col * 0.72, col)
        arr[:, y, :3] = np.clip(col, 0, 255).astype(np.uint8)
        arr[:, y, 3] = np.where(inside, 255, 0)
    rgb = pygame.surfarray.pixels3d(s)
    rgb[:, :, :] = arr[:, :, :3]
    del rgb
    alpha = pygame.surfarray.pixels_alpha(s)
    alpha[:, :] = arr[:, :, 3]
    del alpha
    for x in range(0, W, 46):  # gwiazdki na poszewce
        y = int(top[min(W - 1, x + 20)]) + 16 + (x // 46 % 2) * 14
        for dx, dy in ((0, -2), (-2, 0), (2, 0), (0, 2), (0, 0)):
            P(s, (240, 200, 110), x + 20 + dx, y + dy)
    return s


def fp_siostra() -> pygame.Surface:
    """Siostra przodem, z tacą (kakao, kanapki), 128x268; gra skaluje ją, kiedy podchodzi do łóżka."""
    W, H = 128, 268
    s = surf(W, H)
    skin, skin_d = (236, 194, 166), (208, 160, 134)
    hair, hair_l = (86, 52, 36), (124, 80, 52)
    sweater, sweater_d, sweater_l = (218, 162, 66), (184, 128, 48), (238, 192, 102)
    jeans, jeans_d = (78, 98, 140), (58, 74, 108)
    cx = 64
    # włosy z tyłu (do ramion)
    pygame.draw.ellipse(s, hair, (cx - 30, 8, 60, 66))
    R(s, hair, (cx - 30, 40, 60, 46))
    # nogi i kapcie
    R(s, jeans, (cx - 22, 176, 20, 74))
    R(s, jeans, (cx + 2, 176, 20, 74))
    L(s, jeans_d, (cx - 1, 182), (cx - 1, 250), 2)
    L(s, jeans_d, (cx - 20, 190), (cx - 18, 248))
    L(s, jeans_d, (cx + 19, 190), (cx + 17, 248))
    for fx in (cx - 26, cx + 2):
        pygame.draw.ellipse(s, (232, 150, 160), (fx, 246, 26, 16))
        pygame.draw.ellipse(s, (250, 196, 200), (fx + 6, 247, 14, 7))
    # sweter
    body = [(cx - 30, 86), (cx + 30, 86), (cx + 32, 182), (cx - 32, 182)]
    pygame.draw.polygon(s, sweater, body)
    for x in range(cx - 28, cx + 30, 5):  # splot
        L(s, sweater_d, (x, 92), (x + (x - cx) // 14, 180))
    R(s, sweater_d, (cx - 32, 172, 64, 10))
    for x in range(cx - 30, cx + 30, 3):
        L(s, sweater, (x, 173), (x, 181))
    pygame.draw.polygon(s, sweater_l, [(cx - 14, 78), (cx + 14, 78), (cx + 16, 92), (cx - 16, 92)])  # golf
    L(s, sweater_d, (cx - 15, 86), (cx + 15, 86))
    # ręce do tacy
    for side in (-1, 1):
        sh = (cx + side * 30, 92)
        el = (cx + side * 40, 130)
        hand = (cx + side * 46, 150)
        L(s, sweater, sh, el, 13)
        L(s, sweater, el, hand, 12)
        L(s, sweater_d, (sh[0] + side * 5, sh[1] + 6), (el[0] + side * 5, el[1]), 2)
        R(s, sweater_l, (hand[0] - 6, hand[1] - 9, 12, 5))  # mankiet
    # głowa
    R(s, skin_d, (cx - 7, 62, 14, 18))
    pygame.draw.ellipse(s, skin, (cx - 22, 18, 44, 54))
    pygame.draw.ellipse(s, skin_d, (cx - 22, 42, 6, 12))
    pygame.draw.ellipse(s, skin_d, (cx + 16, 42, 6, 12))
    # grzywka i pasma
    pygame.draw.ellipse(s, hair, (cx - 25, 10, 50, 30))
    pygame.draw.polygon(s, hair, [(cx - 24, 24), (cx - 4, 22), (cx - 12, 36), (cx - 23, 40)])
    pygame.draw.polygon(s, hair, [(cx + 24, 24), (cx + 2, 22), (cx + 10, 34), (cx + 23, 40)])
    R(s, hair, (cx - 27, 34, 7, 46))
    R(s, hair, (cx + 20, 34, 7, 46))
    for k in range(5):
        L(s, hair_l, (cx - 16 + k * 7, 14), (cx - 18 + k * 7, 24))
    P(s, hair_l, cx + 9, 13)
    # twarz: oczy, łagodne brwi, rumieńce, uśmiech
    for side, ex in ((-1, cx - 10), (1, cx + 10)):
        L(s, hair, (ex - 3, 37), (ex, 36))
        L(s, hair, (ex, 36), (ex + 3, 37))
        P(s, hair, ex + side * 4, 38)
        R(s, (250, 246, 240), (ex - 3, 43, 7, 6))
        R(s, (70, 48, 36), (ex - 1, 43, 4, 6))
        R(s, (30, 20, 18), (ex, 44, 2, 4))
        P(s, (255, 255, 255), ex + 1, 44)
        L(s, (60, 40, 32), (ex - 3, 42), (ex + 3, 42))
        P(s, (60, 40, 32), ex + side * 4, 43)
    for bx in (cx - 15, cx + 8):
        pygame.draw.ellipse(s, (242, 164, 152), (bx, 51, 8, 5))
    P(s, skin_d, cx, 51)
    P(s, skin_d, cx + 1, 53)
    for x in range(-6, 7):  # uśmiech: łuk w górę na końcach
        P(s, (160, 76, 72), cx + x, 58 + int(2.2 * (1 - (x / 6) ** 2)))
    P(s, (160, 76, 72), cx - 7, 57)
    P(s, (160, 76, 72), cx + 7, 57)
    # taca w perspektywie
    tray_far = [(cx - 48, 136), (cx + 48, 136)]
    tray_near = [(cx - 56, 156), (cx + 56, 156)]
    pygame.draw.polygon(s, (162, 108, 64), [tray_far[0], tray_far[1], tray_near[1], tray_near[0]])
    pygame.draw.polygon(s, (186, 130, 80), [(cx - 44, 138), (cx + 44, 138), (cx + 50, 152), (cx - 50, 152)])
    R(s, (120, 76, 44), (cx - 56, 156, 112, 5))
    L(s, (200, 150, 96), (cx - 48, 136), (cx + 48, 136))
    # talerz z kanapkami
    pygame.draw.ellipse(s, (226, 226, 220), (cx - 6, 138, 46, 14))
    pygame.draw.ellipse(s, (244, 244, 240), (cx - 2, 139, 38, 10))
    for k, sx in enumerate((cx + 2, cx + 18)):
        pygame.draw.polygon(s, (226, 182, 112), [(sx, 146), (sx + 16, 146), (sx + 8, 132 - k * 2)])
        L(s, (242, 214, 90), (sx + 1, 143), (sx + 15, 143), 2)
        L(s, (110, 170, 80), (sx + 2, 141), (sx + 14, 141))
        L(s, (176, 130, 70), (sx, 146), (sx + 8, 132 - k * 2))
    # kubek kakao z parą
    R(s, (240, 236, 226), (cx - 38, 124, 20, 22))
    pygame.draw.ellipse(s, (240, 236, 226), (cx - 38, 142, 20, 7))
    R(s, (200, 70, 60), (cx - 38, 131, 20, 5))
    pygame.draw.ellipse(s, (110, 70, 46), (cx - 37, 121, 18, 6))
    pygame.draw.ellipse(s, (240, 236, 226), (cx - 38, 120, 20, 7), 1)
    pygame.draw.arc(s, (240, 236, 226), (cx - 22, 126, 10, 12), -math.pi / 2, math.pi / 2, 3)
    for k, sx in enumerate((cx - 32, cx - 25)):
        for y in range(100, 118, 2):
            P(s, (250, 250, 250), sx + int(2 * math.sin(y / 3 + k * 2)), y)
    # dłonie na brzegach tacy
    for side in (-1, 1):
        hx = cx + side * 50
        pygame.draw.ellipse(s, skin, (hx - 7, 142, 14, 16))
        L(s, skin_d, (hx - 4, 150), (hx + 4, 150))
    return outline(s, (46, 30, 28))


def main():
    rs = rooms()
    for rid, fn in BG.items():
        save(fn(rs[rid]), "images", f"bg_{rid}")
    save(title_bg(), "images", "title_bg")
    save(ending_good(), "images", "ending_good")
    save(ending_bad(), "images", "ending_bad")
    save(player_sheet(), "sprites", "player")
    save(entity_sheet(), "sprites", "entity")
    save(jumpscare_face(), "images", "jumpscare_face")
    save(fp_pokoj(), "images", "fp_pokoj")
    save(fp_koldra(), "images", "fp_koldra")
    save(fp_siostra(), "images", "fp_siostra")
    save(door((110, 66, 50)), "sprites", "prop_door")
    save(door((110, 66, 50), "4"), "sprites", "prop_door_4")
    save(door((120, 70, 52), "5", ajar=True), "sprites", "prop_door_ajar")
    save(door((86, 92, 94), metal=True), "sprites", "prop_door_metal")
    save(door((70, 72, 78), metal=True, seven=True), "sprites", "prop_door7")
    save(stairs(True), "sprites", "prop_stairs_down")
    save(stairs(False), "sprites", "prop_stairs_up")
    save(wardrobe(), "sprites", "prop_wardrobe")
    save(wardrobe((96, 70, 50), mirror=True), "sprites", "prop_closet")
    save(curtain(), "sprites", "prop_curtain")
    save(curtain((140, 160, 170), shower=True), "sprites", "prop_shower")
    save(mailboxes(), "sprites", "prop_mailboxes")
    save(washer_stack(), "sprites", "prop_washer_stack")
    save(cage(), "sprites", "prop_cage")
    save(mirror_prop(), "sprites", "prop_mirror")
    save(radio_prop(), "sprites", "prop_radio")
    save(dresser(), "sprites", "prop_dresser")
    save(basket(), "sprites", "prop_basket")
    save(chest(), "sprites", "prop_chest")
    save(sink_cabinet(), "sprites", "prop_sink_cabinet")
    save(fusebox_prop(), "sprites", "prop_fusebox")
    save(codelock(), "sprites", "prop_codelock")
    save(bed(), "sprites", "obj_lozko")
    for name, img in small_props().items():
        save(img, "sprites", name)
    for name, img in items().items():
        save(img, "sprites", name)
    for name, img in ui().items():
        save(img, "ui", name)
    print("Wygenerowano grafiki w", OUT)


if __name__ == "__main__":
    main()
