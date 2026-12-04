"""Prolog filmowy przed wstępem: miasto gaśnie, bloki, ostatni autobus, korytarze bloku 12, ty.

Ujęcia, napisy i dźwięki są w data/prologue.json. Obraz zależy tylko od czasu (bez losowania w trakcie),
więc tools/render_prologue.py zapisuje ten sam film do MP4. E przewija do następnego ujęcia, Esc pomija.
"""
import json
import math
import random

import pygame

from .engine import assets, audio, postfx
from .engine.config import DATA_DIR, HEIGHT, WIDTH
from .engine.scene import Scene

BAR = 28  # pasy kinowe u góry i u dołu
TEXT = (226, 220, 206)
RU = (176, 42, 36)
WARM = ((232, 184, 112), (214, 160, 92), (240, 200, 136), (200, 150, 96))
COLD = ((120, 140, 196), (100, 124, 180))


def load_prologue() -> dict:
    return json.loads((DATA_DIR / "prologue.json").read_text(encoding="utf-8"))


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def ease(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def noise(n: float) -> float:
    """Deterministyczny „los” 0..1 zależny od liczby."""
    v = math.sin(n * 12.9898 + 78.233) * 43758.5453
    return v - math.floor(v)


def gradient(size, top, bottom, split=None) -> pygame.Surface:
    w, h = size
    surf = pygame.Surface(size)
    split = split or h
    for y in range(h):
        k = clamp(y / split)
        pygame.draw.line(surf, tuple(int(lerp(a, b, k)) for a, b in zip(top, bottom)), (0, y), (w, y))
    return surf


def radial(radius: int, color, alpha: int) -> pygame.Surface:
    """Miękka poświata (do mieszania BLEND_ADD albo zwykłej alfy)."""
    surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for r in range(radius, 0, -1):
        k = 1 - r / radius
        pygame.draw.circle(surf, (*color, int(alpha * k * k)), (radius, radius), r)
    return surf


def add_glow(radius: int, color, strength: float = 1.0) -> pygame.Surface:
    """Poświata do BLEND_ADD: kolor już przemnożony przez spadek jasności (BLEND_ADD ignoruje alfę)."""
    surf = pygame.Surface((radius * 2, radius * 2))
    for r in range(radius, 0, -1):
        k = (1 - r / radius) ** 2 * strength
        pygame.draw.circle(surf, tuple(int(c * k) for c in color), (radius, radius), r)
    return surf


def tree(surf, x, y, length, angle, depth, color, rng) -> None:
    if depth == 0 or length < 2:
        return
    x2 = x + math.cos(angle) * length
    y2 = y - math.sin(angle) * length
    pygame.draw.line(surf, color, (int(x), int(y)), (int(x2), int(y2)), max(1, depth // 2))
    for da in (-0.5, 0.45):
        tree(surf, x2, y2, length * rng.uniform(0.6, 0.78), angle + da + rng.uniform(-0.2, 0.2), depth - 1, color, rng)


class Film:
    """Same ujęcia: draw(surface, t) rysuje klatkę dla czasu t (sekundy od początku filmu)."""

    def __init__(self, data: dict | None = None):
        self.data = data or load_prologue()
        self.shots = self.data["shots"]
        self.fade = self.data.get("fade", 0.9)
        self.starts = []
        t = 0.0
        for shot in self.shots:
            self.starts.append(t)
            t += shot["dur"]
        self.duration = t
        rng = random.Random(12)
        self.snow = [(rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT), rng.uniform(9, 34), rng.uniform(0, 6.3),
                      rng.random()) for _ in range(190)]
        self._built: dict = {}
        self.glows = {
            "bulb": add_glow(64, (255, 196, 120), 0.32),
            "candle": add_glow(14, (255, 170, 90), 0.4),
            "red": add_glow(7, (255, 50, 40), 0.7),
            "tail": add_glow(9, (255, 40, 30), 0.6),
            "ghost": add_glow(28, (150, 175, 215), 0.22),
        }
        self._glow_cache: dict = {}

    def glow(self, surf, name: str, center, k: float = 1.0) -> None:
        """Dodaje poświatę o jasności k (0..1, w 8 krokach) ze środkiem w center."""
        level = int(clamp(k) * 8 + 0.5)
        if level <= 0:
            return
        key = (name, level)
        if key not in self._glow_cache:
            g = self.glows[name].copy()
            v = int(255 * level / 8)
            g.fill((v, v, v), special_flags=pygame.BLEND_MULT)
            self._glow_cache[key] = g
        g = self._glow_cache[key]
        surf.blit(g, (int(center[0] - g.get_width() / 2), int(center[1] - g.get_height() / 2)),
                  special_flags=pygame.BLEND_ADD)

    # --- oś czasu -------------------------------------------------------------------------------

    def shot_at(self, t: float) -> tuple[int, float]:
        for i in range(len(self.shots) - 1, -1, -1):
            if t >= self.starts[i]:
                return i, t - self.starts[i]
        return 0, 0.0

    def cues(self) -> list[tuple]:
        """(czas_globalny, nazwa, głośność, pętla?, wyciszanie) dla wszystkich dźwięków filmu."""
        out = []
        for start, shot in zip(self.starts, self.shots):
            for s in shot.get("sounds", []):
                is_loop = len(s) > 3 and s[3] == "loop"
                out.append((start + s[0], s[1], s[2], is_loop, s[4] if is_loop and len(s) > 4 else 1.0))
        return sorted(out, key=lambda c: c[0])

    # --- klatka ---------------------------------------------------------------------------------

    def draw(self, surf: pygame.Surface, t: float) -> None:
        t = clamp(t, 0.0, self.duration - 1e-4)
        i, lt = self.shot_at(t)
        shot = self.shots[i]
        getattr(self, "_draw_" + shot["kind"])(surf, shot, lt)
        if shot["kind"] != "title":
            postfx.grain(surf, t, 0.65)
            postfx.vignette(surf)
        f = 1.4 if shot["kind"] == "title" else self.fade
        k = min(1.0, lt / f, (shot["dur"] - lt) / f)
        postfx.tint(surf, (0, 0, 0), int(255 * (1 - clamp(k))))
        pygame.draw.rect(surf, (0, 0, 0), (0, 0, WIDTH, BAR))
        pygame.draw.rect(surf, (0, 0, 0), (0, HEIGHT - BAR, WIDTH, BAR))
        self._subs(surf, shot, lt)
        hint = assets.text(self.data.get("hint", ""), (64, 64, 60), 10)
        surf.blit(hint, (WIDTH - hint.get_width() - 6, (BAR - hint.get_height()) // 2))

    def _subs(self, surf, shot, lt) -> None:
        for sub in shot.get("subs", []):
            a = clamp((lt - sub[0]) / 0.45) * clamp((sub[1] - lt) / 0.45)
            if a <= 0:
                continue
            pl = assets.text(sub[2], TEXT, 10).copy()
            ru = sub[3] if len(sub) > 3 and sub[3] else None
            if ru:
                ru_img = assets.text(ru, RU, 10).copy()
                ru_img.set_alpha(int(255 * a))
                surf.blit(ru_img, (WIDTH // 2 - ru_img.get_width() // 2, HEIGHT - BAR + 1))
                y = HEIGHT - BAR + 14
            else:
                y = HEIGHT - BAR + (BAR - pl.get_height()) // 2
            pl.set_alpha(int(255 * a))
            surf.blit(pl, (WIDTH // 2 - pl.get_width() // 2, y))

    def _snow(self, surf, t, wind=-6.0, amount=1.0, speed=1.0) -> None:
        n = int(len(self.snow) * amount)
        for x0, y0, sp, ph, b in self.snow[:n]:
            y = (y0 + sp * speed * t) % HEIGHT
            x = (x0 + wind * t + math.sin(t * 0.6 + ph) * 5) % WIDTH
            c = 150 + int(80 * b)
            if sp > 25:
                pygame.draw.rect(surf, (c, c, c + 10), (int(x), int(y), 2, 2))
            else:
                surf.set_at((int(x), int(y)), (c - 30, c - 30, c - 20))

    # --- ujęcie 1: panorama miasta i blackout ---------------------------------------------------

    def _city(self) -> dict:
        if "city" in self._built:
            return self._built["city"]
        rng = random.Random(7)
        pw = 960
        sky = gradient((pw, HEIGHT), (6, 8, 18), (34, 34, 48), 210)
        for _ in range(70):
            c = rng.randint(70, 140)
            sky.set_at((rng.randrange(pw), rng.randrange(0, 120)), (c, c, c + 12))
        glow = pygame.Surface((pw, HEIGHT), pygame.SRCALPHA)  # łuna miasta na chmurach
        for y in range(90, 214):
            a = int(70 * (y - 90) / 124) ** 1
            pygame.draw.line(glow, (120, 70, 30, min(80, a)), (0, y), (pw, y))
        for _ in range(26):
            cx, cy = rng.uniform(0, pw), rng.uniform(40, 150)
            for k in range(6):
                pygame.draw.ellipse(glow, (90, 60, 40, 22), (cx + k * 14 - 40, cy + rng.uniform(-4, 4), 70, 14))

        districts = 6
        far = pygame.Surface((pw, HEIGHT), pygame.SRCALPHA)
        mid = pygame.Surface((pw, HEIGHT), pygame.SRCALPHA)
        lit = {(layer, d): pygame.Surface((pw, HEIGHT), pygame.SRCALPHA) for layer in ("far", "mid") for d in range(districts)}

        def light(layer, x, y, w, h):
            d = min(districts - 1, int(x / (pw / districts)))
            col = rng.choice(COLD) if rng.random() < 0.12 else rng.choice(WARM)
            k = rng.uniform(0.55, 1.0) * (0.65 if layer == "far" else 1.0)
            pygame.draw.rect(lit[(layer, d)], tuple(int(c * k) for c in col), (x, y, w, h))

        x = -10
        while x < pw:
            w, h, base = rng.randint(18, 48), rng.randint(16, 54), 208
            pygame.draw.rect(far, (19, 21, 30), (x, base - h, w, h))
            for wy in range(base - h + 3, base - 3, 4):
                for wx in range(x + 2, x + w - 2, 3):
                    if rng.random() < 0.42:
                        light("far", wx, wy, 1, 1)
            x += w + rng.randint(-4, 7)
        # elektrociepłownia: chłodnie kominowe i dwa kominy w biało-czerwone pasy
        chp = pygame.Surface((pw, HEIGHT), pygame.SRCALPHA)
        for cx in (400, 455):
            for y in range(150, 214):
                hw = 17 * math.sqrt(1 + ((y - 196) / 26) ** 2) - 6
                pygame.draw.line(chp, (30, 31, 40), (int(cx - hw), y), (int(cx + hw), y))
        stacks = [(505, 70), (527, 86)]
        for sx, top in stacks:
            for y in range(top, 214):
                band = ((y - top) // 9) % 2 == 0 and y < top + 46
                pygame.draw.line(chp, (92, 34, 32) if band else (46, 46, 54), (sx - 3, y), (sx + 3, y))
        x = -20
        while x < pw:
            w, h, base = rng.randint(34, 86), rng.randint(40, 100), 226
            if 360 < x < 560 and h > 60:
                h = rng.randint(30, 50)  # nie zasłaniamy elektrociepłowni
            pygame.draw.rect(mid, (12, 13, 19), (x, base - h, w, h))
            pygame.draw.line(mid, (24, 25, 33), (x, base - h), (x + w - 1, base - h))
            for wy in range(base - h + 4, base - 4, 6):
                for wx in range(x + 3, x + w - 4, 5):
                    if rng.random() < 0.46:
                        light("mid", wx, wy, 2, 3)
            x += w + rng.randint(-6, 10)
        ground = gradient((pw, HEIGHT - 224), (44, 48, 60), (70, 74, 90))
        pygame.draw.rect(ground, (30, 32, 40), (0, 14, pw, 8))
        order = list(range(districts))
        rng.shuffle(order)
        self._built["city"] = c = {"sky": sky, "glow": glow, "far": far, "mid": mid, "chp": chp, "lit": lit,
                                   "ground": ground, "order": order, "stacks": stacks, "pw": pw}
        return c

    def _draw_city(self, surf, shot, lt) -> None:
        c = self._city()
        pw = c["pw"]
        cam = ease(lt / shot["dur"] * 1.05) * (pw - WIDTH)
        bo = shot.get("blackout", 1e9)
        surf.blit(c["sky"], (0, 0), (cam * 0.3, 0, WIDTH, HEIGHT))
        glow_k = 1.0 if lt < bo else max(0.12, 1 - (lt - bo) / 2.5)
        c["glow"].set_alpha(int(255 * glow_k))
        surf.blit(c["glow"], (0, 0), (cam * 0.45, 0, WIDTH, HEIGHT))

        def lit_alpha(d):
            t_off = bo + c["order"].index(d) * 0.16
            if lt >= t_off:
                return 0
            if lt > bo - 0.9:  # przepięcie: wszystko mruga
                return int(255 * (0.25 + 0.75 * (noise(int(lt * 14) * 7 + d) > 0.45)))
            return 255

        far_x = cam * 0.6
        surf.blit(c["far"], (0, 0), (far_x, 0, WIDTH, HEIGHT))
        for d in range(6):
            a = lit_alpha(d)
            if a:
                layer = c["lit"][("far", d)]
                layer.set_alpha(a)
                surf.blit(layer, (0, 0), (far_x, 0, WIDTH, HEIGHT))
        surf.blit(c["chp"], (0, 0), (far_x, 0, WIDTH, HEIGHT))
        for j, (sx, top) in enumerate(c["stacks"]):  # dym i światła ostrzegawcze
            for k in range(12):
                age = (lt * 0.18 + k / 12 + j * 0.37) % 1.0
                px = sx - far_x + age * 70
                py = top - age * 46 - math.sin(age * 5 + j) * 3
                r = int(3 + age * 13)
                puff = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(puff, (64, 62, 70, int(70 * (1 - age))), (r, r), r)
                surf.blit(puff, (int(px - r), int(py - r)))
            on = (lt + j * 0.5) % 1.6 < 0.6 and lt < bo + 1.8
            if on:
                self.glow(surf, "red", (sx - far_x, top - 1))
                pygame.draw.rect(surf, (255, 60, 50), (int(sx - far_x - 1), top - 2, 2, 2))
        surf.blit(c["mid"], (0, 0), (cam, 0, WIDTH, HEIGHT))
        for d in range(6):
            a = lit_alpha(d)
            if a:
                layer = c["lit"][("mid", d)]
                layer.set_alpha(a)
                surf.blit(layer, (0, 0), (cam, 0, WIDTH, HEIGHT))
        surf.blit(c["ground"], (0, 224), (cam, 0, WIDTH, HEIGHT - 224))
        self._snow(surf, lt)

    # --- ujęcie 2: dwa bloki, świece gasną jedna po drugiej ---------------------------------------

    def _blocks(self, shot) -> dict:
        if "blocks" in self._built:
            return self._built["blocks"]
        rng = random.Random(21)
        w = WIDTH + 40
        bg = gradient((w, HEIGHT), (4, 6, 14), (24, 26, 36), 214)
        pygame.draw.circle(bg, (176, 182, 194), (392, 58), 11)
        pygame.draw.circle(bg, (150, 156, 170), (395, 56), 3)
        clouds = pygame.Surface((w, HEIGHT), pygame.SRCALPHA)
        for _ in range(18):
            cx, cy = rng.uniform(0, w), rng.uniform(30, 110)
            for k in range(5):
                pygame.draw.ellipse(clouds, (40, 42, 54, 70), (cx + k * 16 - 40, cy + rng.uniform(-3, 3), 64, 12))
        bg.blit(clouds, (0, 0))
        x = -6
        while x < w:  # dalekie, martwe bloki
            bw, bh = rng.randint(30, 70), rng.randint(30, 80)
            pygame.draw.rect(bg, (14, 15, 22), (x, 214 - bh, bw, bh))
            x += bw + rng.randint(0, 12)
        windows = []

        def block(x0, top, cols, floors, fh, step, body, label=None):
            x1 = x0 + cols * step + 12
            bottom = top + floors * fh + 6
            pygame.draw.rect(bg, body, (x0, top, x1 - x0, bottom - top))
            pygame.draw.rect(bg, tuple(c - 14 for c in body), (x0, top, x1 - x0, 4))
            for f in range(floors + 1):
                pygame.draw.line(bg, tuple(c - 10 for c in body), (x0, top + 4 + f * fh), (x1 - 1, top + 4 + f * fh))
            for col in range(0, cols + 1, 2):
                pygame.draw.line(bg, tuple(c - 8 for c in body), (x0 + 6 + col * step - 3, top + 4),
                                 (x0 + 6 + col * step - 3, bottom - 1))
            for f in range(floors):
                for col in range(cols):
                    wx, wy = x0 + 8 + col * step, top + 8 + f * fh
                    pygame.draw.rect(bg, tuple(c + 18 for c in body), (wx - 1, wy - 1, 12, 12))
                    pygame.draw.rect(bg, (12, 14, 20), (wx, wy, 10, 10))
                    pygame.draw.line(bg, tuple(c + 10 for c in body), (wx + 5, wy), (wx + 5, wy + 9))
                    if col % 3 == 1 and f > 0:
                        pygame.draw.rect(bg, tuple(c - 6 for c in body), (wx - 3, wy + 9, 16, 4))
                    windows.append((wx, wy))
            for ax in range(x0 + 20, x1 - 10, 46):  # anteny
                pygame.draw.line(bg, (30, 32, 40), (ax, top), (ax, top - 9))
                pygame.draw.line(bg, (30, 32, 40), (ax - 4, top - 7), (ax + 4, top - 7))
            if label:
                img = assets.text(label, tuple(c + 44 for c in body), 20, outline=None)
                bg.blit(img, (x1 - img.get_width() - 8, top + 6))
            return x1, bottom

        block(14, 34, 10, 9, 20, 24, (50, 52, 58))
        x1, bottom = block(296, 112, 8, 5, 21, 25, (58, 56, 54), "12")
        door = pygame.Rect(296 + 90, bottom - 22, 20, 22)
        pygame.draw.rect(bg, (20, 18, 18), door)
        pygame.draw.rect(bg, (70, 68, 66), (door.x - 6, door.y - 5, door.w + 12, 4))
        snow = gradient((w, HEIGHT - 222), (60, 64, 78), (84, 88, 104))
        bg.blit(snow, (0, 222))
        for k in range(30):  # ślady na śniegu do klatki
            fx = int(lerp(150, door.centerx, k / 30)) + (2 if k % 2 else -2)
            fy = int(lerp(262, door.bottom + 2, k / 30))
            pygame.draw.rect(bg, (46, 50, 62), (fx, fy, 2, 1))
        fg = pygame.Surface((w, HEIGHT), pygame.SRCALPHA)
        tree(fg, 268, 236, 26, math.pi / 2, 7, (14, 14, 18), rng)
        tree(fg, 470, 240, 22, math.pi / 2 + 0.05, 6, (14, 14, 18), rng)
        pygame.draw.line(fg, (22, 22, 28), (232, 238), (232, 186))  # martwa latarnia
        pygame.draw.line(fg, (22, 22, 28), (232, 186), (242, 184))
        pygame.draw.rect(fg, (40, 42, 50), (240, 184, 6, 3))
        pygame.draw.arc(fg, (26, 26, 32), (104, 220, 44, 40), 0, math.pi, 2)  # trzepak / drabinki
        pygame.draw.line(fg, (26, 26, 32), (104, 240), (104, 252), 2)
        pygame.draw.line(fg, (26, 26, 32), (147, 240), (147, 252), 2)
        car = pygame.Rect(20, 238, 54, 14)  # samochód pod śniegiem
        pygame.draw.rect(fg, (30, 30, 36), car, border_radius=3)
        pygame.draw.rect(fg, (30, 30, 36), (car.x + 10, car.y - 8, 30, 10), border_radius=3)
        pygame.draw.rect(fg, (104, 108, 124), (car.x + 8, car.y - 10, 34, 3), border_radius=2)
        pygame.draw.rect(fg, (104, 108, 124), (car.x, car.y - 2, car.w, 3), border_radius=2)
        hero = windows[len(windows) - 8 * 3 + 5]  # blok 12, trzecie piętro: twoje okno
        picks = [win for win in rng.sample(windows, 16) if win != hero]
        a, b = shot.get("candles_out", [6.0, 18.0])
        times = sorted(rng.uniform(a, b) for _ in picks)
        rng.shuffle(picks)
        candles = [(win, t_out, rng.uniform(0, 6.3), rng.random() < 0.55) for win, t_out in zip(picks, times)]
        candles.append((hero, 1e9, 1.3, False))
        self._built["blocks"] = c = {"bg": bg, "fg": fg, "candles": candles}
        return c

    def _draw_blocks(self, surf, shot, lt) -> None:
        c = self._blocks(shot)
        cam = ease(lt / shot["dur"]) * 40
        surf.blit(c["bg"], (-cam, 0))
        for (wx, wy), t_out, ph, ghost in c["candles"]:
            x, y = wx - cam, wy
            if lt < t_out:
                fl = 0.75 + 0.25 * math.sin(lt * 13 + ph) * math.sin(lt * 7.7 + ph * 2)
                if t_out - lt < 1.2:  # świeca dławi się przed zgaśnięciem
                    fl *= 0.35 + 0.65 * (noise(int(lt * 20) + ph * 100) > 0.4)
                self.glow(surf, "candle", (x + 5, y + 6), fl)
                pygame.draw.rect(surf, tuple(int(v * fl) for v in (96, 62, 34)), (int(x), int(y), 10, 10))
                pygame.draw.rect(surf, tuple(int(v * fl) for v in (150, 100, 52)), (int(x) + 2, int(y) + 4, 6, 6))
                pygame.draw.rect(surf, (255, 222, 150), (int(x) + 4, int(y) + 6, 1, 2))
            elif ghost and lt - t_out < 0.9:  # w zgaszonym oknie przez chwilę ktoś stoi
                a = 1 - (lt - t_out) / 0.9
                col = tuple(int(v * a) for v in (150, 166, 190))
                pygame.draw.rect(surf, col, (int(x) + 4, int(y) + 2, 3, 3))
                pygame.draw.rect(surf, col, (int(x) + 3, int(y) + 5, 5, 5))
        surf.blit(c["fg"], (-cam * 1.3, 0))
        self._snow(surf, lt, -8)

    # --- ujęcie 3: ostatni autobus ----------------------------------------------------------------

    def _bus(self) -> dict:
        if "bus" in self._built:
            return self._built["bus"]
        rng = random.Random(33)
        bg = gradient((WIDTH, HEIGHT), (6, 8, 16), (30, 32, 44), 168)
        x = 0
        while x < WIDTH:
            bw, bh = rng.randint(24, 60), rng.randint(14, 44)
            pygame.draw.rect(bg, (16, 17, 24), (x, 168 - bh, bw, bh))
            x += bw + rng.randint(2, 20)
        bg.blit(gradient((WIDTH, HEIGHT - 168), (46, 50, 62), (80, 84, 100)), (0, 168))
        pygame.draw.rect(bg, (30, 32, 40), (0, 188, WIDTH, 24))
        pygame.draw.line(bg, (92, 96, 112), (0, 187), (WIDTH, 187))
        pygame.draw.line(bg, (92, 96, 112), (0, 212), (WIDTH, 212))
        for lx in range(20, WIDTH, 78):  # martwe latarnie
            pygame.draw.line(bg, (22, 22, 28), (lx, 187), (lx, 140))
            pygame.draw.line(bg, (22, 22, 28), (lx, 140), (lx + 9, 138))
        sign = assets.text("ЭВАКУАЦИЯ", (120, 40, 36), 10, outline=None)
        pygame.draw.rect(bg, (24, 24, 30), (404, 150, sign.get_width() + 8, 14))
        bg.blit(sign, (408, 151))
        pygame.draw.line(bg, (22, 22, 28), (410, 164), (410, 187))
        self._built["bus"] = c = {"bg": bg}
        return c

    def _draw_bus(self, surf, shot, lt) -> None:
        c = self._bus()
        surf.blit(c["bg"], (0, 0))
        k = clamp(lt / 8.8)
        bx = int(18 + 290 * (1 - (1 - k) ** 2))
        body = pygame.Rect(bx, 176, 96, 30)
        n = 9
        win_off = [5.4 + j * 0.34 for j in range(n)]  # gasną od tyłu do przodu
        lit_any = False
        for j in range(n):
            if lt < win_off[j]:
                lit_any = True
                wx = body.x + 6 + j * 9
                spill = pygame.Surface((10, 14), pygame.SRCALPHA)
                spill.fill((220, 170, 100, 26))
                surf.blit(spill, (wx - 1, body.bottom + 2))
        pygame.draw.rect(surf, (82, 70, 46), body, border_radius=3)
        pygame.draw.rect(surf, (60, 52, 36), (body.x, body.y + 20, body.w, 4))
        for j in range(n):
            wx = body.x + 6 + j * 9
            on = lt < win_off[j]
            pygame.draw.rect(surf, (226, 182, 112) if on else (16, 18, 24), (wx, body.y + 5, 7, 9))
            if on and (j % 2 == 0 or j == 5):
                pygame.draw.circle(surf, (40, 30, 22), (wx + 3, body.y + 11), 2)
        for wxx in (body.x + 16, body.x + 78):
            pygame.draw.circle(surf, (14, 14, 18), (wxx, body.bottom), 6)
            pygame.draw.circle(surf, (44, 44, 50), (wxx, body.bottom), 2)
        if lt < 8.6:
            beam = pygame.Surface((120, 40))
            for i in range(6):  # stożek światła: jaśniej przy reflektorze
                k = 0.05 + 0.02 * i
                pygame.draw.polygon(beam, tuple(int(c * k) for c in (255, 230, 170)),
                                    [(0, 18), (120 - i * 18, 2 + i * 3), (120 - i * 18, 40 - i * 3)])
            surf.blit(beam, (body.right, body.bottom - 26), special_flags=pygame.BLEND_ADD)
            pygame.draw.rect(surf, (255, 236, 190), (body.right - 2, body.bottom - 10, 3, 3))
        if lt < 8.75:
            self.glow(surf, "tail", (body.x + 1, body.bottom - 8))
            pygame.draw.rect(surf, (230, 40, 34), (body.x, body.bottom - 9, 2, 3))
        if lit_any and k < 1:  # spaliny
            for p in range(6):
                age = (lt * 1.4 + p / 6) % 1
                r = int(2 + age * 6)
                puff = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(puff, (110, 110, 120, int(50 * (1 - age))), (r, r), r)
                surf.blit(puff, (int(body.x - 6 - age * 30 - r), int(body.bottom - 6 - age * 8 - r)))
        self._snow(surf, lt, -14, 1.0, 1.3)

    # --- ujęcia z obrazów: korytarze i mieszkania bloku 12 --------------------------------------

    def _ghost(self) -> pygame.Surface:
        if "ghost" not in self._built:
            frame = assets.frames("entity", (40, 64), 13, (120, 130, 150), "Widmo")[0].copy()
            frame.fill((30, 40, 58, 0), special_flags=pygame.BLEND_RGBA_ADD)
            self._built["ghost"] = frame
        return self._built["ghost"]

    def _draw_image(self, surf, shot, lt) -> None:
        iw, ih = 960, 540
        base = assets.image(shot["image"], (iw, ih), (40, 40, 46), shot["image"])
        k = ease(lt / shot["dur"])
        z0, z1 = shot.get("zoom", [1.0, 1.0])
        z = max(1.0, lerp(z0, z1, k))
        (fx0, fy0), (fx1, fy1) = shot.get("focus", [[0.5, 0.5], [0.5, 0.5]])
        cw, ch = iw / z, ih / z
        rx = clamp(lerp(fx0, fx1, k) * iw - cw / 2, 0, iw - cw)
        ry = clamp(lerp(fy0, fy1, k) * ih - ch / 2, 0, ih - ch)
        crop = base.subsurface(pygame.Rect(int(rx), int(ry), int(cw), int(ch)))
        surf.blit(pygame.transform.smoothscale(crop, (WIDTH, HEIGHT)), (0, 0))

        def to_screen(u, v):
            return (u * iw - rx) / cw * WIDTH, (v * ih - ry) / ch * HEIGHT

        dark = any(a <= lt < b for a, b in shot.get("dark", []))
        lamp_off = shot.get("lamp_off")
        if lamp_off is not None and lt >= lamp_off:
            dark = True
        light = shot.get("bulb") or shot.get("lamp")
        if dark:
            postfx.tint(surf, (4, 6, 12), 208)
        elif light:
            bx, by = to_screen(*light)
            self.glow(surf, "bulb", (bx, by), 0.85 + 0.15 * noise(int(lt * 9)))
        g = shot.get("ghost")
        if g and dark and g["when"][0] <= lt < g["when"][1]:
            a = clamp((lt - g["when"][0]) / 0.5) * clamp((g["when"][1] - lt) / 0.5)
            spr = self._ghost()
            h = int(g["h"] * HEIGHT * z)
            img = pygame.transform.scale(spr, (int(spr.get_width() * h / spr.get_height()), h))
            img.set_alpha(int(125 * a))
            gx, gy = to_screen(*g["pos"])
            self.glow(surf, "ghost", (gx, gy - h * 0.62), a)
            jitter = 1 if noise(int(lt * 30)) > 0.93 else 0
            surf.blit(img, (int(gx - img.get_width() / 2) + jitter, int(gy - h)))

    # --- ujęcie końcowe: tytuł --------------------------------------------------------------------

    def _draw_title(self, surf, shot, lt) -> None:
        surf.fill((3, 3, 5))
        lines = shot.get("title", [])
        for n, line in enumerate(lines):
            a = clamp((lt - 0.4 - n * 0.9) / 1.6)
            img = assets.text(line, (190, 186, 176) if n == 0 else (226, 220, 206), 20).copy()
            img.set_alpha(int(255 * a))
            jitter = 1 if noise(int(lt * 24) + n) > 0.97 else 0
            surf.blit(img, (WIDTH // 2 - img.get_width() // 2 + jitter, 108 + n * 24))
        postfx.grain(surf, lt, 0.5)


class PrologueScene(Scene):
    """Odtwarza Film z dźwiękiem, potem przechodzi do wstępu (IntroScene)."""

    def __init__(self, app):
        super().__init__(app)
        self.film = Film()
        self.cues = self.film.cues()
        self.ci = 0
        self.t = 0.0
        self.done_t = None
        self.loops: set[str] = set()
        self._fire(0.0)

    def on_escape(self) -> bool:
        self._finish()
        return False

    def _finish(self) -> None:
        if self.done_t is None:
            self.done_t = 0.0

    def _fire(self, upto: float, skip: bool = False) -> None:
        while self.ci < len(self.cues) and self.cues[self.ci][0] <= upto:
            _, name, vol, is_loop, fade = self.cues[self.ci]
            if is_loop:
                audio.loop(name, vol, fade)
                self.loops.add(name)
            elif not skip:
                audio.play(name, vol)
            self.ci += 1

    def update(self, dt: float) -> None:
        if self.done_t is not None:
            self.done_t += dt
            if self.done_t > 1.1:
                from .intro_scene import IntroScene
                for name in self.loops:
                    audio.loop(name, 0.0, 1.0)
                self.app.switch(IntroScene)
            return
        if self.app.input.pressed("confirm"):
            nxt = next((s for s in self.film.starts if s > self.t + 0.05), None)
            if nxt is None:
                self._finish()
                return
            self._fire(nxt - 1e-3, skip=True)
            self.t = nxt
        self.t += dt
        self._fire(self.t)
        if self.t >= self.film.duration:
            self._finish()

    def draw(self, surface: pygame.Surface) -> None:
        self.film.draw(surface, self.t)
        if self.done_t is not None:
            postfx.tint(surface, (0, 0, 0), int(255 * min(1.0, self.done_t / 1.0)))
