"""Widmo: widoczne i groźne tylko w ciemności. Światło latarki je rozwiewa (kosztem baterii).

Pojawia się po kilku sekundach ciemności, zawsze za plecami gracza. Zbliża się coraz szybciej.
Ukryty gracz jest bezpieczny, chyba że wyjdzie z kryjówki, kiedy Widmo stoi tuż obok.
"""
import random

import pygame

from ..engine import assets, audio
from ..engine.config import FLOOR_Y

CELL = (40, 64)
FRAMES = 13  # idle 4, walk 6, reach 3
CATCH_DIST = 15
ACTIVE = ("stalk", "linger", "chase")


class EntityDirector:
    def __init__(self, state, bus):
        self.state = state
        self.bus = bus
        self.mode = "none"  # none | glimpse | stalk | chase | linger | leave | fade
        self.x = 0.0
        self.alpha = 0.0
        self.t = 0.0
        self.anim = 0.0
        self.facing = 1
        self.dark_t = 0.0
        self.stalk_factor = 1.0
        self.timer = 0.0
        self.target_x = None
        self.cfg = None
        self.room_width = 480
        self.encounters = 0
        self.reach = 0.0  # 0..1, animacja sięgania przy złapaniu

    # --- sterowanie -------------------------------------------------------------------------

    def enter_room(self, room) -> None:
        self.mode = "none"
        self.alpha = 0.0
        self.dark_t = 0.0
        self.cfg = room.entity
        self.room_width = room.width
        self.reach = 0.0

    def allowed(self) -> bool:
        if not self.cfg:
            return False
        flags = self.state.flags
        return all(f in flags for f in self.cfg.get("requires", [])) and not any(
            f in flags for f in self.cfg.get("forbids", [])
        )

    def _spawn(self, player, mode: str = "stalk", dist: float | None = None) -> None:
        dist = dist or random.uniform(170, 230)
        behind = player.x - player.facing * dist
        ahead = player.x + player.facing * dist
        lo, hi = 24, self.room_width - 24
        if lo <= behind <= hi:
            x = behind
        elif lo <= ahead <= hi:
            x = ahead
        else:
            x = lo if player.x - lo > hi - player.x else hi
        self.x = x
        self.mode = mode
        self.alpha = 0.0
        self.t = 0.0
        self.timer = 0.0
        self.facing = 1 if player.x > x else -1
        self.encounters += 1
        self.state.unease += 5
        audio.play("entity_presence", 0.75, pan=max(-1, min(1, (x - player.x) / 200)))
        self.bus.emit("entity_spawned", x=x, mode=mode)

    def glimpse(self, x: float, seconds: float) -> None:
        self.mode = "glimpse"
        self.x = x
        self.alpha = 0.0
        self.timer = seconds
        self.t = 0.0

    def chase(self, player, dist: float = 260) -> None:
        self._spawn(player, "chase", dist)

    def dispel(self, flashlight) -> None:
        if self.mode in ("none", "fade"):
            return
        prox = self.proximity_raw
        self.mode = "fade"
        self.timer = 0.35
        self.stalk_factor = max(0.45, self.stalk_factor * 0.8)
        self.dark_t = 0.0
        flashlight.drain(2.0 + 5.0 * prox)
        flashlight.struggle = min(1.0, flashlight.struggle + 0.6)
        audio.play("entity_hiss", 0.4 + 0.5 * prox)
        self.bus.emit("entity_dispelled", proximity=prox)

    # --- logika -----------------------------------------------------------------------------

    @property
    def proximity_raw(self) -> float:
        return max(0.0, 1.0 - abs(self.x - self._px) / 230.0) if self.mode != "none" else 0.0

    _px = 0.0

    @property
    def proximity(self) -> float:
        """0..1 dla efektów (serce, migotanie, winieta); tylko gdy Widmo jest groźne."""
        return self.proximity_raw if self.mode in ACTIVE else 0.0

    def update(self, dt: float, player, flashlight, room_lit: bool) -> str | None:
        self._px = player.x
        self.t += dt
        self.anim += dt
        lit = flashlight.lit
        mode = self.mode

        if mode == "none":
            dark = not lit and not room_lit and not player.hidden
            if dark and self.allowed():
                self.dark_t += dt
                unease_mod = max(0.5, 1.0 - self.state.unease / 220.0)
                delay = self.cfg.get("delay", 9) * unease_mod * self.stalk_factor
                if self.dark_t >= delay:
                    self._spawn(player)
            else:
                self.dark_t = max(0.0, self.dark_t - dt * 0.5)
            flashlight.struggle = max(0.0, flashlight.struggle - dt * 0.8)
            return None

        if mode == "fade":
            self.timer -= dt
            self.alpha = max(0.0, self.timer / 0.35)
            if self.timer <= 0:
                self.mode = "none"
            return None

        if mode == "glimpse":
            self.timer -= dt
            self.alpha = min(1.0, self.alpha + dt * 2.5) if self.timer > 0.4 else max(0.0, self.alpha - dt * 3)
            self.facing = 1 if player.x > self.x else -1
            if self.timer <= 0:
                self.mode = "none"
                self.alpha = 0.0
            return None

        # stalk / chase / linger / leave — światło rozwiewa
        if lit and mode != "leave":
            self.dispel(flashlight)
            return None
        if lit and mode == "leave":
            self.mode, self.timer = "fade", 0.35
            return None

        self.alpha = min(1.0, self.alpha + dt * 1.6)
        flashlight.struggle = min(1.0, self.proximity_raw * 0.9)

        if mode in ("stalk", "chase"):
            if player.hidden:
                self.target_x = player.x
            target = player.x
            base = 24 if mode == "stalk" else 46
            ramp = 7 if mode == "stalk" else 14
            speed = min(base + self.t * ramp, 62 if mode == "stalk" else 88) * self.cfg_speed
            if player.running:
                speed += 8
            if self.t < (1.2 if mode == "stalk" else 0.6):
                speed = 0  # chwila bezruchu: "czy coś tam stoi?"
            d = target - self.x
            self.facing = 1 if d > 0 else -1
            if player.hidden:
                if abs(d) <= 14:
                    self.mode, self.timer = "linger", random.uniform(2.2, 3.2)
                    audio.play("entity_sniff", 0.8)
                    self.bus.emit("entity_linger")
                    return None
            elif abs(d) <= CATCH_DIST:
                return self._caught()
            self.x += self.facing * min(abs(d), speed * dt)
            return None

        if mode == "linger":
            self.timer -= dt
            if not player.hidden and abs(player.x - self.x) < 44:
                return self._caught()
            if self.timer <= 0:
                self.mode, self.timer = "leave", 2.4
                self.facing = 1 if self.x < self.room_width / 2 else -1
            return None

        if mode == "leave":
            self.timer -= dt
            self.x += self.facing * 34 * dt
            if not player.hidden and abs(player.x - self.x) < 20:
                return self._caught()
            if self.timer < 0.8:
                self.alpha = max(0.0, self.timer / 0.8)
            if self.timer <= 0:
                self.mode = "none"
                self.dark_t = 0.0
                self.bus.emit("entity_left")
        return None

    @property
    def cfg_speed(self) -> float:
        return (self.cfg or {}).get("speed", 1.0)

    def _caught(self) -> str:
        self.mode = "caught"
        self.bus.emit("caught")
        return "caught"

    # --- rysowanie --------------------------------------------------------------------------

    def frame(self) -> int:
        if self.mode == "caught":
            return 10 + min(2, int(self.reach * 3))
        if self.mode in ("stalk", "chase", "leave") and self.t > 1.2:
            return 4 + int(self.anim * (9 if self.mode == "chase" else 6)) % 6
        return int(self.anim * 3) % 4

    def draw(self, surface: pygame.Surface, cam_x: int, darkness: float) -> None:
        """Rysowane PO oświetleniu: Widmo świeci własnym, bladym światłem tylko w ciemności."""
        if self.mode == "none":
            return
        a = self.alpha * darkness
        if self.mode in ("fade", "caught"):
            a = self.alpha if self.mode == "fade" else 1.0
        if a <= 0.02:
            return
        frames = assets.frames("entity", CELL, FRAMES, (215, 220, 230), "?")
        spr = frames[self.frame()]
        if self.facing < 0:
            spr = pygame.transform.flip(spr, True, False)
        x = int(self.x) - CELL[0] // 2 - cam_x
        y = FLOOR_Y - CELL[1]
        if self.mode == "fade":  # rozpad na paski
            for row in range(0, CELL[1], 2):
                dx = random.randint(-6, 6)
                part = spr.subsurface((0, row, CELL[0], 2)).copy()
                part.set_alpha(int(255 * a * random.uniform(0.3, 1)))
                surface.blit(part, (x + dx, y + row))
            return
        spr = spr.copy()
        spr.set_alpha(int(255 * min(1.0, a * random.uniform(0.82, 1.0))))
        jitter = random.choice((0, 0, 0, 1, -1)) if self.mode in ACTIVE else 0
        surface.blit(spr, (x + jitter, y))
