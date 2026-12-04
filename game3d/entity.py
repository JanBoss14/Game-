"""Widmo w 3D. Pojawia się w ciemności za plecami, idzie najkrótszą drogą (BFS po kratkach),
światło je rozwiewa kosztem baterii, a w kryjówce gracza węszy i odchodzi. Tryby jak w wersji 2D:
none, glimpse, peek, stalk, chase, linger, leave, fade.
"""
import math
import random

from game.engine import audio

from . import config as C
from .world import World, forward


class Entity3D:
    def __init__(self, state, bus):
        self.state = state
        self.bus = bus
        self.mode = "none"
        self.x = self.z = 0.0
        self.yaw = 0.0
        self.alpha = 0.0
        self.t = 0.0
        self.timer = 0.0
        self.anim = 0.0
        self.dark_t = 0.0
        self.cfg: dict = {}
        self.encounters = 0
        self.dissolve = 0.0
        self._d = 99.0

    def enter_room(self, cfg: dict | None) -> None:
        self.mode = "none"
        self.alpha = 0.0
        self.dark_t = 0.0
        self.cfg = cfg or {}
        self._d = 99.0

    def allowed(self) -> bool:
        if not self.cfg:
            return False
        if "power_on" in self.state.flags:
            return False
        return all(f in self.state.flags for f in self.cfg.get("requires", []))

    @property
    def active(self) -> bool:
        return self.mode not in ("none", "fade")

    @property
    def threatening(self) -> bool:
        return self.mode in ("stalk", "chase", "linger", "leave")

    def distance(self, player) -> float:
        return math.hypot(self.x - player.x, self.z - player.z)

    @property
    def proximity(self) -> float:
        """0..1: jak blisko jest Widmo (serce, zakłócenia obrazu)."""
        if not self.threatening:
            return 0.0
        return max(0.0, min(1.0, 1.0 - (self._d - 0.6) / 6.5)) * self.alpha

    # --- pojawianie się ------------------------------------------------------------------------

    def _spawn_point(self, world: World, player, dist_range) -> tuple[float, float]:
        pc = world.cell_of(player.x, player.z)
        dists = world.path_distances(pc)
        fx, fz = forward(player.yaw)
        lo, hi = dist_range
        best, best_score = None, -1e9
        for (c, r), d in dists.items():
            x, z = c + 0.5, r + 0.5
            e = math.hypot(x - player.x, z - player.z)
            if e < 2.5:
                continue
            dot = ((x - player.x) * fx + (z - player.z) * fz) / max(e, 1e-6)
            score = -abs(d - (lo + hi) / 2) - dot * 3.0 + random.uniform(0, 0.8)
            if lo <= d <= hi:
                score += 4
            if score > best_score:
                best, best_score = (x, z), score
        if best is None:  # malutki pokój
            far = max(dists, key=dists.get)
            best = (far[0] + 0.5, far[1] + 0.5)
        return best

    def spawn(self, world: World, player, mode: str = "stalk", dist: float | None = None) -> None:
        rng = (dist - 1.0, dist + 1.0) if dist else C.SPAWN_DIST
        self.x, self.z = self._spawn_point(world, player, rng)
        self.mode = mode
        self.alpha = 0.0
        self.t = 0.0
        self.timer = 0.0
        self.dissolve = 0.0
        self.encounters += 1
        self.state.unease += 5
        audio.play("entity_presence", 0.75, pan=self._pan(player))
        self.bus.emit("entity_spawned", x=self.x, z=self.z, mode=mode)

    def chase(self, world: World, player, dist: float = C.CHASE_DIST) -> None:
        self.spawn(world, player, "chase", dist)

    def glimpse(self, x: float, z: float, seconds: float) -> None:
        self.mode = "glimpse"
        self.x, self.z = x, z
        self.alpha = 0.0
        self.timer = seconds
        self.t = 0.0
        self.dissolve = 0.0

    def peek(self, x: float, z: float, seconds: float) -> None:
        if self.mode != "none":
            return
        self.mode = "peek"
        self.x, self.z = x, z
        self.alpha = 1.0
        self.timer = seconds

    def dispel(self, flashlight) -> None:
        if self.mode in ("none", "fade"):
            return
        prox = self.proximity
        self.mode = "fade"
        self.timer = 0.45
        self.dark_t = 0.0
        flashlight.drain(4.0 + 8.0 * prox)
        flashlight.struggle = 0.0
        audio.play("entity_hiss", 0.5 + 0.4 * prox)
        self.bus.emit("entity_dispelled", proximity=prox)

    def _pan(self, player) -> float:
        fx, fz = forward(player.yaw)
        rx, rz = fz, -fx
        dx, dz = self.x - player.x, self.z - player.z
        d = math.hypot(dx, dz) or 1.0
        return max(-1.0, min(1.0, (dx * rx + dz * rz) / d))

    def pan(self, player) -> float:
        return self._pan(player)

    # --- aktualizacja -------------------------------------------------------------------------

    def update(self, dt: float, world: World, player, flashlight, room_lit: bool) -> str | None:
        self.t += dt
        self.anim += dt
        lit = flashlight.lit
        mode = self.mode
        self._d = self.distance(player)
        # zawsze twarzą do gracza
        self.yaw = math.degrees(math.atan2(player.x - self.x, player.z - self.z))

        if mode == "none":
            dark = not lit and not room_lit and not player.hidden
            if dark and self.allowed():
                self.dark_t += dt
                unease_mod = max(0.5, 1.0 - self.state.unease / 220.0)
                if self.dark_t >= self.cfg.get("delay", 9) * unease_mod:
                    self.spawn(world, player)
            else:
                self.dark_t = max(0.0, self.dark_t - dt * 0.5)
            flashlight.struggle = max(0.0, flashlight.struggle - dt * 0.8)
            return None

        if mode == "fade":
            self.timer -= dt
            self.dissolve = 1.0 - max(0.0, self.timer / 0.45)
            if self.timer <= 0:
                self.mode = "none"
                self.alpha = 0.0
            return None

        if mode in ("glimpse", "peek"):
            self.timer -= dt
            if mode == "glimpse":
                self.alpha = min(1.0, self.alpha + dt * 2.5) if self.timer > 0.4 else max(0.0, self.alpha - dt * 3)
            if self.timer <= 0:
                self.mode = "none"
                self.alpha = 0.0
            return None

        # stalk / chase / linger / leave: światło rozwiewa
        if lit or room_lit:
            if mode == "leave":
                self.mode, self.timer = "fade", 0.45
            else:
                self.dispel(flashlight)
            return None

        self.alpha = min(1.0, self.alpha + dt * 1.6)
        flashlight.struggle = min(1.0, self.proximity * 0.9)

        if mode in ("stalk", "chase"):
            stalk = mode == "stalk"
            base, ramp, cap = (C.STALK_BASE, C.STALK_RAMP, C.STALK_MAX) if stalk else (C.CHASE_BASE, C.CHASE_RAMP, C.CHASE_MAX)
            speed = min(base + self.t * ramp, cap) * self.cfg.get("speed", 1.0)
            if player.running:
                speed += C.RUN_BONUS
            if self.t < (1.2 if stalk else 0.6):
                speed = 0.0  # chwila bezruchu: „czy coś tam stoi?”
            if player.hidden:
                if self._d <= 0.9:
                    self.mode, self.timer = "linger", random.uniform(2.2, 3.2)
                    audio.play("entity_sniff", 0.8)
                    self.bus.emit("entity_linger")
                    return None
            elif self._d <= C.CATCH_DIST:
                return self._caught()
            self._step_towards(world, player.x, player.z, speed * dt)
            return None

        if mode == "linger":
            self.timer -= dt
            if not player.hidden and self._d < 1.6:
                return self._caught()
            if self.timer <= 0:
                self.mode, self.timer = "leave", 2.6
                dists = world.path_distances(world.cell_of(player.x, player.z))
                far = max(dists, key=dists.get)
                self._leave_to = (far[0] + 0.5, far[1] + 0.5)
            return None

        if mode == "leave":
            self.timer -= dt
            tx, tz = getattr(self, "_leave_to", (self.x, self.z))
            self._move_direct(tx, tz, 0.9 * dt)
            if not player.hidden and self._d < 0.7:
                return self._caught()
            if self.timer < 0.8:
                self.alpha = max(0.0, self.timer / 0.8)
            if self.timer <= 0:
                self.mode = "none"
                self.dark_t = 0.0
                self.bus.emit("entity_left")
        return None

    def _move_direct(self, tx: float, tz: float, step: float) -> None:
        dx, dz = tx - self.x, tz - self.z
        d = math.hypot(dx, dz)
        if d > 1e-6:
            k = min(1.0, step / d)
            self.x += dx * k
            self.z += dz * k

    def _step_towards(self, world: World, tx: float, tz: float, step: float) -> None:
        here = world.cell_of(self.x, self.z)
        goal = world.cell_of(tx, tz)
        if here == goal or world.line_of_sight(self.x, self.z, tx, tz, "."):
            self._move_direct(tx, tz, step)
            return
        nxt = world.next_step(here, goal) if world.walkable(*here) else None
        if nxt is None:
            self._move_direct(tx, tz, step)
            return
        self._move_direct(nxt[0] + 0.5, nxt[1] + 0.5, step)

    def _caught(self) -> str:
        self.mode = "caught"
        self.alpha = 1.0
        self.bus.emit("caught")
        return "caught"

    def frame(self) -> int:
        """Klatka z assets/sprites/entity.png (13 klatek): 0-3 stoi, 4-9 idzie, 10-12 sięga."""
        if self.mode == "caught":
            return 12
        if self.mode in ("stalk", "chase", "leave") and self.t > 0.6:
            return 4 + int(self.anim * (9 if self.mode == "chase" else 6)) % 6
        if self.threatening and self._d < 1.4:
            return 10 + min(2, int((1.4 - self._d) * 3))
        return int(self.anim * 2.2) % 4
