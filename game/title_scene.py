"""Ekran tytułowy: nocny blok w śnieżycy, jedno migające okno, menu."""
import math
import random

import pygame

from .engine import assets, audio, postfx
from .engine.config import HEIGHT, TITLE, WIDTH
from .engine.scene import Scene
from .ui.menu import Menu
from .world.loader import load_content


class TitleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.content = load_content()
        t = self.content.texts
        self.menu = Menu([("new", t["menu_new"]), ("controls", t["menu_controls"]), ("quit", t["menu_quit"])])
        self.t = 0.0
        self.controls = False
        self.leaving = None
        self.snow = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(8, 30), random.random()]
                     for _ in range(140)]
        audio.loop("ambient_title", 0.7, 2.0)
        audio.loop("ambient_flat", 0.0, 0.5)

    def on_escape(self) -> bool:
        if self.controls:
            self.controls = False
            return False
        return True

    def update(self, dt: float) -> None:
        self.t += dt
        for s in self.snow:
            s[1] += s[2] * dt
            s[0] += math.sin(self.t * 0.6 + s[3] * 6) * 6 * dt - 4 * dt
            if s[1] > HEIGHT:
                s[1] = -2
                s[0] = random.uniform(0, WIDTH + 40)
        if self.leaving is not None:
            self.leaving += dt
            if self.leaving > 1.6:
                from .prologue_scene import PrologueScene
                audio.loop("ambient_title", 0.0, 1.0)
                self.app.new_game()
                self.app.switch(PrologueScene)
            return
        inp = self.app.input
        if self.controls:
            if inp.pressed("confirm"):
                self.controls = False
            return
        choice = self.menu.update(inp, dt)
        if choice == "new":
            self.leaving = 0.0
            audio.play("power_down", 0.6)
        elif choice == "controls":
            self.controls = True
        elif choice == "quit":
            self.app.running = False

    def draw(self, surface: pygame.Surface) -> None:
        bg = assets.image("title_bg", (WIDTH, HEIGHT), (12, 14, 22))
        surface.blit(bg, (0, 0))
        # migające okno (jedyne światło w bloku)
        flick = 1.0 if (self.t % 5.3) > 0.35 else random.choice((0.0, 0.6))
        if self.leaving is not None:
            flick = 0.0 if self.leaving > 0.25 else flick
        win = pygame.Rect(258, 138, 9, 11)
        if flick > 0:
            glow = pygame.Surface((40, 40), pygame.SRCALPHA)
            for r in range(20, 0, -2):
                pygame.draw.circle(glow, (255, 200, 120, int(6 * flick)), (20, 20), r)
            surface.blit(glow, (win.centerx - 20, win.centery - 20))
            pygame.draw.rect(surface, (int(230 * flick), int(180 * flick), int(110 * flick)), win)
            pygame.draw.line(surface, (30, 24, 20), (win.centerx, win.top), (win.centerx, win.bottom))
            # sylwetka w oknie, co jakiś czas
            if (self.t % 11) > 8.5:
                pygame.draw.rect(surface, (20, 16, 14), (win.x + 2, win.y + 3, 3, 8))
                pygame.draw.rect(surface, (20, 16, 14), (win.x + 2, win.y + 1, 3, 3))
        for x, y, sp, ph in self.snow:
            c = 150 + int(80 * ph)
            if sp > 22:
                pygame.draw.rect(surface, (c, c, c + 10), (int(x), int(y), 2, 2))
            else:
                surface.set_at((int(x) % WIDTH, int(y)), (c - 30, c - 30, c - 20))
        # tytuł
        title_a = min(1.0, self.t / 2.5)
        line1 = assets.text("CZY NA PEWNO", (190, 186, 176), 20).copy()
        line2 = assets.text("JESTEM TU SAM?", (226, 220, 206), 20).copy()
        for img, y in ((line1, 18), (line2, 40)):
            img.set_alpha(int(255 * title_a))
            jitter = 1 if random.random() < 0.03 else 0
            surface.blit(img, (WIDTH // 2 - img.get_width() // 2 + jitter, y))
        sub = assets.text("horror o prądzie, ciemności i o tym, kto stoi za tobą", (120, 118, 112), 10).copy()
        sub.set_alpha(int(255 * max(0.0, min(1.0, (self.t - 1.2) / 2))))
        surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 66))
        if self.controls:
            from .play_scene import draw_controls
            postfx.tint(surface, (0, 0, 0), 170)
            draw_controls(surface, self.content.texts, 70)
        elif self.leaving is None:
            band = pygame.Surface((WIDTH, 90), pygame.SRCALPHA)
            for i in range(90):
                pygame.draw.line(band, (4, 4, 8, min(200, i * 5)), (0, i), (WIDTH, i))
            surface.blit(band, (0, HEIGHT - 90))
            self.menu.draw(surface, WIDTH // 2, 204)
            hint = assets.text(self.content.texts["menu_hint"], (90, 90, 86), 10)
            surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 14))
        postfx.grain(surface, self.t, 0.7)
        postfx.vignette(surface)
        if self.leaving is not None:
            postfx.tint(surface, (0, 0, 0), int(255 * min(1.0, self.leaving / 1.4)))
        pygame.display.set_caption(TITLE)
