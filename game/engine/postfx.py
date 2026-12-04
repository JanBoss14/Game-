"""Efekty ekranu: winieta, ziarno, drżenie, przebarwienia. Wszystko generowane w kodzie (bez plików)."""
import math
import random

import numpy as np
import pygame

from .config import HEIGHT, WIDTH

_vignette = None
_grain: list[pygame.Surface] = []


def _make_vignette() -> pygame.Surface:
    ys, xs = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    nx = (xs - WIDTH / 2) / (WIDTH / 2)
    ny = (ys - HEIGHT / 2) / (HEIGHT / 2)
    d = np.sqrt(nx * nx * 0.85 + ny * ny * 1.1)
    a = np.clip((d - 0.55) / 0.75, 0, 1) ** 1.6 * 235
    surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    alpha = pygame.surfarray.pixels_alpha(surf)
    alpha[:, :] = a.T.astype(np.uint8)
    del alpha
    return surf


def _make_grain(n: int = 6) -> list[pygame.Surface]:
    rng = np.random.default_rng(7)
    out = []
    for _ in range(n):
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        rgb = pygame.surfarray.pixels3d(surf)
        v = rng.integers(0, 255, (WIDTH, HEIGHT), dtype=np.uint8)
        rgb[:, :, 0] = v
        rgb[:, :, 1] = v
        rgb[:, :, 2] = v
        del rgb
        alpha = pygame.surfarray.pixels_alpha(surf)
        alpha[:, :] = (rng.random((WIDTH, HEIGHT)) < 0.5) * 14
        del alpha
        out.append(surf)
    return out


def vignette(surface: pygame.Surface, strength: float = 1.0) -> None:
    global _vignette
    if _vignette is None:
        _vignette = _make_vignette()
    if strength > 0:
        # uwaga: set_alpha(None) wyłączyłoby przezroczystość piksela i zaczerniło ekran
        _vignette.set_alpha(int(255 * min(1.0, strength)))
        surface.blit(_vignette, (0, 0))


def grain(surface: pygame.Surface, t: float, amount: float = 1.0) -> None:
    global _grain
    if not _grain:
        _grain = _make_grain()
    g = _grain[int(t * 24) % len(_grain)]
    g.set_alpha(int(255 * max(0.0, min(1.0, amount))))
    surface.blit(g, (0, 0))


def tint(surface: pygame.Surface, color, alpha: int) -> None:
    if alpha <= 0:
        return
    veil = pygame.Surface((WIDTH, HEIGHT))
    veil.fill(color)
    veil.set_alpha(alpha)
    surface.blit(veil, (0, 0))


def glitch(surface: pygame.Surface, amount: float) -> None:
    """Poziome przesunięcia pasków obrazu (przy bliskości postaci)."""
    if amount <= 0.02:
        return
    copy = surface.copy()
    for _ in range(int(1 + amount * 6)):
        y = random.randrange(0, HEIGHT - 4)
        h = random.randint(1, int(2 + amount * 10))
        dx = random.randint(-int(1 + amount * 8), int(1 + amount * 8))
        surface.blit(copy, (dx, y), (0, y, WIDTH, h))


def shake_offset(t: float, amount: float) -> tuple[int, int]:
    if amount <= 0:
        return 0, 0
    return (int(math.sin(t * 61.0) * amount * 3), int(math.cos(t * 47.0) * amount * 2))
