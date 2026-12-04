"""Stan wejścia dla sesji 3D: klawisze trzymane, wciśnięte w tej klatce, ruch myszy, cyfry.

Widok (Ursina) wypełnia go zdarzeniami klawiatury i myszy; bot w testach woła press()/hold()/turn().
"""

KEYMAP = {
    "w": "forward", "arrow_up": "forward", "s": "back", "arrow_down": "back",
    "a": "left", "arrow_left": "left", "d": "right", "arrow_right": "right",
    "shift": "run", "left shift": "run", "right shift": "run",
    "f": "flashlight", "r": "battery", "e": "interact", "left mouse down": "interact",
    "q": "hide", "tab": "notebook", "n": "notebook", "escape": "pause",
    "enter": "confirm", "space": "confirm", "backspace": "backspace",
}


class Input3D:
    def __init__(self):
        self._held: set[str] = set()
        self._pressed: set[str] = set()
        self._queued: set[str] = set()
        self._digit = None
        self._queued_digit = None
        self._look = [0.0, 0.0]

    # --- źródła zdarzeń -----------------------------------------------------------------------

    def key_down(self, key: str) -> None:
        if key.endswith(" down") and key != "left mouse down":
            key = key[:-5]
        if len(key) == 1 and key.isdigit():
            self._queued_digit = int(key)
            return
        action = KEYMAP.get(key)
        if action:
            self._queued.add(action)
            self._held.add(action)

    def key_up(self, key: str) -> None:
        if key.endswith(" up"):
            key = key[:-3]
        if key == "left mouse":
            key = "left mouse down"
        action = KEYMAP.get(key)
        if action and not any(k for k, a in KEYMAP.items() if a == action and k != key and k in self._down_keys):
            self._held.discard(action)

    _down_keys: set = set()

    def mouse_move(self, dx: float, dy: float) -> None:
        self._look[0] += dx
        self._look[1] += dy

    # --- bot ------------------------------------------------------------------------------------

    def press(self, action: str) -> None:
        if action.startswith("digit_"):
            self._queued_digit = int(action[6:])
        else:
            self._queued.add(action)

    def hold(self, action: str, on: bool = True) -> None:
        (self._held.add if on else self._held.discard)(action)

    def release_all(self) -> None:
        self._held.clear()

    # --- odczyt w sesji ------------------------------------------------------------------------

    def begin_frame(self) -> None:
        self._pressed = self._queued
        self._queued = set()
        self._digit = self._queued_digit
        self._queued_digit = None

    def held(self, action: str) -> bool:
        return action in self._held

    def pressed(self, action: str) -> bool:
        return action in self._pressed

    def digit(self):
        return self._digit

    def look(self) -> tuple[float, float]:
        dx, dy = self._look
        self._look = [0.0, 0.0]
        return dx, dy
