import pygame

from ..engine import assets
from ..engine.config import HEIGHT, WIDTH
from .textwrap import wrap_text

BOX = pygame.Rect((WIDTH - 440) // 2, HEIGHT - 70, 440, 60)
MAX_LINES = 3
LINE_H = 12


class DialogueBox:
    """Kolejka stron tekstu na dole ekranu; E przechodzi dalej."""

    def __init__(self):
        self.pages: list[list[str]] = []

    @property
    def active(self) -> bool:
        return bool(self.pages)

    def show(self, messages: list[str]) -> None:
        for message in messages:
            lines = wrap_text(message, 10, BOX.width - 20)
            for i in range(0, len(lines), MAX_LINES):
                self.pages.append(lines[i:i + MAX_LINES])

    def advance(self) -> None:
        if self.pages:
            self.pages.pop(0)

    def close(self) -> None:
        self.pages.clear()

    def draw(self, surface: pygame.Surface) -> None:
        if not self.pages:
            return
        panel = assets.image("dialogue_box", BOX.size, (16, 16, 20))
        surface.blit(panel, BOX.topleft)
        for i, line in enumerate(self.pages[0]):
            surface.blit(assets.text(line, size=10), (BOX.x + 10, BOX.y + 8 + i * LINE_H))
        more = assets.text("[E]" if len(self.pages) == 1 else "[E] ▼", (150, 150, 150), 10)
        surface.blit(more, (BOX.right - more.get_width() - 8, BOX.bottom - more.get_height() - 4))
