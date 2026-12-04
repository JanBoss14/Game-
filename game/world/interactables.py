from dataclasses import dataclass, field

import pygame

from ..engine.config import FLOOR_Y

# Domyślne wartości wg typu obiektu; każde pole można nadpisać w JSON pokoju.
TYPE_DEFAULTS = {
    "pickup": {"size": [16, 16], "color": [200, 180, 60]},
    "note": {"sprite": "item_note", "size": [16, 16], "color": [220, 220, 170]},
    "container": {"sprite": "prop_wardrobe", "size": [40, 72], "frames": 2, "color": [120, 80, 50]},
    "hide": {"sprite": "prop_wardrobe", "size": [40, 72], "frames": 2, "color": [50, 90, 80]},
    "radio": {"sprite": "prop_radio", "size": [24, 16], "frames": 2, "color": [80, 80, 130]},
    "examine": {"size": [32, 48], "color": [90, 90, 90]},
}


@dataclass
class Interactable:
    id: str
    type: str  # pickup | note | container | hide | radio | examine
    x: int  # lewa krawędź
    label: str
    size: tuple = (16, 16)
    sprite: str | None = None  # nazwa pliku w assets; domyślnie item_<item> / obj_<id>
    frames: int = 1  # klatki: 0 = stan początkowy, 1 = otwarte / ukryty w środku
    y: int = FLOOR_Y  # dolna krawędź
    color: tuple = (90, 90, 90)
    item: str | None = None  # pickup, container: id przedmiotu
    note: str | None = None  # note: id notatki
    text: str = ""  # examine, container: tekst opisu
    lines: list[str] = field(default_factory=list)  # radio: kolejne kwestie (po ostatniej od początku)
    requires: str | None = None  # container: wymagany przedmiot

    def __post_init__(self):
        self.size = tuple(self.size)
        self.color = tuple(self.color)
        if self.sprite is None:
            self.sprite = f"item_{self.item}" if self.type == "pickup" else f"obj_{self.id}"

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, self.y - self.size[1], *self.size)

    def visible(self, flags: set[str]) -> bool:
        return not (self.type in ("pickup", "note") and f"taken:{self.id}" in flags)

    def frame(self, flags: set[str], hiding_in: str | None = None) -> int:
        if self.id == hiding_in or f"opened:{self.id}" in flags:
            return 1
        return 0


def from_dict(raw: dict) -> Interactable:
    data = {**TYPE_DEFAULTS.get(raw["type"], {}), **raw}
    try:
        return Interactable(**data)
    except TypeError as e:
        raise ValueError(f"obiekt '{raw.get('id')}': {e}") from None
