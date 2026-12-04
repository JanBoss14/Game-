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
    "window": {"sprite": "obj_okno", "size": [40, 52], "color": [70, 80, 100]},
    "mirror": {"sprite": "prop_mirror", "size": [32, 48], "frames": 2, "color": [110, 120, 130]},
    "graffiti": {"sprite": "", "size": [96, 20], "color": [0, 0, 0]},
    "fusebox": {"sprite": "prop_fusebox", "size": [32, 40], "frames": 2, "color": [90, 96, 90]},
    "ending": {"sprite": "obj_lozko", "size": [64, 34], "color": [120, 110, 100]},
}
VISIBILITY = ("dark", "light", "power")


@dataclass
class Interactable:
    id: str
    type: str  # pickup | note | container | hide | radio | examine | window | mirror | graffiti | fusebox | ending
    x: int  # lewa krawędź
    label: str = ""
    size: tuple = (16, 16)
    sprite: str | None = None  # nazwa pliku w assets; domyślnie item_<item> / obj_<id>; "" = bez sprite'a
    frames: int = 1  # klatki: 0 = stan początkowy, 1 = otwarte / ukryty w środku
    y: int = FLOOR_Y  # dolna krawędź
    color: tuple = (90, 90, 90)
    item: str | None = None  # pickup, container: id przedmiotu
    note: str | None = None  # note: id notatki
    text: str = ""  # examine, container: tekst opisu
    lines: list[str] = field(default_factory=list)  # radio: kolejne kwestie (po ostatniej od początku)
    stages: list[dict] = field(default_factory=list)  # radio: [{"requires": [...], "lines": [...]}]
    requires: str | None = None  # container: wymagany przedmiot
    graffiti: str | None = None  # graffiti: id z data/graffiti.json
    puzzle: str | None = None  # fusebox: id zagadki
    show_if: list[str] = field(default_factory=list)  # widoczny tylko z tymi flagami
    hide_if: list[str] = field(default_factory=list)  # znika przy którejkolwiek z tych flag
    visibility: str | None = None  # dark | light | power: kiedy w ogóle da się go zobaczyć
    variants: list[dict] = field(default_factory=list)  # [{"flag": ..., "x"/"y"/"text"/"label": ...}]
    layer: int = 0  # kolejność rysowania (wyżej = później)

    def __post_init__(self):
        self.size = tuple(self.size)
        self.color = tuple(self.color)
        if self.sprite is None:
            self.sprite = f"item_{self.item}" if self.type == "pickup" else f"obj_{self.id}"
        self._base = {"x": self.x, "y": self.y, "text": self.text, "label": self.label}

    def apply_variants(self, flags: set[str]) -> None:
        cur = dict(self._base)
        for v in self.variants:
            if v["flag"] in flags:
                cur.update({k: v[k] for k in ("x", "y", "text", "label") if k in v})
        self.x, self.y, self.text, self.label = cur["x"], cur["y"], cur["text"], cur["label"]

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, self.y - self.size[1], *self.size)

    def present(self, flags: set[str]) -> bool:
        """Istnieje w świecie (niezależnie od światła)."""
        if self.type in ("pickup", "note") and f"taken:{self.id}" in flags:
            return False
        if self.show_if and not all(f in flags for f in self.show_if):
            return False
        if any(f in flags for f in self.hide_if):
            return False
        return True

    def visible(self, flags: set[str], lit: bool = True, power: bool = False) -> bool:
        if not self.present(flags):
            return False
        if self.visibility == "dark":
            return not lit and not power
        if self.visibility == "power":
            return power
        return True

    def frame(self, flags: set[str], hiding_in: str | None = None) -> int:
        if self.id == hiding_in or f"opened:{self.id}" in flags:
            return 1
        if self.type == "fusebox" and f"solved:{self.puzzle}" in flags:
            return 1
        return 0

    def radio_lines(self, flags: set[str]) -> list[str]:
        lines = self.lines
        for stage in self.stages:
            if all(f in flags for f in stage.get("requires", [])):
                lines = stage["lines"]
        return lines


def from_dict(raw: dict) -> Interactable:
    data = {**TYPE_DEFAULTS.get(raw["type"], {}), **raw}
    try:
        obj = Interactable(**data)
    except TypeError as e:
        raise ValueError(f"obiekt '{raw.get('id')}': {e}") from None
    if obj.visibility and obj.visibility not in VISIBILITY:
        raise ValueError(f"obiekt '{obj.id}': visibility musi być jednym z {VISIBILITY}")
    return obj
