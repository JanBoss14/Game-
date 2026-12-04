import pygame

from ..engine import assets, audio
from ..engine.config import HEIGHT, WIDTH
from ..engine.state import GameState
from ..world.loader import Content
from .textwrap import wrap_text

PANEL = pygame.Rect((WIDTH - 260) // 2, (HEIGHT - 180) // 2 - 8, 260, 180)
INK = (38, 30, 24)
FADED = (110, 96, 80)


class Notebook:
    """Notatnik (Tab): zebrane notatki (A/D) i zawartość kieszeni (W/S przełącza zakładki)."""

    def __init__(self, content: Content):
        self.content = content
        self.open = False
        self.index = 0
        self.tab = 0  # 0 notatki, 1 kieszenie
        self.t = 0.0

    def _ids(self, state: GameState) -> list[str]:
        return sorted(state.notes)

    def show(self, state: GameState, note_id: str | None = None) -> None:
        ids = self._ids(state)
        self.index = ids.index(note_id) if note_id in ids else max(0, len(ids) - 1)
        self.tab = 0
        self.open = True
        self.t = 0.0
        audio.play("paper", 0.5)

    def close(self) -> None:
        self.open = False

    def handle(self, inp, state: GameState) -> None:
        self.t += 1 / 60
        n = len(self._ids(state))
        if inp.pressed("up") or inp.pressed("down"):
            self.tab = 1 - self.tab
            audio.play("paper", 0.3)
        if self.tab == 0 and n:
            if inp.pressed("right"):
                self.index = (self.index + 1) % n
                audio.play("paper", 0.3)
            if inp.pressed("left"):
                self.index = (self.index - 1) % n
                audio.play("paper", 0.3)

    def draw(self, surface: pygame.Surface, state: GameState) -> None:
        if not self.open:
            return
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        surface.blit(dim, (0, 0))
        texts = self.content.texts
        surface.blit(assets.image("note_paper", PANEL.size, (205, 195, 150)), PANEL.topleft)
        # zakładki
        for i, label in enumerate((texts["notebook_title"], texts["notebook_items"])):
            tab = pygame.Rect(PANEL.x + 10 + i * 86, PANEL.y - 13, 80, 13)
            pygame.draw.rect(surface, (205, 195, 150) if i == self.tab else (150, 140, 108), tab)
            t = assets.text(label, INK if i == self.tab else FADED, 10, None)
            surface.blit(t, (tab.centerx - t.get_width() // 2, tab.y))
        hint = assets.text("W/S zakładka   Tab zamknij", (150, 150, 140), 10)
        surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 14))
        if self.tab == 1:
            self._draw_items(surface, state)
            return
        ids = self._ids(state)
        if not ids:
            surface.blit(assets.text(texts["notebook_empty"], INK, 10, None), (PANEL.x + 14, PANEL.y + 16))
            return
        note = self.content.notes[ids[self.index]]
        surface.blit(assets.text(note["title"], (120, 36, 30), 10, None), (PANEL.x + 14, PANEL.y + 10))
        pygame.draw.line(surface, FADED, (PANEL.x + 14, PANEL.y + 24), (PANEL.right - 14, PANEL.y + 24))
        y = PANEL.y + 30
        for line in wrap_text(note["text"], 10, PANEL.width - 28):
            if line:
                surface.blit(assets.text(line, INK, 10, None), (PANEL.x + 14, y))
            y += 12 if line else 6
        nav = assets.text(texts["notebook_nav"].format(i=self.index + 1, n=len(ids)), FADED, 10, None)
        surface.blit(nav, (PANEL.centerx - nav.get_width() // 2, PANEL.bottom - 16))

    def _draw_items(self, surface: pygame.Surface, state: GameState) -> None:
        y = PANEL.y + 12
        seen = []
        for item in state.inventory:
            if item in seen:
                continue
            seen.append(item)
            data = self.content.items[item]
            icon = assets.image(data.get("icon", f"item_{item}"), (16, 16), (200, 180, 60))
            surface.blit(icon, (PANEL.x + 12, y))
            n = state.count(item)
            name = data["name"] + (f" x{n}" if n > 1 else "")
            surface.blit(assets.text(name, INK, 10, None), (PANEL.x + 34, y))
            for line in wrap_text(data.get("desc", ""), 10, PANEL.width - 50):
                y += 11
                surface.blit(assets.text(line, FADED, 10, None), (PANEL.x + 34, y))
            y += 16
        if not seen:
            surface.blit(assets.text("Puste kieszenie.", INK, 10, None), (PANEL.x + 14, PANEL.y + 16))
