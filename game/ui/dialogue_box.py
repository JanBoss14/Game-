import pygame

from ..engine import assets, audio
from ..engine.config import HEIGHT, WIDTH
from .textwrap import wrap_text

BOX = pygame.Rect((WIDTH - 440) // 2, HEIGHT - 66, 440, 58)
MAX_LINES = 3
LINE_H = 13
CPS = 52
TEXT = (226, 222, 210)


class DialogueBox:
    """Kolejka stron tekstu na dole ekranu; E przechodzi dalej (pierwsze E dopisuje stronę do końca)."""

    def __init__(self):
        self.pages: list[tuple[list[str], str | None]] = []
        self.t = 0.0
        self.open_t = 0.0

    @property
    def active(self) -> bool:
        return bool(self.pages)

    def show(self, messages: list[str], speaker: str | None = None) -> None:
        if not self.pages:
            self.t = 0.0
            self.open_t = 0.0
        for message in messages:
            lines = wrap_text(message, 10, BOX.width - 24)
            for i in range(0, len(lines), MAX_LINES):
                self.pages.append((lines[i:i + MAX_LINES], speaker))

    def _page_len(self) -> int:
        return sum(len(l) for l in self.pages[0][0]) if self.pages else 0

    @property
    def typing(self) -> bool:
        return self.pages and self.t * CPS < self._page_len()

    def advance(self) -> None:
        if not self.pages:
            return
        if self.typing:
            self.t = 999
            return
        self.pages.pop(0)
        self.t = 0.0
        audio.play("ui_tick", 0.35)

    def close(self) -> None:
        self.pages.clear()

    def update(self, dt: float) -> None:
        if self.pages:
            before = int(self.t * CPS)
            self.t += dt
            self.open_t += dt
            if int(self.t * CPS) // 3 != before // 3 and self.typing:
                audio.play("type", 0.12)

    def draw(self, surface: pygame.Surface) -> None:
        if not self.pages:
            return
        lines, speaker = self.pages[0]
        hint = None
        if not self.typing and int(self.open_t * 2.5) % 2 == 0:
            hint = "[E]" if len(self.pages) == 1 else "[E] dalej"
        draw_box(surface, lines, int(self.t * CPS), speaker, min(1.0, self.open_t * 8), hint=hint)


def draw_box(surface: pygame.Surface, lines: list[str], shown: int, speaker: str | None = None,
             open_a: float = 1.0, color=TEXT, hint: str | None = None) -> None:
    """Okno dialogowe na dole ekranu: `shown` pierwszych znaków z `lines` (też dla filmu końcowego)."""
    rect = BOX.move(0, int((1 - open_a) * 8))
    panel = assets.image("dialogue_box", BOX.size, (14, 14, 18))
    surface.blit(panel, rect.topleft)
    if not assets.exists("dialogue_box"):
        pygame.draw.rect(surface, (70, 66, 60), rect, 1)
    if speaker:
        tag = assets.text(speaker, (220, 120, 90), 10)
        pygame.draw.rect(surface, (14, 14, 18), (rect.x + 8, rect.y - 9, tag.get_width() + 8, 12))
        surface.blit(tag, (rect.x + 12, rect.y - 10))
    for i, line in enumerate(lines):
        part = line[:max(0, shown)]
        shown -= len(line)
        if part:
            surface.blit(assets.text(part, color, 10), (rect.x + 12, rect.y + 7 + i * LINE_H))
    if hint:
        more = assets.text(hint, (150, 146, 136), 10)
        surface.blit(more, (rect.right - more.get_width() - 8, rect.bottom - more.get_height() - 3))
