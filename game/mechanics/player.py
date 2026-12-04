import pygame

from ..engine import assets
from ..engine.config import FLOOR_Y

CELL = (32, 56)
FRAME_COUNT = 11  # idle 2, walk 6, hide 1, idle bez latarki 2 (patrz ASSETS.md)
SPEED = 90  # px/s


class Player:
    def __init__(self, x: float = 100):
        self.x = x  # środek postaci
        self.facing = 1
        self.moving = False
        self.anim = 0.0
        self.hidden = False

    def update(self, dt: float, axis: int, room_width: int) -> None:
        if self.hidden:
            self.moving = False
            return
        self.moving = axis != 0
        if self.moving:
            self.facing = axis
            self.x += axis * SPEED * dt
            self.anim += dt
        else:
            self.anim += dt * 0.25
        half = CELL[0] // 2
        self.x = max(half, min(room_width - half, self.x))

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x) - CELL[0] // 2, FLOOR_Y - CELL[1], *CELL)

    def draw(self, surface: pygame.Surface, cam_x: int) -> None:
        if self.hidden:
            return
        frames = assets.frames("player", CELL, FRAME_COUNT, (170, 60, 60), "ja")
        index = 2 + int(self.anim * 10) % 6 if self.moving else int(self.anim * 2) % 2
        sprite = frames[index]
        if self.facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        pos = (self.rect.x - cam_x, self.rect.y)
        surface.blit(sprite, pos)
        if not assets.exists("player"):  # znacznik kierunku na prostokącie zastępczym
            eye_x = pos[0] + (CELL[0] - 8 if self.facing > 0 else 4)
            pygame.draw.rect(surface, (255, 255, 255), (eye_x, pos[1] + 10, 4, 4))
