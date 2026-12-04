"""Latarka: bateria, migotanie, wymiana baterii (R), wymuszone zgaśnięcia (zdarzenia)."""
import math
import random

from ..engine import audio
from ..engine.config import BATTERY_DRAIN, BATTERY_LOW


class Flashlight:
    def __init__(self, state, bus):
        self.state = state
        self.bus = bus
        self.intensity = 1.0 if state.flashlight_on else 0.0
        self.forced_off = 0.0  # sekundy wymuszonej ciemności
        self.struggle = 0.0  # 0..1, Widmo blisko = światło się dławi
        self._flicker_t = 0.0
        self._flicker_level = 1.0
        self.t = 0.0

    @property
    def dead(self) -> bool:
        return self.state.battery <= 0.0

    @property
    def lit(self) -> bool:
        """Czy latarka realnie świeci (dla Widma i zagadek)."""
        return self.state.flashlight_on and not self.dead and self.forced_off <= 0 and self.intensity > 0.35

    def toggle(self) -> str | None:
        st = self.state
        st.flashlight_on = not st.flashlight_on
        audio.play("flashlight_click", 0.8)
        self.bus.emit("flashlight", on=st.flashlight_on)
        if st.flashlight_on and self.dead:
            return "flashlight_dead"
        return None

    def swap_battery(self) -> bool:
        st = self.state
        if "battery" not in st.inventory:
            return False
        st.inventory.remove("battery")
        st.battery = 100.0
        audio.play("battery_swap", 0.9)
        self.bus.emit("battery_swapped")
        return True

    def force_off(self, seconds: float) -> None:
        self.forced_off = max(self.forced_off, seconds)

    def drain(self, amount: float) -> None:
        self.state.battery = max(0.0, self.state.battery - amount)

    def update(self, dt: float, hidden: bool = False) -> None:
        st = self.state
        self.t += dt
        if self.forced_off > 0:
            self.forced_off -= dt
        on = st.flashlight_on and not self.dead and not hidden
        if on and self.forced_off <= 0:
            st.battery = max(0.0, st.battery - BATTERY_DRAIN * dt * (1.0 + self.struggle * 1.5))
            if st.battery <= 0:
                audio.play("flashlight_die", 0.8)
                self.bus.emit("battery_empty")
        # migotanie: niska bateria albo bliskość Widma
        self._flicker_t -= dt
        low = st.battery < BATTERY_LOW
        chance = (0.0 if not low else (BATTERY_LOW - st.battery) / BATTERY_LOW * 0.9 + 0.1) + self.struggle
        if self._flicker_t <= 0:
            if random.random() < chance:
                self._flicker_level = random.choice((0.0, 0.15, 0.4, 0.7))
                self._flicker_t = random.uniform(0.03, 0.12)
            else:
                self._flicker_level = 1.0
                self._flicker_t = random.uniform(0.1, 0.6)
        target = 0.0
        if on and self.forced_off <= 0:
            target = self._flicker_level
            if low:
                target *= 0.55 + 0.45 * st.battery / BATTERY_LOW
            target *= 0.97 + 0.03 * math.sin(self.t * 13)
        speed = 25.0 if target < self.intensity else 12.0
        self.intensity += (target - self.intensity) * min(1.0, dt * speed)
