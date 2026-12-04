import pygame

from ..engine import assets
from ..engine.config import HEIGHT, WIDTH
from ..engine.state import GameState
from ..world.loader import Content
from .textwrap import wrap_text

PANEL = pygame.Rect((WIDTH - 260) // 2, (HEIGHT - 180) // 2 - 10, 260, 180)
INK = (35, 28, 22)


class Notebook:
    """Notatnik z zebranymi notatkami (Tab). Strony przełączane A/D."""

    def __init__(self, content: Content):
        self.content = content
        self.open = False
        self.index = 0

    def _ids(self, state: GameState) -> list[str]:
        return sorted(state.notes)

    def show(self, state: GameState, note_id: str | None = None) -> None:
        ids = self._ids(state)
        self.index = ids.index(note_id) if note_id in ids else max(0, len(ids) - 1)
        self.open = True

    def close(self) -> None:
        self.open = False

    def handle(self, inp, state: GameState) -> None:
        n = len(self._ids(state))
        if n:
            if inp.pressed("right"):
                self.index = (self.index + 1) % n
            if inp.pressed("left"):
                self.index = (self.index - 1) % n

    def draw(self, surface: pygame.Surface, state: GameState) -> None:
        if not self.open:
            return
        texts = self.content.texts
        surface.blit(assets.image("note_paper", PANEL.size, (205, 195, 150)), PANEL.topleft)
        ids = self._ids(state)
        if not ids:
            surface.blit(assets.text(texts["notebook_empty"], INK, 10, None), (PANEL.x + 12, PANEL.y + 14))
            return
        note = self.content.notes[ids[self.index]]
        surface.blit(assets.text(note["title"], INK, 10, None), (PANEL.x + 12, PANEL.y + 10))
        for i, line in enumerate(wrap_text(note["text"], 10, PANEL.width - 24)):
            surface.blit(assets.text(line, INK, 10, None), (PANEL.x + 12, PANEL.y + 30 + i * 12))
        nav = assets.text(texts["notebook_nav"].format(i=self.index + 1, n=len(ids)), INK, 10, None)
        surface.blit(nav, (PANEL.centerx - nav.get_width() // 2, PANEL.bottom - 18))
