"""Film końcowy po prawdziwym zakończeniu, z oczu bohatera: budzi się we własnym łóżku, siostra przynosi śniadanie.

Ujęcia, linie tekstu, dźwięki i zdarzenia są w data/ending_film.json; ten plik tylko je odgrywa.
Ujęcie trwa tyle, ile jego linie (pisanie + czas na przeczytanie), ale nie krócej niż `dur`.
Enter/Spacja dopisuje bieżącą linię albo przechodzi dalej, przytrzymanie Esc przez 1 s pomija film.
Brak grafiki = prostokąt zastępczy (rekwizyty z `optional` mają zamiennik rysowany w kodzie), brak dźwięku = cisza.
"""
import json
import math

import pygame

from .engine import assets, audio, postfx
from .engine.config import DATA_DIR, FLOOR_Y, HEIGHT, WIDTH
from .engine.scene import Scene
from .prologue_scene import clamp, ease, lerp
from .ui.dialogue_box import BOX, draw_box
from .ui.textwrap import wrap_text

SKIP_HOLD = 1.0  # tyle sekund trzeba trzymać Esc


def load_ending_film() -> dict:
    return json.loads((DATA_DIR / "ending_film.json").read_text(encoding="utf-8"))


class Shot:
    """Stan jednego ujęcia: czas, bieżąca linia, odpalone dźwięki i zdarzenia."""

    def __init__(self, data: dict, film: dict):
        self.data = data
        self.cps = film.get("cps", 30)
        self.gap = data.get("gap", film.get("gap", 0.4))
        self.lines = data.get("lines", [])
        self.t = 0.0
        self.li = 0          # indeks bieżącej linii
        self.lt = 0.0        # czas od początku bieżącej linii
        self.done = 0        # ile linii już się skończyło
        self.done_at = {0: 0.0}  # liczba skończonych linii -> kiedy
        self.end_t = None    # czas końca ostatniej linii
        self.fired: set[int] = set()
        self.events: dict[str, tuple[float, dict]] = {}
        self.pending: list[tuple[float, str, float]] = []  # (kiedy, pętla, wyciszanie) dla fade_out
        self.frames = {p["id"]: p.get("frame", 0) for p in data.get("props", []) if "id" in p}

    # --- linie --------------------------------------------------------------------------------

    def line(self) -> dict | None:
        if self.t < self.data.get("fade_in", 0) + self.data.get("start", 0) or self.li >= len(self.lines):
            return None
        return self.lines[self.li]

    def line_len(self, line: dict) -> float:
        """Czas linii bez przerwy po niej."""
        kind = line.get("type", "thought")
        if kind == "pause":
            return line.get("duration", 1.0)
        if kind == "caption":
            return 1.0 + line.get("hold", 2.0) + 1.0
        n = len(line.get("text", ""))
        return n / self.cps + max(2.0, 0.06 * n)

    def typed(self) -> int:
        return int(self.lt * self.cps)

    def advance(self) -> None:
        """Enter: dopisz linię albo przejdź do następnej; poza liniami skraca czekanie."""
        line = self.line()
        if line is None:
            if self.end_t is not None or not self.lines:
                self.t = max(self.t, self.length() - self.data.get("fade_out", 0))
            else:  # przed pierwszą linią: od razu do tekstu
                self.t = max(self.t, self.data.get("fade_in", 0) + self.data.get("start", 0))
            return
        kind = line.get("type", "thought")
        if kind in ("thought", "say") and self.typed() < len(line.get("text", "")):
            self.lt = len(line["text"]) / self.cps
        elif kind == "caption" and self.lt < 1.0 + line.get("hold", 2.0):
            self.lt = 1.0 + line.get("hold", 2.0)
        else:
            self._next_line(skip_gap=True)

    def _next_line(self, skip_gap: bool = False) -> None:
        self.li += 1
        self.done = self.li
        self.done_at[self.done] = self.t
        self.lt = -0.15 if skip_gap else -self.gap
        if self.li >= len(self.lines):
            self.end_t = self.t

    def length(self) -> float:
        """Całkowita długość ujęcia (znana dopiero po ostatniej linii)."""
        start = self.data.get("fade_in", 0) + self.data.get("start", 0)
        lines_end = self.end_t if self.end_t is not None else (start if not self.lines else float("inf"))
        body = max(self.data.get("dur", 0), lines_end + self.data.get("hold", 1.0))
        return body + self.data.get("fade_out", 0)

    @property
    def finished(self) -> bool:
        return self.t >= self.length()

    def update(self, dt: float) -> None:
        self.t += dt
        line = self.line()
        if line is not None:
            self.lt += dt
            if self.lt >= self.line_len(line):
                self._next_line()
        self._cues()

    # --- dźwięki i zdarzenia ------------------------------------------------------------------

    def _due(self, cue: dict) -> bool:
        if "at_line" in cue:
            n = cue["at_line"]
            return self.done >= n and self.t >= self.done_at.get(n, 0.0) + cue.get("delay", 0)
        return self.t >= cue.get("at", 0)

    def _cues(self) -> None:
        for i, cue in enumerate(self.data.get("sfx", [])):
            if i in self.fired or not self._due(cue):
                continue
            self.fired.add(i)
            if cue.get("loop"):
                audio.loop(cue["id"], cue.get("volume", 1.0), cue.get("fade", 1.0))
                if "fade_out" in cue:
                    self.pending.append((self.t + cue.get("fade", 1.0), cue["id"], cue["fade_out"]))
            else:
                ch = audio.play(cue["id"], cue.get("volume", 1.0))
                if ch and "fade_out" in cue:
                    ch.fadeout(int(cue["fade_out"] * 1000))
        for when, name, fade in list(self.pending):
            if self.t >= when:
                audio.loop(name, 0.0, fade)
                self.pending.remove((when, name, fade))
        for i, ev in enumerate(self.data.get("events", [])):
            key = 1000 + i
            if key in self.fired or not self._due(ev):
                continue
            self.fired.add(key)
            self.events[ev.get("actor", ev["id"])] = (self.t, ev)
            if ev["id"] == "frame":
                self.frames[ev["prop"]] = ev.get("frame", 0)

    def progress(self, name: str) -> float | None:
        """0..1 postępu zdarzenia (np. walk aktora); None, jeśli jeszcze nie ruszyło."""
        if name not in self.events:
            return None
        t0, ev = self.events[name]
        return clamp((self.t - t0) / max(0.01, ev.get("duration", 1.0)))

    def loops(self) -> set[str]:
        return {c["id"] for c in self.data.get("sfx", []) if c.get("loop")}


def keyframes(points, t: float, default: float = 1.0) -> float:
    """Wartość z listy [[czas, wartość], ...] w chwili t (liniowo między punktami)."""
    if not points:
        return default
    if t <= points[0][0]:
        return points[0][1]
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t < t1:
            return lerp(v0, v1, ease((t - t0) / max(0.01, t1 - t0)))
    return points[-1][1]


class FilmRenderer:
    """Rysuje klatkę ujęcia na powierzchni 480x270 z oczu bohatera: tło, rekwizyty, postacie, powieki,
    rozmycie, kamera i paleta."""

    def __init__(self, film: dict):
        self.film = film
        self.stage = pygame.Surface((WIDTH, HEIGHT))
        self._lids: dict[int, pygame.Surface] = {}

    def warmth(self, shot: Shot) -> float:
        pal = shot.data.get("palette", "cold")
        if isinstance(pal, str):
            return 1.0 if pal == "warm" else 0.0
        a = 1.0 if pal.get("from") == "warm" else 0.0
        b = 1.0 if pal.get("to") == "warm" else 0.0
        return lerp(a, b, clamp((shot.t - pal.get("delay", 0)) / max(0.01, pal.get("duration", 1))))

    def draw(self, surface: pygame.Surface, shot: Shot) -> None:
        d = shot.data
        stage = self.stage
        stage.fill(tuple(d.get("color", (0, 0, 0))))
        if d.get("bg"):
            stage.blit(assets.image(d["bg"], (WIDTH, HEIGHT), tuple(d.get("color", (40, 40, 40))), d["bg"]), (0, 0))
        props = d.get("props", [])
        for prop in (p for p in props if not p.get("front")):
            self._prop(stage, shot, prop)
        for actor in d.get("actors", []):
            self._actor(stage, shot, actor)
        for prop in (p for p in props if p.get("front")):  # bliżej oczu niż postacie, np. kołdra
            self._prop(stage, shot, prop)
        self._camera(surface, shot)
        blur = keyframes(d.get("blur"), shot.t, 0.0)
        if blur > 0.02:
            f = 1 + blur * 7
            small = pygame.transform.smoothscale(surface, (int(WIDTH / f), int(HEIGHT / f)))
            surface.blit(pygame.transform.smoothscale(small, (WIDTH, HEIGHT)), (0, 0))
        self._palette(surface, self.warmth(shot), shot.t)
        self._eyes(surface, keyframes(d.get("eyes"), shot.t, 1.0))

    def _prop(self, stage, shot, prop) -> None:
        if prop.get("image") and prop.get("optional") and not assets.exists(prop["image"]):
            prop = prop.get("fallback")
            if not prop:
                return
        x, y = prop["pos"]
        size = tuple(prop.get("size", (32, 32)))
        if "shape" in prop:  # prosty kształt rysowany w kodzie (gdy nie ma grafiki)
            for k, color in enumerate(prop.get("colors", [prop.get("color", (90, 90, 90))])):
                rect = pygame.Rect(x, y + k * 6, size[0], size[1])
                pygame.draw.ellipse(stage, tuple(color), rect)
            return
        n = prop.get("frames", 1)
        frames = assets.frames(prop["image"], size, n, (110, 96, 80), prop.get("label"))
        stage.blit(frames[shot.frames.get(prop.get("id"), prop.get("frame", 0)) % n], (x, y))

    def _actor(self, stage, shot, actor) -> None:
        """Postać z jednego obrazu (`image`, `size`); `x` to środek, `y` to stopy, `scale` to wielkość.
        Zdarzenie `walk` przesuwa ją do `to`/`y_to` i skaluje do `scale_to` (podchodzi do kamery)."""
        x, y, scale = actor.get("x", WIDTH // 2), actor.get("y", FLOOR_Y), actor.get("scale", 1.0)
        k = shot.progress(actor.get("id", ""))
        bob = 0.0
        if k is None:
            if actor.get("hidden_until_walk"):
                return
        else:
            _, ev = shot.events[actor["id"]]
            e = ease(k)
            x, y = lerp(x, ev.get("to", x), e), lerp(y, ev.get("y_to", y), e)
            scale = lerp(scale, ev.get("scale_to", scale), e)
            if k < 1:
                bob = abs(math.sin(shot.t * 5.5)) * 2 * scale  # kroki
        w, h = actor.get("size", (40, 84))
        scale = round(scale * 20) / 20  # rozmiary w cache, więc w krokach
        size = (max(1, int(w * scale)), max(1, int(h * scale)))
        img = assets.image(actor["image"], size, (150, 110, 90), actor.get("label"))
        stage.blit(img, (int(x - img.get_width() / 2), int(y - img.get_height() - bob)))

    def _eyes(self, surface, aperture: float) -> None:
        """Powieki: 0 = zamknięte (czerń), 1 = otwarte. Miękka elipsa jak przy budzeniu się."""
        level = int(clamp(aperture) * 24 + 0.5)
        if level >= 24:
            return
        if level <= 0:
            surface.fill((0, 0, 0))
            return
        if level not in self._lids:
            lid = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            lid.fill((0, 0, 0, 255))
            open_h = HEIGHT * 1.5 * level / 24
            for n in range(10, -1, -1):  # od zewnątrz do środka coraz przezroczyściej
                k = n / 10
                rect = pygame.Rect(0, 0, int(WIDTH * 1.5 * (1 - 0.35 * k)), max(1, int(open_h * (1 - 0.6 * k))))
                rect.center = (WIDTH // 2, HEIGHT // 2)
                pygame.draw.ellipse(lid, (0, 0, 0, int(255 * k)), rect)
            self._lids[level] = lid
        surface.blit(self._lids[level], (0, 0))

    def _camera(self, surface, shot) -> None:
        cam = shot.data.get("camera")
        if not cam:
            surface.blit(self.stage, (0, 0))
            return
        k = ease(shot.t / max(0.01, cam.get("duration", 10)))
        zoom = lerp(cam.get("zoom_from", 1.0), cam.get("zoom_to", 1.0), k)
        w, h = int(WIDTH / zoom), int(HEIGHT / zoom)
        fx, fy = cam.get("focus", (WIDTH // 2, HEIGHT // 2))
        fx += cam.get("pan_x", 0) * k
        fy += cam.get("pan_y", 0) * k
        x = int(clamp(fx - w / 2, 0, WIDTH - w))
        y = int(clamp(fy - h / 2, 0, HEIGHT - h))
        crop = self.stage.subsurface((x, y, w, h))
        surface.blit(pygame.transform.scale(crop, (WIDTH, HEIGHT)), (0, 0))  # nearest: piksele zostają ostre

    def _palette(self, surface, w: float, t: float) -> None:
        warm = self.film.get("warm", {})
        if w > 0:
            m = warm.get("mult", (255, 200, 138))
            s = warm.get("mult_strength", 0.45) * w
            surface.fill(tuple(int(lerp(255, c, s)) for c in m), special_flags=pygame.BLEND_RGB_MULT)
            add = tuple(int(c * w) for c in warm.get("add", (22, 12, 0)))
            surface.fill(add, special_flags=pygame.BLEND_RGB_ADD)
        g0, g1 = warm.get("grain", (0.6, 0.25))
        v0, v1 = warm.get("vignette", (1.0, 0.45))
        postfx.grain(surface, t, lerp(g0, g1, w))
        postfx.vignette(surface, lerp(v0, v1, w))


class EndingFilmScene(Scene):
    """Odgrywa ujęcia z data/ending_film.json, potem przewijane napisy i powrót do ekranu tytułowego."""

    def __init__(self, app, data: dict | None = None):
        super().__init__(app)
        self.film = data or load_ending_film()
        self.renderer = FilmRenderer(self.film)
        self.colors = {k: tuple(v) for k, v in self.film.get("colors", {}).items()}
        self.index = 0
        self.shot = Shot(self.film["shots"][0], self.film)
        self.loops: set[str] = set()
        self.phase = "film"  # film -> credits -> out
        self.t = 0.0         # czas fazy
        self.total = 0.0
        self.esc = 0.0
        self.scroll = 0.0
        for name in ("heartbeat", "entity_breath", "ending_good", "ending_bad"):
            audio.loop(name, 0.0, 1.0)

    def on_escape(self) -> bool:
        return False  # Esc trzeba przytrzymać (update)

    def _skip(self) -> None:
        self.esc = 0.0
        if self.phase == "film":
            self._credits()
        else:
            self._out()

    def _credits(self) -> None:
        self.phase, self.t, self.scroll = "credits", 0.0, 0.0
        audio.loop("music_ending", 0.7, 2.0)
        for name in self.loops - {"music_ending"}:
            audio.loop(name, 0.0, 2.0)

    def _out(self) -> None:
        if self.phase != "out":
            self.phase, self.t = "out", 0.0

    def _to_title(self) -> None:
        from .title_scene import TitleScene
        for name in self.loops | {"music_ending"}:
            audio.loop(name, 0.0, 1.0)
        self.app.switch(TitleScene)

    def credits_height(self) -> int:
        n = len(self.film.get("credits", []))
        return 32 + (n - 1) * 20 if n else 0

    def update(self, dt: float) -> None:
        self.t += dt
        self.total += dt
        inp = self.app.input
        if self.phase != "out" and inp.held("quit"):
            self.esc += dt
            if self.esc >= SKIP_HOLD:
                self._skip()
                return
        else:
            self.esc = 0.0
        if self.phase == "film":
            if inp.pressed("confirm"):
                self.shot.advance()
            self.shot.update(dt)
            self.loops |= self.shot.loops()
            if self.shot.finished:
                self.index += 1
                if self.index >= len(self.film["shots"]):
                    self._credits()
                else:
                    self.shot = Shot(self.film["shots"][self.index], self.film)
        elif self.phase == "credits":
            speed = self.film.get("credits_speed", 14) * (4 if inp.held("confirm") else 1)
            stop = HEIGHT / 2 + 10 + self.credits_height() / 2  # napisy stają na środku ekranu
            if self.scroll < stop:
                self.scroll = min(stop, self.scroll + speed * dt)
                self.t = 0.0
            elif self.t > self.film.get("credits_hold", 5.0) or inp.pressed("confirm"):
                self._out()
        elif self.phase == "out":
            audio.loop("music_ending", 0.0, 3.0)
            if self.t > 3.0:
                self._to_title()

    # --- rysowanie ----------------------------------------------------------------------------

    def draw(self, surface: pygame.Surface) -> None:
        if self.phase == "film":
            self._draw_shot(surface)
        else:
            self._draw_credits(surface)
            if self.phase == "out":
                postfx.tint(surface, (0, 0, 0), int(255 * clamp(self.t / 2.5)))
        if self.esc > 0:
            w = int(60 * clamp(self.esc / SKIP_HOLD))
            label = assets.text("Esc: pomiń", (150, 146, 136), 10)
            surface.blit(label, (WIDTH - label.get_width() - 10, 6))
            pygame.draw.rect(surface, (60, 58, 54), (WIDTH - 70, 20, 60, 2))
            pygame.draw.rect(surface, (200, 194, 180), (WIDTH - 70, 20, w, 2))

    def _draw_shot(self, surface) -> None:
        shot = self.shot
        d = shot.data
        self.renderer.draw(surface, shot)
        fin, fout = d.get("fade_in", 0), d.get("fade_out", 0)
        dark = 0.0
        if fin > 0:
            dark = max(dark, 1 - clamp(shot.t / fin))
        if fout > 0 and (shot.end_t is not None or not shot.lines):  # długość ujęcia jest już znana
            dark = max(dark, clamp((shot.t - (shot.length() - fout)) / fout))
        postfx.tint(surface, (0, 0, 0), int(255 * dark))
        line = shot.line()
        if line is not None:
            self._draw_line(surface, shot, line)
        if self.index == 0 and self.total < 6:
            hint = assets.text(self.film.get("hint", ""), (90, 88, 84), 10).copy()
            hint.set_alpha(int(255 * clamp(min(self.total - 1, 6 - self.total))))
            surface.blit(hint, (WIDTH - hint.get_width() - 8, 6))

    def _draw_line(self, surface, shot: Shot, line: dict) -> None:
        kind = line.get("type", "thought")
        if kind == "pause" or shot.lt < 0:
            return
        text = line.get("text", "")
        if kind == "caption":
            hold = line.get("hold", 2.0)
            a = clamp(shot.lt) * clamp(1.0 + hold + 1.0 - shot.lt)
            img = assets.text(text, self.colors.get("caption", (226, 220, 206)), 20).copy()
            img.set_alpha(int(255 * a))
            surface.blit(img, (WIDTH // 2 - img.get_width() // 2, HEIGHT // 2 - img.get_height() // 2))
            return
        lines = wrap_text(text, 10, BOX.width - 24)
        color = self.colors.get(kind, (226, 222, 210))
        speaker = line.get("who") if kind == "say" else None
        draw_box(surface, lines, shot.typed(), speaker, min(1.0, shot.lt * 8), color)

    def _draw_credits(self, surface) -> None:
        surface.fill((3, 3, 5))
        y = HEIGHT + 10 - self.scroll
        for i, line in enumerate(self.film.get("credits", [])):
            big = i == 0
            img = assets.text(line, (226, 220, 206) if big else (170, 166, 156), 20 if big else 10)
            if -30 < y < HEIGHT + 10:
                surface.blit(img, (WIDTH // 2 - img.get_width() // 2, int(y)))
            y += 32 if big else 20
        postfx.grain(surface, self.total, 0.5)
        postfx.vignette(surface)
