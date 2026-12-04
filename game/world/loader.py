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


def _read(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def load_content() -> Content:
    return Content(
        items=_read("items.json"),
        notes=_read("notes.json"),
        texts=_read("texts_pl.json"),
        puzzles=_read("puzzles.json"),
    )


def load_rooms(content: Content | None = None) -> dict[str, Room]:
    """Wczytuje data/rooms/*.json i sprawdza spójność (pokoje, punkty startu, przedmioty, notatki)."""
    rooms: dict[str, Room] = {}
    for path in sorted((DATA_DIR / "rooms").glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        rooms[raw["id"]] = Room(
            id=raw["id"],
            name=raw["name"],
            width=raw["width"],
            bg=raw.get("bg", f"bg_{raw['id']}"),
            color=tuple(raw.get("color", (60, 60, 60))),
            spawns=raw.get("spawns", {}),
            doors=[Door(**d) for d in raw.get("doors", [])],
            objects=[from_dict(o) for o in raw.get("objects", [])],
        )
    for room in rooms.values():
        for door in room.doors:
            if door.to not in rooms:
                raise ValueError(f"{room.id}: drzwi prowadzą do nieznanego pokoju '{door.to}'")
            if door.spawn not in rooms[door.to].spawns:
                raise ValueError(f"{room.id}: pokój '{door.to}' nie ma punktu startu '{door.spawn}'")
            if content and door.requires and door.requires not in content.items:
                raise ValueError(f"{room.id}: drzwi wymagają nieznanego przedmiotu '{door.requires}'")
        if content:
            for obj in room.objects:
                for item in (obj.item, obj.requires):
                    if item and item not in content.items:
                        raise ValueError(f"{room.id}/{obj.id}: nieznany przedmiot '{item}'")
                if obj.note and obj.note not in content.notes:
                    raise ValueError(f"{room.id}/{obj.id}: nieznana notatka '{obj.note}'")
    if content:
        puzzle_objects = {
            obj.id
            for room in rooms.values()
            for obj in room.objects
            if obj.type == "container"
        }
        for puzzle_id in content.puzzles:
            if puzzle_id not in puzzle_objects:
                raise ValueError(f"zagadka '{puzzle_id}' nie wskazuje skrzyni w żadnym pokoju")
    return rooms
