"""Zakończenia (data/endings.json): ilustracja + strony tekstu + statystyki + napisy końcowe."""
import math
import random

import pygame

from .engine import assets, audio, postfx
from .engine.config import HEIGHT, WIDTH
from .engine.scene import Scene
from .world.loader import load_content

CPS = 34


class EndingScene(Scene):
    def __init__(self, app, kind: str = "bad"):
        super().__init__(app)
        self.content = load_content()
        self.kind = kind
        self.data = self.content.endings[kind]
        self.pages = list(self.data["pages"])
        self.page = 0
        self.t = 0.0
        self.total = 0.0
        self.phase = "pages"  # pages -> stats -> credits
        self.snow = [[random.uniform(0, WIDTH), random.uniform(0, 150), random.uniform(6, 20)] for _ in range(60)]
        audio.loop("heartbeat", 0.0, 0.5)
        audio.loop("entity_breath", 0.0, 0.5)
        audio.loop("radio_static", 0.0, 0.5)
        audio.loop("ending_good" if kind == "good" else "ending_bad", 0.75, 3.0)

    def on_escape(self) -> bool:
        self._to_title()
        return False

    def _to_title(self) -> None:
        from .title_scene import TitleScene
        audio.loop("ending_good", 0.0, 1.0)
        audio.loop("ending_bad", 0.0, 1.0)
        self.app.switch(TitleScene)

    def update(self, dt: float) -> None:
        self.t += dt
        self.total += dt
        for s in self.snow:
            s[1] += s[2] * dt
            if s[1] > 150:
                s[1] = 0
                s[0] = random.uniform(0, WIDTH)
        inp = self.app.input
        if self.phase == "pages":
            page = self.pages[self.page]
            typed = self.t * CPS
            if inp.pressed("confirm"):
                if typed < len(page):
                    self.t = len(page) / CPS
                else:
                    self._next()
            elif typed > len(page) + CPS * 4.5:
                self._next()
        elif self.phase == "stats":
            if inp.pressed("confirm") or self.t > 9:
                self.phase, self.t = "credits", 0.0
        elif self.phase == "credits":
            if inp.pressed("confirm") or self.t > 16:
                self._to_title()

    def _next(self) -> None:
        self.page += 1
        self.t = 0.0
        audio.play("ui_tick", 0.3)
        if self.page >= len(self.pages):
            self.page = len(self.pages) - 1
            self.phase = "stats"

    def _illustration(self, surface: pygame.Surface) -> None:
        name = f"ending_{self.kind}"
        img = assets.image(name, (WIDTH, 150), (18, 20, 28))
        surface.blit(img, (0, 0))
        if self.kind == "good":
            for x, y, sp in self.snow:
                surface.set_at((int(x), int(y)), (200, 200, 210))
        else:
            # pulsująca szczelina światła pod drzwiami gaśnie
            a = max(0.0, 1 - self.total / 20)
            pygame.draw.rect(surface, (int(200 * a), int(160 * a), int(90 * a)), (WIDTH // 2 - 22, 142, 44, 2))
        fade = pygame.Surface((WIDTH, 40), pygame.SRCALPHA)
        for i in range(40):
            pygame.draw.line(fade, (4, 4, 6, int(255 * i / 40)), (0, i), (WIDTH, i))
        surface.blit(fade, (0, 112))

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((4, 4, 6))
        st = self.app.state
        if self.phase in ("pages", "stats"):
            self._illustration(surface)
            title = assets.text(self.data["title"], (220, 200, 160) if self.kind == "good" else (200, 90, 80), 20)
            surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 156))
        if self.phase == "pages":
            from .ui.textwrap import wrap_text
            page = self.pages[self.page]
            shown = int(self.t * CPS)
            y = 186
            for line in wrap_text(page, 10, 400):
                part = line[:max(0, shown)]
                shown -= len(line) + 1
                if part:
                    img = assets.text(part, (222, 216, 202), 10)
                    surface.blit(img, (WIDTH // 2 - assets.font(10).size(line)[0] // 2, y))
                y += 13
            n = assets.text(f"{self.page + 1}/{len(self.pages)}   E dalej", (80, 80, 76), 10)
            surface.blit(n, (WIDTH // 2 - n.get_width() // 2, HEIGHT - 14))
        elif self.phase == "stats":
            mins, secs = int(st.play_time // 60), int(st.play_time % 60)
            lines = [f"Notatki: {len(st.notes)}/{len(self.content.notes)}", f"Czas: {mins}:{secs:02d}",
                     f"Spotkania z ciemnością: {st.deaths}"]
            if self.kind == "bad":
                lines.append(self.content.endings["hint_bad"].format(
                    n=len(st.notes), total=len(self.content.notes), need=self.content.endings.get("threshold", 6)))
            y = 186
            for line in lines:
                img = assets.text(line, (190, 186, 176), 10)
                surface.blit(img, (WIDTH // 2 - img.get_width() // 2, y))
                y += 14
        else:
            credits = self.content.texts["credits"]
            y = HEIGHT // 2 - len(credits) * 9
            for i, line in enumerate(credits):
                a = max(0.0, min(1.0, (self.t - i * 0.8) / 1.2))
                img = assets.text(line, (210, 204, 190) if i == 0 else (130, 128, 120), 20 if i == 0 else 10).copy()
                img.set_alpha(int(255 * a))
                surface.blit(img, (WIDTH // 2 - img.get_width() // 2, y))
                y += 26 if i == 0 else 15
            tag = assets.text(self.content.texts["tagline"], (150, 60, 50), 10).copy()
            tag.set_alpha(int(255 * max(0.0, min(1.0, (self.t - 7) / 2))) if math.sin(self.t * 3) > -0.9 else 0)
            surface.blit(tag, (WIDTH // 2 - tag.get_width() // 2, HEIGHT - 30))
        postfx.grain(surface, self.total, 0.6)
        postfx.vignette(surface)
        postfx.tint(surface, (0, 0, 0), int(255 * max(0.0, 1 - self.total / 1.5)))
