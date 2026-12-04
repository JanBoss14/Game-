import copy
from dataclasses import dataclass, field

from .config import BATTERY_START, START_ROOM


@dataclass
class GameState:
    """Wspólny stan gry. Zmiana pól = zmiana kontraktu A↔B.

    flags: m.in. "taken:<id>" (podniesione), "opened:<id>" (otwarte), "unlocked:<pokój>:<cel>" (drzwi),
    "solved:<zagadka>", "seen:<graffiti>", "visited:<pokój>", "unease:<zdarzenie>", "power_on", "door7_released".
    """

    room: str = START_ROOM
    flags: set[str] = field(default_factory=set)
    inventory: list[str] = field(default_factory=list)
    notes: set[str] = field(default_factory=set)
    counters: dict[str, int] = field(default_factory=dict)
    battery: float = BATTERY_START  # procent
    flashlight_on: bool = True
    unease: float = 0.0  # ukryty licznik niepokoju
    play_time: float = 0.0
    deaths: int = 0

    def count(self, item: str) -> int:
        return self.inventory.count(item)

    def snapshot(self) -> "GameState":
        return copy.deepcopy(self)

    def restore(self, snap: "GameState") -> None:
        keep_time, keep_deaths = self.play_time, self.deaths
        for name, value in vars(copy.deepcopy(snap)).items():
            setattr(self, name, value)
        self.play_time, self.deaths = keep_time, keep_deaths
