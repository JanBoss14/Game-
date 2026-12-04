"""Zdarzenia niepokoju (data/unease_events.json). Nie są jumpscare'ami: kroki za plecami, szepty,
przesunięte przedmioty, opóźnione odbicie, radio, które włącza się samo, sylwetka na końcu snopu światła.

Każde zdarzenie: id, type, room?, min_unease, requires[], forbids[], trigger (enter|tick|stop|dark),
chance (na sekundę dla tick/dark), once, cooldown, oraz parametry typu (sound, caption, flag, seconds, x...).
"""
import random

from ..engine import audio


class UneaseDirector:
    def __init__(self, events: list[dict], state, bus):
        self.events = events
        self.state = state
        self.bus = bus
        self.cooldowns: dict[str, float] = {}
        self.global_cd = 6.0
        self.peek = None  # (x, czas) sylwetka na końcu snopu
        self._entered = False
        bus.on("note_picked", lambda **_: self._bump(1.5))
        bus.on("entity_dispelled", lambda **_: self._bump(2))

    def _bump(self, v: float) -> None:
        self.state.unease += v

    def room_entered(self) -> None:
        self._entered = True

    def _eligible(self, ev: dict, ctx: dict, trigger: str) -> bool:
        st = self.state
        if ev.get("trigger", "tick") != trigger:
            return False
        if ev.get("room") and ev["room"] != st.room:
            return False
        if ev.get("once", True) and f"unease:{ev['id']}" in st.flags:
            return False
        if self.cooldowns.get(ev["id"], 0) > 0:
            return False
        if ctx.get("room_time", 99) < ev.get("after", 0):
            return False
        if st.unease < ev.get("min_unease", 0):
            return False
        if not all(f in st.flags for f in ev.get("requires", [])):
            return False
        if any(f in st.flags for f in ev.get("forbids", [])):
            return False
        need = ev.get("light")  # "on" | "off" | None
        if need == "on" and not ctx["lit"]:
            return False
        if need == "off" and ctx["lit"]:
            return False
        if ctx["entity_active"] and ev["type"] not in ("set_flag",):
            return False
        return True

    def update(self, dt: float, ctx: dict) -> list[dict]:
        """ctx: lit, entity_active, player, moving, stopped_time, cam_x. Zwraca listę odpalonych zdarzeń."""
        st = self.state
        if not ctx["lit"] and not ctx["hidden"]:
            st.unease += dt * 0.22
        for k in list(self.cooldowns):
            self.cooldowns[k] -= dt
        self.global_cd -= dt
        if self.peek:
            self.peek = (self.peek[0], self.peek[1] - dt)
            if self.peek[1] <= 0:
                self.peek = None

        fired = []
        triggers = []
        if self._entered:
            triggers.append("enter")
            self._entered = False
        triggers.append("tick")
        if ctx["stopped_time"] > 0 and ctx["stopped_time"] < dt * 1.5 and ctx["walked"] > 1.5:
            triggers.append("stop")
        for trig in triggers:
            for ev in self.events:
                if trig != "enter" and self.global_cd > 0:
                    continue
                if not self._eligible(ev, ctx, trig):
                    continue
                if trig in ("tick", "stop") and random.random() > ev.get("chance", 1.0) * (dt if trig == "tick" else 1.0):
                    continue
                self._fire(ev, ctx)
                fired.append(ev)
                if trig != "enter":
                    break
        return fired

    def _fire(self, ev: dict, ctx: dict) -> None:
        st = self.state
        st.flags.add(f"unease:{ev['id']}")
        self.cooldowns[ev["id"]] = ev.get("cooldown", 30)
        self.global_cd = ev.get("gap", 14)
        st.unease += ev.get("unease", 3)
        for f in ev.get("set_flags", []):
            st.flags.add(f)
        player = ctx["player"]
        kind = ev["type"]
        if ev.get("sound"):
            if kind == "steps_behind":
                pan = -0.8 * player.facing
                audio.play(ev["sound"], ev.get("volume", 0.8), pan)
            elif "x" in ev:
                audio.play_at(ev["sound"], ev["x"], ctx["cam_x"], ev.get("volume", 0.8))
            else:
                audio.play(ev["sound"], ev.get("volume", 0.8))
        if kind == "peek":
            dist = ev.get("distance", 190)
            self.peek = (player.x + player.facing * dist, ev.get("seconds", 0.18))
        self.bus.emit("unease", event=ev)
