"""Logika interakcji z obiektami. Zwraca wynik, a scena decyduje, co pokazać."""
from dataclasses import dataclass, field

from ..engine.events import EventBus
from ..engine.state import GameState
from .interactables import Interactable
from .loader import Content


@dataclass
class Outcome:
    messages: list[str] = field(default_factory=list)
    read_note: str | None = None
    toggle_hide: bool = False


def add_item(state: GameState, bus: EventBus, item: str) -> None:
    state.inventory.append(item)
    bus.emit("item_picked", id=item)


def has_item(state: GameState, item: str) -> bool:
    return item in state.inventory


def interact(obj: Interactable, state: GameState, bus: EventBus, content: Content) -> Outcome:
    texts, items, flags = content.texts, content.items, state.flags

    if obj.type == "pickup":
        flags.add(f"taken:{obj.id}")
        add_item(state, bus, obj.item)
        return Outcome([texts["picked"].format(name=items[obj.item]["name"])])

    if obj.type == "note":
        flags.add(f"taken:{obj.id}")
        state.notes.add(obj.note)
        bus.emit("note_picked", id=obj.note)
        return Outcome(read_note=obj.note)

    if obj.type == "container":
        if f"opened:{obj.id}" in flags:
            return Outcome([texts["container_done"]])
        flags.add(f"opened:{obj.id}")
        bus.emit("container_opened", id=obj.id)
        messages = [obj.text] if obj.text else []
        if obj.item:
            add_item(state, bus, obj.item)
            messages.append(texts["container_found"].format(name=items[obj.item]["name"]))
        else:
            messages.append(texts["container_empty"])
        return Outcome(messages)

    if obj.type == "radio":
        n = state.counters.get(obj.id, 0)
        state.counters[obj.id] = n + 1
        bus.emit("radio_played", id=obj.id)
        return Outcome([obj.lines[n % len(obj.lines)]] if obj.lines else [])

    if obj.type == "hide":
        return Outcome(toggle_hide=True)

    bus.emit("examined", id=obj.id)
    return Outcome([obj.text] if obj.text else [])
