"""Pionowe menu (tytuł, pauza, koniec gry)."""
import pygame

from ..engine import assets, audio


class Menu:
    def __init__(self, options: list[tuple[str, str]]):
        self.options = options  # [(id, etykieta)]
        self.index = 0
        self.t = 0.0

    def update(self, inp, dt: float = 1 / 60) -> str | None:
        self.t += dt
        if inp.pressed("up") or inp.pressed("left"):
            self.index = (self.index - 1) % len(self.options)
            audio.play("ui_move", 0.45)
        if inp.pressed("down") or inp.pressed("right"):
            self.index = (self.index + 1) % len(self.options)
            audio.play("ui_move", 0.45)
        if inp.pressed("confirm"):
            audio.play("ui_select", 0.6)
            return self.options[self.index][0]
        return None

    def draw(self, surface: pygame.Surface, cx: int, y: int, spacing: int = 16, size: int = 10) -> None:
        for i, (_, label) in enumerate(self.options):
            sel = i == self.index
            col = (236, 226, 200) if sel else (128, 124, 118)
            img = assets.text(label, col, size)
            x = cx - img.get_width() // 2
            surface.blit(img, (x, y + i * spacing))
            if sel:
                blink = int(self.t * 3) % 2 == 0
                mark = assets.text(">", (200, 80, 60) if blink else (150, 60, 50), size)
                surface.blit(mark, (x - 12, y + i * spacing))
