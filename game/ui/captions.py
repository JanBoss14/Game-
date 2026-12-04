"""Podpisy zdarzeń dźwiękowych i myśli bohatera (widoczne także bez dźwięku)."""
import pygame

from ..engine import assets
from ..engine.config import HEIGHT, WIDTH
from .textwrap import wrap_text


class Captions:
    def __init__(self):
        self.items: list[list] = []  # [tekst, czas, długość, kolor]

    def add(self, text: str, seconds: float = 4.0, color=(178, 176, 196)) -> None:
        self.items = [i for i in self.items if i[0] != text][-1:]
        self.items.append([text, 0.0, seconds, color])

    def clear(self) -> None:
        self.items.clear()

    def update(self, dt: float) -> None:
        for i in self.items:
            i[1] += dt
        self.items = [i for i in self.items if i[1] < i[2]]

    def draw(self, surface: pygame.Surface, y_base: int = HEIGHT - 84) -> None:
        y = y_base
        for text, t, dur, color in reversed(self.items):
            a = min(1.0, t / 0.4, (dur - t) / 0.8)
            lines = wrap_text(text, 10, 360)
            for line in reversed(lines):
                img = assets.text(line, color, 10).copy()
                img.set_alpha(int(255 * max(0.0, a)))
                surface.blit(img, (WIDTH // 2 - img.get_width() // 2, y))
                y -= 12
            y -= 4
