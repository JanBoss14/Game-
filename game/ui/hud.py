import pygame

from ..engine import assets
from ..engine.config import HEIGHT, WIDTH
from ..engine.state import GameState
from ..world.loader import Content


def draw_hud(surface: pygame.Surface, state: GameState, content: Content, room_name: str) -> None:
    texts = content.texts
    surface.blit(assets.text(room_name, size=10), (6, 6))

    counter = assets.text(texts["notes_counter"].format(n=len(state.notes), total=len(content.notes)), size=10)
    surface.blit(counter, (WIDTH - counter.get_width() - 6, 6))
    y = 20
    for item in state.inventory:
        name = assets.text(content.items[item]["name"], (200, 200, 160), 10)
        surface.blit(name, (WIDTH - name.get_width() - 6, y))
        y += 12

    surface.blit(assets.text(texts["controls"], (150, 150, 150), 10), (6, HEIGHT - 14))
