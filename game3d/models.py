"""Wymiary modeli (szerokość wzdłuż frontu, wysokość, głębokość) i sposób montażu.

mount: floor (stoi na podłodze), wall (wisi na ścianie, y = środek), surface (leży na blacie, y = spód).
Wspólne dla logiki (kolizje, cel interakcji) i renderu.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    w: float
    h: float
    d: float
    mount: str = "floor"
    solid: bool = True


S = Spec
MODELS: dict[str, Spec] = {
    # meble i obiekty interaktywne
    "wardrobe": S(1.2, 2.0, 0.6), "closet": S(1.3, 2.1, 0.62), "dresser": S(1.1, 0.85, 0.5),
    "sink_cabinet": S(0.7, 0.8, 0.48), "mirror": S(0.55, 0.75, 0.04, "wall", False),
    "radio": S(0.46, 0.28, 0.22, "surface", False), "basket": S(0.6, 0.5, 0.5), "chest": S(0.95, 0.6, 0.55),
    "fusebox": S(0.6, 0.75, 0.2, "wall", False), "mailboxes": S(1.4, 2.0, 0.45),
    "curtain": S(1.4, 2.45, 0.4, "floor", False), "shower": S(0.95, 2.1, 0.95),
    "washer_stack": S(0.7, 1.75, 0.65), "frania": S(0.55, 0.85, 0.55),
    "cage_gate": S(0.95, 2.2, 0.05, "wall", False), "bed": S(1.95, 0.55, 0.95),
    "photo": S(0.32, 0.26, 0.03, "wall", False), "notice": S(0.55, 0.65, 0.02, "wall", False),
    "calendar": S(0.3, 0.45, 0.02, "wall", False), "meter": S(0.36, 0.46, 0.16, "wall", False),
    "notches": S(0.6, 0.5, 0.01, "wall", False), "drawings": S(1.1, 0.75, 0.01, "wall", False),
    "window": S(1.0, 1.3, 0.3, "wall", False), "window_high": S(0.8, 0.4, 0.3, "wall", False),
    "graffiti": S(3.0, 0.5, 0.01, "wall", False),
    "note_flat": S(0.21, 0.01, 0.29, "surface", False), "note_wall": S(0.21, 0.29, 0.01, "wall", False),
    "notebook": S(0.25, 0.03, 0.33, "surface", False), "mug": S(0.09, 0.1, 0.09, "surface", False),
    "phone": S(0.22, 0.12, 0.2, "surface", False), "drain": S(0.4, 0.02, 0.4, "surface", False),
    # drzwi
    "door": S(0.9, 2.05, 0.08, "wall", False),
    # dekoracje
    "table": S(1.2, 0.76, 0.8), "chair": S(0.45, 0.92, 0.45), "tv_stand": S(0.9, 0.6, 0.45),
    "sofa": S(2.0, 0.8, 0.85), "rug_floor": S(2.0, 0.01, 1.5, "surface", False),
    "wall_rug": S(2.0, 1.3, 0.02, "wall", False), "fridge": S(0.6, 1.6, 0.6), "counter": S(1.0, 0.9, 0.6),
    "stove": S(0.6, 0.85, 0.6), "kitchen_table": S(0.8, 0.75, 0.6), "stool": S(0.35, 0.45, 0.35),
    "coat_rack": S(0.8, 1.75, 0.3), "shoe_rack": S(0.8, 0.4, 0.3), "radiator": S(0.8, 0.55, 0.1, "wall", False),
    "clock": S(0.3, 0.3, 0.05, "wall", False), "pipe_v": S(0.08, 2.6, 0.08, "wall", False),
    "plant_dead": S(0.4, 0.95, 0.4), "phone_stand": S(0.5, 0.7, 0.4), "wall_unit": S(2.2, 2.0, 0.5),
    "armchair": S(0.8, 0.85, 0.8), "icon": S(0.3, 0.4, 0.03, "wall", False), "toilet": S(0.4, 0.8, 0.65),
    "towel": S(0.45, 0.7, 0.04, "wall", False), "washer": S(0.6, 0.85, 0.6), "sink_big": S(0.9, 0.9, 0.5),
    "bucket": S(0.3, 0.35, 0.3), "crates": S(0.9, 0.8, 0.7), "jars_shelf": S(1.2, 1.8, 0.4),
    "bike": S(1.6, 1.0, 0.4), "toys": S(0.6, 0.3, 0.5, "floor", False),
    "chalk_circle": S(1.5, 0.01, 1.5, "surface", False), "sheet": S(1.4, 1.75, 0.03, "floor", False),
    "candle": S(0.06, 0.12, 0.06, "surface", False),
    # specjalne (geometria wg from/to)
    "railing": S(1, 1, 1, "special", False), "clothesline": S(1, 1, 1, "special", False),
    "pipe_h": S(1, 1, 1, "special", False),
}

DOOR_MODELS = ("door", "door_4", "door_ajar", "door_metal", "door7", "door_bath")


def spec(model: str, small: bool = False, width: float | None = None, big: bool = False) -> Spec:
    if model in DOOR_MODELS:
        return MODELS["door"]
    s = MODELS[model]
    if small and model == "window":
        return Spec(0.7, 0.9, s.d, s.mount, s.solid)
    if model == "graffiti":
        return Spec(width or s.w, 0.75 if big else s.h, s.d, s.mount, False)
    return s
