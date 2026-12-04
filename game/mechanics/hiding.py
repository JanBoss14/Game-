"""Kryjówki (szafa, wnęka, zasłona): Q/E. W środku latarka gaśnie, a widok zawęża się do szczeliny."""
import math

import pygame

from ..engine import audio
from ..engine.config import HEIGHT, WIDTH


class Hiding:
    def __init__(self):
        self.spot = None  # Interactable
        self.t = 0.0
        self._light_before = True
        self.cooldown = 0.0

    @property
    def active(self) -> bool:
        return self.spot is not None

    def enter(self, obj, player, state) -> None:
        self.spot = obj
        self.t = 0.0
        self._light_before = state.flashlight_on
        state.flashlight_on = False
        player.hidden = True
        player.x = obj.rect.centerx
        audio.play("wardrobe", 0.7)

    def exit(self, player, state) -> None:
        self.spot = None
        player.hidden = False
        state.flashlight_on = self._light_before
        self.cooldown = 0.4
        audio.play("wardrobe", 0.6)

    def update(self, dt: float) -> None:
        self.t += dt
        self.cooldown = max(0.0, self.cooldown - dt)

    def draw_overlay(self, surface: pygame.Surface, cam_x: int, fear: float) -> None:
        if not self.spot:
            return
        cx = self.spot.rect.centerx - cam_x
        breath = math.sin(self.t * (2.0 + fear * 5)) * (1.5 + fear * 2)
        half = int(26 + breath)
        open_t = min(1.0, self.t * 4)
        half = int(half * open_t)
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 250))
        # szczelina między drzwiami szafy, z miękką krawędzią
        for i in range(10):
            w = half + 18 - i * 2
            pygame.draw.rect(veil, (0, 0, 0, 250 - i * 25), (cx - w, 0, w * 2, HEIGHT))
        pygame.draw.rect(veil, (0, 0, 0, 0), (cx - half, 0, half * 2, HEIGHT))
        surface.blit(veil, (0, 0))
        # deski drzwi szafy
        pygame.draw.line(surface, (26, 20, 16), (cx - half - 1, 0), (cx - half - 1, HEIGHT), 2)
        pygame.draw.line(surface, (26, 20, 16), (cx + half, 0), (cx + half, HEIGHT), 2)
