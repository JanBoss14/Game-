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
    speaker: str | None = None
    sound: str | None = None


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
        msgs = [texts["picked"].format(name=items[obj.item]["name"])]
        if obj.text:
            msgs.insert(0, obj.text)
        if obj.item == "battery":
            msgs.append(texts["battery_hint"])
        return Outcome(msgs, sound="pickup")

    if obj.type == "note":
        flags.add(f"taken:{obj.id}")
        state.notes.add(obj.note)
        bus.emit("note_picked", id=obj.note)
        return Outcome(read_note=obj.note, sound="paper")

    if obj.type == "container":
        if f"opened:{obj.id}" in flags:
            return Outcome([texts["container_done"]])
        if obj.requires and not has_item(state, obj.requires):
            return Outcome([texts["container_locked"]], sound="door_locked")
        flags.add(f"opened:{obj.id}")
        bus.emit("container_opened", id=obj.id)
        messages = [obj.text] if obj.text else []
        if obj.item:
            add_item(state, bus, obj.item)
            messages.append(texts["container_found"].format(name=items[obj.item]["name"]))
            if obj.item == "battery":
                messages.append(texts["battery_hint"])
        else:
            messages.append(texts["container_empty"])
        return Outcome(messages, sound="drawer")

    if obj.type == "radio":
        lines = obj.radio_lines(flags)
        key = f"{obj.id}:{len(lines)}:{lines[0] if lines else ''}"[:60]
        n = state.counters.get(key, 0)
        state.counters[key] = n + 1
        flags.add(f"heard:{obj.id}")
        bus.emit("radio_played", id=obj.id)
        return Outcome([lines[n % len(lines)]] if lines else [], speaker=texts["radio_speaker"], sound="radio_voice")

    if obj.type == "hide":
        return Outcome(toggle_hide=True)

    if obj.type == "graffiti":
        g = content.graffiti[obj.graffiti]
        first = f"seen:{obj.graffiti}" not in flags
        flags.add(f"seen:{obj.graffiti}")
        bus.emit("graffiti_seen", id=obj.graffiti, first=first)
        msgs = [f"„{g['ru']}”", texts["translation"].format(pl=g["pl"])]
        if g.get("comment"):
            msgs.append(g["comment"])
        return Outcome(msgs)

    bus.emit("examined", id=obj.id)
    flags.add(f"examined:{obj.id}")
    return Outcome([obj.text] if obj.text else [])
