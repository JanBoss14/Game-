import pygame

from ..engine import assets
from ..engine.config import FLOOR_Y, RUN_SPEED, WALK_SPEED

CELL = (32, 56)
FRAME_COUNT = 11  # idle 2, walk 6, hide 1, idle bez latarki 2 (patrz ASSETS.md)
SPEED = WALK_SPEED


class Player:
    def __init__(self, x: float = 100):
        self.x = x  # środek postaci
        self.facing = 1
        self.moving = False
        self.running = False
        self.anim = 0.0
        self.hidden = False
        self.walk_time = 0.0  # jak długo idzie bez przerwy
        self.stopped_time = 0.0
        self._step_phase = 0.0
        self.frozen = False

    def update(self, dt: float, axis: int, room_width: int, run: bool = False, bus=None) -> None:
        if self.hidden or self.frozen:
            self.moving = False
            self.anim += dt * 0.25
            return
        self.moving = axis != 0
        self.running = self.moving and run
        if self.moving:
            self.facing = axis
            speed = RUN_SPEED if self.running else WALK_SPEED
            old = self.x
            self.x += axis * speed * dt
            half = CELL[0] // 2
            self.x = max(half, min(room_width - half, self.x))
            if abs(self.x - old) < 0.01:  # ściana
                self.moving = False
            self.anim += dt * (1.6 if self.running else 1.0)
            self.walk_time += dt
            self.stopped_time = 0.0
            self._step_phase += dt * (speed / 40.0)
            if self._step_phase >= 1.0:
                self._step_phase -= 1.0
                if bus:
                    bus.emit("step", x=self.x, run=self.running)
        else:
            self.anim += dt * 0.25
            if self.walk_time > 0:
                self.stopped_time = 0.0
            self.stopped_time += dt
            self.walk_time = 0.0
            self._step_phase = 0.6

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x) - CELL[0] // 2, FLOOR_Y - CELL[1], *CELL)

    @property
    def hand(self) -> tuple[int, int]:
        """Punkt, z którego świeci latarka."""
        bob = 1 if self.moving and int(self.anim * 10) % 2 else 0
        return int(self.x) + 9 * self.facing, FLOOR_Y - 33 + bob

    def frame_index(self, light_on: bool) -> int:
        if self.moving:
            return 2 + int(self.anim * 10) % 6
        idle = int(self.anim * 2) % 2
        return idle if light_on else 9 + idle

    def sprite(self, light_on: bool) -> pygame.Surface:
        frames = assets.frames("player", CELL, FRAME_COUNT, (170, 60, 60), "ja")
        sprite = frames[self.frame_index(light_on)]
        if self.facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        return sprite

    def draw(self, surface: pygame.Surface, cam_x: int, light_on: bool = True) -> None:
        if self.hidden:
            return
        pos = (self.rect.x - cam_x, self.rect.y)
        surface.blit(self.sprite(light_on), pos)
        if not assets.exists("player"):  # znacznik kierunku na prostokącie zastępczym
            eye_x = pos[0] + (CELL[0] - 8 if self.facing > 0 else 4)
            pygame.draw.rect(surface, (255, 255, 255), (eye_x, pos[1] + 10, 4, 4))
