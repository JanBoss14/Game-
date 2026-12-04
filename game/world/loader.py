import json
from dataclasses import dataclass

from ..engine.config import DATA_DIR
from .interactables import from_dict
from .room import Door, Room


@dataclass
class Content:
    items: dict[str, dict]
    notes: dict[str, dict]
    texts: dict
    puzzles: dict[str, dict]
    graffiti: dict[str, dict]
    endings: dict
    unease: list[dict]
    sounds: dict


def _read(name: str, default=None):
    path = DATA_DIR / name
    if not path.exists() and default is not None:
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_content() -> Content:
    return Content(
        items=_read("items.json"),
        notes=_read("notes.json"),
        texts=_read("texts_pl.json"),
        puzzles=_read("puzzles.json", {}),
        graffiti=_read("graffiti.json", {}),
        endings=_read("endings.json", {}),
        unease=_read("unease_events.json", []),
        sounds=_read("sounds.json", {}),
    )


ROOM_KEYS = ("ambient", "power_ambient", "lamps", "entity", "sound", "subtitle")


def load_rooms(content: Content | None = None) -> dict[str, Room]:
    """Wczytuje data/rooms/*.json i sprawdza spójność (pokoje, punkty startu, przedmioty, notatki, zagadki)."""
    rooms: dict[str, Room] = {}
    for path in sorted((DATA_DIR / "rooms").glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        extra = {k: raw[k] for k in ROOM_KEYS if k in raw}
        for k in ("ambient", "power_ambient"):
            if k in extra:
                extra[k] = tuple(extra[k])
        objects = [from_dict(o) for o in raw.get("objects", [])]
        objects.sort(key=lambda o: o.layer)
        rooms[raw["id"]] = Room(
            id=raw["id"],
            name=raw["name"],
            width=raw["width"],
            bg=raw.get("bg", f"bg_{raw['id']}"),
            color=tuple(raw.get("color", (60, 60, 60))),
            spawns=raw.get("spawns", {}),
            doors=[Door(**d) for d in raw.get("doors", [])],
            objects=objects,
            **extra,
        )
    ids = set()
    for room in rooms.values():
        for door in room.doors:
            if door.to not in rooms:
                raise ValueError(f"{room.id}: drzwi prowadzą do nieznanego pokoju '{door.to}'")
            if door.spawn not in rooms[door.to].spawns:
                raise ValueError(f"{room.id}: pokój '{door.to}' nie ma punktu startu '{door.spawn}'")
            if content and door.requires and door.requires not in content.items:
                raise ValueError(f"{room.id}: drzwi wymagają nieznanego przedmiotu '{door.requires}'")
            if content and door.puzzle and door.puzzle not in content.puzzles:
                raise ValueError(f"{room.id}: drzwi wskazują nieznaną zagadkę '{door.puzzle}'")
        for obj in room.objects:
            if obj.id in ids:
                raise ValueError(f"{room.id}/{obj.id}: powtórzone id obiektu")
            ids.add(obj.id)
            if not content:
                continue
            for item in (obj.item, obj.requires):
                if item and item not in content.items:
                    raise ValueError(f"{room.id}/{obj.id}: nieznany przedmiot '{item}'")
            if obj.note and obj.note not in content.notes:
                raise ValueError(f"{room.id}/{obj.id}: nieznana notatka '{obj.note}'")
            if obj.type == "graffiti" and obj.graffiti not in content.graffiti:
                raise ValueError(f"{room.id}/{obj.id}: nieznany napis '{obj.graffiti}'")
            if obj.puzzle and obj.puzzle not in content.puzzles:
                raise ValueError(f"{room.id}/{obj.id}: nieznana zagadka '{obj.puzzle}'")
    if content:
        used = {d.puzzle for r in rooms.values() for d in r.doors} | {o.puzzle for r in rooms.values() for o in r.objects}
        for puzzle_id in content.puzzles:
            if puzzle_id not in used:
                raise ValueError(f"zagadka '{puzzle_id}' nie jest przypięta do drzwi ani obiektu")
        placed = {o.note for r in rooms.values() for o in r.objects if o.note}
        missing = set(content.notes) - placed
        if missing:
            raise ValueError(f"notatki bez miejsca w świecie: {sorted(missing)}")
    return rooms
