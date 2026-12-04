"""Gracz w pierwszej osobie: ruch z kolizjami, bieg, kołysanie kamery, kroki."""
import math

from . import config as C
from .world import World, forward


class Player3D:
    def __init__(self, x: float, z: float, yaw: float):
        self.x, self.z = x, z
        self.yaw = yaw
        self.pitch = 0.0
        self.vx = self.vz = 0.0
        self.moving = False
        self.running = False
        self.hidden = False
        self.bob_t = 0.0
        self.bob = 0.0  # pionowe kołysanie (m)
        self.sway = 0.0
        self.step_acc = 0.0
        self.walk_time = 0.0
        self.stopped_time = 0.0
        self.speed = 0.0

    @property
    def facing(self) -> int:
        """Zgodność z modułami 2D (np. kroki za plecami): 1 albo -1."""
        return 1

    @property
    def eye(self) -> tuple[float, float, float]:
        return self.x, C.EYE_HEIGHT + self.bob, self.z

    def look_dir(self) -> tuple[float, float, float]:
        fx, fz = forward(self.yaw)
        cp = math.cos(math.radians(self.pitch))
        return fx * cp, -math.sin(math.radians(self.pitch)), fz * cp

    def turn(self, dyaw: float, dpitch: float) -> None:
        self.yaw = (self.yaw + dyaw) % 360
        self.pitch = max(-C.PITCH_LIMIT, min(C.PITCH_LIMIT, self.pitch + dpitch))

    def update(self, dt: float, move_f: float, move_r: float, run: bool, world: World, bus=None) -> None:
        if self.hidden:
            move_f = move_r = 0.0
        fx, fz = forward(self.yaw)
        rx, rz = fz, -fx  # prawo
        mx, mz = fx * move_f + rx * move_r, fz * move_f + rz * move_r
        n = math.hypot(mx, mz)
        if n > 1:
            mx, mz = mx / n, mz / n
        self.running = run and n > 0.1 and move_f > -0.1
        speed = C.RUN_SPEED if self.running else C.WALK_SPEED
        tx, tz = mx * speed, mz * speed
        acc = min(1.0, dt * (12.0 if n > 0 else 9.0))
        self.vx += (tx - self.vx) * acc
        self.vz += (tz - self.vz) * acc
        ox, oz = self.x, self.z
        self.x, self.z = world.move(self.x, self.z, self.vx * dt, self.vz * dt, C.PLAYER_RADIUS)
        real = math.hypot(self.x - ox, self.z - oz) / max(dt, 1e-6)
        self.speed = real
        self.moving = real > 0.25
        if self.moving:
            self.walk_time += dt
            self.stopped_time = 0.0
            self.bob_t += dt * (11.0 if self.running else 7.6)
            stride = 0.62 if self.running else 0.55
            self.step_acc += real * dt
            if self.step_acc >= stride:
                self.step_acc -= stride
                if bus:
                    bus.emit("step", x=self.x, z=self.z, run=self.running)
        else:
            self.stopped_time += dt
            if self.stopped_time > 0.15:
                self.walk_time = 0.0
            self.bob_t += dt * 1.3
        amp = (0.045 if self.running else 0.028) if self.moving else 0.006
        target = math.sin(self.bob_t * 2) * amp
        self.bob += (target - self.bob) * min(1.0, dt * 12)
        self.sway = math.cos(self.bob_t) * amp * 0.6
