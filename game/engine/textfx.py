"""Efekty tekstu: maszyna do pisania, drżące litery, napisy cyrylicą (ten sam font main.ttf)."""
import math
import random

import pygame

from . import assets


def typewriter(text: str, elapsed: float, cps: float = 45.0) -> str:
    return text[: int(elapsed * cps)]


def shaky(surface: pygame.Surface, string: str, pos, color, size: int, t: float, amount: float = 1.0) -> None:
    """Każda litera lekko drga (napisy farbą, szepty)."""
    x, y = pos
    font = assets.font(size)
    for i, ch in enumerate(string):
        glyph = assets.text(ch, color, size, None)
        dx = math.sin(t * 7 + i * 1.7) * 0.6 * amount
        dy = math.cos(t * 5 + i * 2.3) * 0.8 * amount
        surface.blit(glyph, (x + dx, y + dy))
        x += font.size(ch)[0]


def painted(string: str, color, size: int = 10, drip_seed: int = 0) -> pygame.Surface:
    """Napis jak farbą na ścianie: tekst + zacieki."""
    key = ("painted", string, color, size, drip_seed)
    cache = assets._cache
    if key in cache:
        return cache[key]
    base = assets.font(size).render(string, False, color)
    w, h = base.get_size()
    surf = pygame.Surface((w + 2, h + 8), pygame.SRCALPHA)
    surf.blit(base, (1, 0))
    rng = random.Random(drip_seed or hash(string) & 0xFFFF)
    drip = tuple(max(0, c - 25) for c in color)
    for _ in range(max(2, w // 14)):
        x = rng.randrange(2, w)
        # zaciek tylko pod pikselem litery
        col = [y for y in range(h) if base.get_at((min(x - 1, w - 1), y)).a > 0]
        if not col:
            continue
        length = rng.randint(2, 7)
        pygame.draw.line(surf, drip, (x, col[-1] + 1), (x, col[-1] + length))
    cache[key] = surf
    return surf
