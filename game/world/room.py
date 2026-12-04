from dataclasses import dataclass, field

import pygame

from ..engine import assets
from ..engine.config import FLOOR_Y, HEIGHT, WIDTH
from .interactables import Interactable

DOOR_SIZE = (32, 64)


@dataclass
class Door:
    x: int  # lewa krawędź
    to: str  # id pokoju docelowego
    spawn: str  # nazwa punktu startu w pokoju docelowym
    label: str = ""
    requires: str | None = None  # id przedmiotu (klucza), którego wymagają drzwi
    locked_text: str = ""
    requires_flag: str | None = None  # np. "door7_released"
    flag_text: str = ""  # tekst, gdy brakuje flagi
    puzzle: str | None = None  # id zagadki (zamek szyfrowy przy drzwiach)
    sprite: str = "prop_door"
    kind: str = "door"  # door | stairs_down | stairs_up
    sound: str = "door_open"

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, FLOOR_Y - DOOR_SIZE[1], *DOOR_SIZE)


@dataclass
class Room:
    id: str
    name: str
    width: int
    bg: str
    color: tuple
    spawns: dict[str, int] = field(default_factory=dict)
    doors: list[Door] = field(default_factory=list)
    objects: list[Interactable] = field(default_factory=list)
    ambient: tuple = (24, 26, 36)  # kolor światła otoczenia w ciemności
    power_ambient: tuple = (150, 140, 120)  # po przywróceniu prądu
    lamps: list[dict] = field(default_factory=list)  # [{"x", "y", "r"}] świecą przy prądzie
    entity: dict | None = None  # {"delay", "requires", "forbids", "speed"}
    sound: str = "ambient_flat"  # pętla tła
    subtitle: str = ""  # podpis przy wejściu

    def draw_background(self, surface: pygame.Surface, cam_x: int) -> None:
        bg = assets.image(self.bg, (self.width, HEIGHT), self.color)
        surface.blit(bg, (-cam_x, 0))
        if not assets.exists(self.bg):
            # prostokąty zastępcze: podłoga, pasy co 120 px (widać przewijanie) i nazwa pokoju
            pygame.draw.rect(surface, (20, 20, 24), (0, FLOOR_Y, WIDTH, HEIGHT - FLOOR_Y))
            for x in range(0, self.width, 120):
                pygame.draw.line(surface, (70, 70, 76), (x - cam_x, 0), (x - cam_x, HEIGHT), 1)
            surface.blit(assets.text(f"{self.name} ({self.id})", size=12), (8, 32))

    def draw_doors(self, surface: pygame.Surface, cam_x: int, open_door=None) -> None:
        for door in self.doors:
            if door.x + DOOR_SIZE[0] < cam_x or door.x > cam_x + WIDTH:
                continue
            frames = assets.frames(door.sprite, DOOR_SIZE, 2, (110, 80, 50), door.label or "drzwi")
            sprite = frames[1 if door is open_door else 0]
            surface.blit(sprite, (door.x - cam_x, FLOOR_Y - DOOR_SIZE[1]))
            if door.puzzle:
                lock = assets.image("prop_codelock", (24, 32), (70, 74, 70), "kod")
                surface.blit(lock, (door.x + DOOR_SIZE[0] + 4 - cam_x, FLOOR_Y - 50))
