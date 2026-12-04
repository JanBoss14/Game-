from collections import defaultdict
from typing import Callable


class EventBus:
    """Komunikacja między modułami: bus.on("note_picked", fn); bus.emit("note_picked", id="n1")."""

    def __init__(self):
        self._handlers: dict[str, list[Callable]] = defaultdict(list)

    def on(self, name: str, handler: Callable) -> None:
        self._handlers[name].append(handler)

    def emit(self, name: str, **data) -> None:
        for handler in list(self._handlers[name]):
            handler(**data)
