"""Mapa światła: tło w kolorze otoczenia + addytywne źródła, nakładana mnożeniem na scenę.

Stożek latarki, okrągłe lampy i smugi księżyca są generowane w kodzie (numpy) i trzymane w cache.
"""
import math

import numpy as np
import pygame

from .config import HEIGHT, WIDTH

_cache: dict = {}


def _to_surface(arr: np.ndarray, color) -> pygame.Surface:
    """arr: (w, h) 0..1 -> powierzchnia RGB z kolorem przemnożonym przez intensywność."""
    w, h = arr.shape
    surf = pygame.Surface((w, h))
    rgb = pygame.surfarray.pixels3d(surf)
    for i in range(3):
        rgb[:, :, i] = np.clip(arr * color[i], 0, 255).astype(np.uint8)
    del rgb
    return surf


def cone(length: int = 250, half_angle: float = 0.33, color=(255, 238, 205), level: float = 1.0) -> pygame.Surface:
    """Stożek latarki skierowany w prawo; źródło w punkcie (0, wysokość/2)."""
    key = ("cone", length, half_angle, color, round(level, 2))
    if key in _cache:
        return _cache[key]
    h = int(2 * length * math.tan(half_angle)) + 40
    xs, ys = np.mgrid[0:length, 0:h].astype(np.float32)
    dy = ys - h / 2
    dist = np.sqrt(xs * xs + dy * dy)
    ang = np.abs(np.arctan2(dy, np.maximum(xs, 0.5)))
    # miękka krawędź stożka i jaśniejszy środek (hot spot)
    edge = np.clip((half_angle - ang) / (half_angle * 0.55), 0, 1)
    edge = edge * edge * (3 - 2 * edge)
    hot = np.exp(-((ang / (half_angle * 0.45)) ** 2)) * 0.45
    fall = np.clip(1 - dist / length, 0, 1) ** 0.9
    near = np.clip(dist / 14.0, 0, 1)  # przy samym odbłyśniku stożek dopiero się otwiera
    val = edge * (0.85 + hot) * fall * near
    # delikatne "pierścienie" odbłyśnika
    val *= 1 + 0.07 * np.sin(dist * 0.16) * edge
    val = np.clip(val * level - 0.012, 0, 1.25)  # zero poza stożkiem: bez prostokątnej poświaty
    surf = _to_surface(val, color)
    _cache[key] = surf
    return surf


def cone_left(**kw) -> pygame.Surface:
    key = ("cone_left", tuple(sorted(kw.items())))
    if key not in _cache:
        _cache[key] = pygame.transform.flip(cone(**kw), True, False)
    return _cache[key]


def radial(radius: int, color, power: float = 1.6) -> pygame.Surface:
    key = ("radial", radius, tuple(color), power)
    if key in _cache:
        return _cache[key]
    size = radius * 2
    xs, ys = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.sqrt((xs - radius) ** 2 + (ys - radius) ** 2) / radius
    val = np.clip(np.clip(1 - d, 0, 1) ** power - 0.01, 0, 1)
    surf = _to_surface(val, color)
    _cache[key] = surf
    return surf


def shaft(w: int, h: int, spread: int, color) -> pygame.Surface:
    """Smuga światła z okna: od góry (szerokość w) w dół, rozszerza się o `spread` w prawo."""
    key = ("shaft", w, h, spread, tuple(color))
    if key in _cache:
        return _cache[key]
    tw = w + spread + 2
    val = np.zeros((tw, h), np.float32)
    for y in range(h):
        t = y / max(1, h - 1)
        x0 = t * spread * 0.9
        x1 = w + t * spread
        xs = np.arange(tw, dtype=np.float32)
        inside = np.clip(np.minimum(xs - x0, x1 - xs) / 6.0, 0, 1)
        val[:, y] = inside * (1 - t * 0.55)
    surf = _to_surface(val, color)
    _cache[key] = surf
    return surf


class LightMap:
    def __init__(self):
        self.surface = pygame.Surface((WIDTH, HEIGHT))

    def begin(self, ambient) -> None:
        self.surface.fill(ambient)

    def add(self, light: pygame.Surface, pos, alpha: float = 1.0) -> None:
        if alpha <= 0.01:
            return
        if alpha < 0.99:
            light = light.copy()
            v = int(255 * alpha)
            light.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        self.surface.blit(light, (int(pos[0]), int(pos[1])), special_flags=pygame.BLEND_RGB_ADD)

    def apply(self, target: pygame.Surface) -> None:
        target.blit(self.surface, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def brightness_at(self, x: int, y: int) -> float:
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            r, g, b = self.surface.get_at((x, y))[:3]
            return (r + g + b) / 765
        return 0.0
