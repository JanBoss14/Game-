"""Plansze wstępu: krótkie zdania na czarnym tle, maszyna do pisania. E/Enter przyspiesza, Esc pomija."""
import pygame

from .engine import assets, audio, postfx
from .engine.config import HEIGHT, WIDTH
from .engine.scene import Scene
from .world.loader import load_content

CPS = 30


class IntroScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.lines = load_content().texts["intro"]
        self.i = 0
        self.t = 0.0
        self.done_t = None
        audio.loop("ambient_wind", 0.5, 2.0)

    def on_escape(self) -> bool:
        self._finish()
        return False

    def _finish(self) -> None:
        if self.done_t is None:
            self.done_t = 0.0

    def update(self, dt: float) -> None:
        self.t += dt
        if self.done_t is not None:
            self.done_t += dt
            if self.done_t > 1.2:
                from .play_scene import PlayScene
                audio.loop("ambient_wind", 0.0, 1.5)
                self.app.switch(PlayScene)
            return
        line = self.lines[self.i]
        typed = int(self.t * CPS)
        if typed < len(line) and int((self.t - dt) * CPS) != typed and line[min(typed, len(line) - 1)] != " ":
            audio.play("type", 0.18)
        if self.app.input.pressed("confirm"):
            if typed < len(line):
                self.t = len(line) / CPS
            else:
                self._next()
        elif self.t > len(line) / CPS + 2.2:
            self._next()

    def _next(self) -> None:
        self.i += 1
        self.t = 0.0
        if self.i >= len(self.lines):
            self.i = len(self.lines) - 1
            self._finish()

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((4, 4, 6))
        y = HEIGHT // 2 - len(self.lines) * 8
        for k in range(self.i + 1):
            line = self.lines[k]
            shown = line if k < self.i else line[: int(self.t * CPS)]
            col = (130, 126, 120) if k < self.i else (226, 220, 206)
            img = assets.text(shown, col, 10)
            surface.blit(img, (WIDTH // 2 - assets.font(10).size(line)[0] // 2, y + k * 16))
        hint = assets.text("E dalej   Esc pomiń", (70, 70, 66), 10)
        surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 14))
        postfx.grain(surface, self.t + self.i, 0.6)
        postfx.vignette(surface)
        if self.done_t is not None:
            postfx.tint(surface, (0, 0, 0), int(255 * min(1.0, self.done_t / 1.0)))
