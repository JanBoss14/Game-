"""Zasłużone jumpscare'y (logika wspólna dla 2D i 3D, bez rysowania).

Odpalają się tylko po działaniu gracza i tylko w ciemności: złapanie przez Widmo, lustro po ciemku,
przepięcie przy złej kolejności bezpieczników. Parametry w data/jumpscares.json. Póki nakładka trwa,
gra stoi (scena pyta o `active`).
"""
import json
import math

from ..engine import audio
from ..engine.config import DATA_DIR


def load_jumpscares() -> dict:
    path = DATA_DIR / "jumpscares.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


class Jumpscare:
    def __init__(self, data: dict | None = None):
        self.data = data if data is not None else load_jumpscares()
        self.kind: str | None = None
        self.t = 0.0
        self.cfg: dict = {}

    @property
    def active(self) -> bool:
        return self.kind is not None

    def trigger(self, kind: str, flags: set | None = None) -> bool:
        """Odpala jumpscare `kind`; zwraca False, jeśli go nie ma albo był już (once) w tej grze."""
        cfg = self.data.get(kind)
        if not cfg:
            return False
        flag = f"scare:{kind}"
        if cfg.get("once") and flags is not None:
            if flag in flags:
                return False
            flags.add(flag)
        self.kind, self.t, self.cfg = kind, 0.0, cfg
        audio.play(cfg.get("sound", "jumpscare"), cfg.get("volume", 1.0))
        return True

    def update(self, dt: float) -> None:
        if self.kind is None:
            return
        self.t += dt
        if self.t >= self.cfg.get("dur", 0.8):
            self.kind = None

    # --- parametry klatki (dla widoku 2D i 3D) ---------------------------------------------------

    def look(self) -> dict:
        """scale: wielkość twarzy względem wysokości ekranu, frame: klatka, shake: px przy 480x270,
        alpha: krycie twarzy, dark: zaciemnienie tła, flash: biały błysk, red: czerwona poświata."""
        if self.kind is None:
            return {}
        dur = self.cfg.get("dur", 0.8)
        lunge = max(0.01, self.cfg.get("lunge", 0.25))
        p = min(1.0, self.t / lunge)
        scale = 0.35 + 1.25 * p ** 2.2  # wyskok: powoli, potem gwałtownie
        if self.t > lunge:
            scale += (self.t - lunge) * 0.25
        tail = max(0.0, (self.t - (dur - 0.12)) / 0.12)  # ostatnie klatki: cięcie do czerni
        frame = int(self.t * 16) % max(1, self.data.get("frames", 1))
        flash = 0.0
        if self.cfg.get("flash"):
            flash = max(0.0, 1 - self.t / 0.18)
        return {
            "scale": scale,
            "frame": frame,
            "shake": (3 + 9 * p) * (1 - tail),
            "alpha": min(1.0, self.t / 0.05) * (1 - tail),
            "dark": min(1.0, 0.55 + p * 0.45),
            "flash": flash,
            "red": 0.35 + 0.35 * (0.5 + 0.5 * math.sin(self.t * 60)),
            "t": self.t,
        }
