"""Logika zagadek w 3D (bez rysowania): zamek szyfrowy i skrzynka bezpieczników. Dane: data/puzzles.json."""
from game.engine import audio

KEYPAD = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "<", "0", "OK"]


class CodeLock:
    kind = "code"

    def __init__(self, pid: str, data: dict, state):
        self.id = pid
        self.data = data
        self.code = str(data["code"])
        self.success = data.get("success", "Otwarte.")
        self.entered = ""
        self.cursor = 0
        self.result = None  # solved | None
        self.wrong = 0.0
        self.flash = 0.0
        self.attempts = 0
        self.t = 0.0

    def press(self, key: str) -> None:
        if self.result:
            return
        self.flash = 0.12
        if key in KEYPAD:
            self.cursor = KEYPAD.index(key)
        if key == "<":
            self.entered = self.entered[:-1]
            audio.play("code_beep", 0.5)
        elif key == "OK":
            if self.entered == self.code:
                self.result = "solved"
                audio.play("code_ok", 0.9)
            else:
                self.wrong = 0.6
                self.attempts += 1
                self.entered = ""
                audio.play("code_wrong", 0.8)
        elif len(self.entered) < len(self.code):
            self.entered += key
            audio.play("code_beep", 0.6)

    def update(self, inp, dt: float) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.wrong = max(0.0, self.wrong - dt)
        d = inp.digit()
        if d is not None:
            self.press(str(d))
        if inp.pressed("backspace"):
            self.press("<")
        if inp.pressed("confirm"):
            self.press("OK")
            return
        for action, step in (("left", -1), ("right", 1), ("forward", -3), ("back", 3)):
            if inp.pressed(action):
                self.cursor = (self.cursor + step) % 12
                audio.play("ui_move", 0.3)
        if inp.pressed("interact"):
            self.press(KEYPAD[self.cursor])


class FuseBox:
    kind = "fuses"

    def __init__(self, pid: str, data: dict, state):
        self.id = pid
        self.data = data
        self.state = state
        self.order = list(data["order"])
        self.success = data.get("success", "")
        self.slots: list[str] = []
        self.cursor = 0
        self.result = None  # solved | failed
        self.eval_t = 0.0
        self.lever = 0.0  # 0..1 animacja dźwigni
        self.t = 0.0
        self.spark_t = 0.0

    @property
    def fuses(self) -> list[str]:
        return sorted(f for f in self.order if f in self.state.inventory and f not in self.slots)

    def insert(self, fuse: str) -> None:
        if self.result or self.eval_t > 0 or len(self.slots) >= len(self.order) or fuse not in self.fuses:
            return
        self.slots.append(fuse)
        audio.play("fuse_in", 0.8)

    def pop(self) -> None:
        if self.slots and not self.result and self.eval_t <= 0:
            self.slots.pop()
            audio.play("fuse_out", 0.7)

    def pull(self) -> None:
        if len(self.slots) == len(self.order) and self.eval_t <= 0 and not self.result:
            self.eval_t = 0.9
            audio.play("lever", 0.9)

    def update(self, inp, dt: float) -> None:
        self.t += dt
        self.spark_t = max(0.0, self.spark_t - dt)
        if self.eval_t > 0:
            self.lever = min(1.0, self.lever + dt * 3)
            self.eval_t -= dt
            if self.eval_t <= 0:
                if self.slots == self.order:
                    self.result = "solved"
                else:
                    self.result = "failed"
                    self.spark_t = 0.8
                    audio.play("spark", 1.0)
            return
        if self.result:
            return
        avail = self.fuses
        if avail:
            self.cursor %= len(avail)
        if inp.pressed("left") and avail:
            self.cursor = (self.cursor - 1) % len(avail)
            audio.play("ui_move", 0.4)
        if inp.pressed("right") and avail:
            self.cursor = (self.cursor + 1) % len(avail)
            audio.play("ui_move", 0.4)
        if inp.pressed("backspace"):
            self.pop()
        d = inp.digit()
        if d and 1 <= d <= len(avail):
            self.cursor = d - 1
            self.insert(avail[self.cursor])
        elif inp.pressed("interact") or inp.pressed("confirm"):
            if len(self.slots) == len(self.order):
                self.pull()
            elif avail:
                self.insert(avail[self.cursor])


def make(pid: str, data: dict, state):
    return FuseBox(pid, data, state) if data.get("type") == "fuses" else CodeLock(pid, data, state)
