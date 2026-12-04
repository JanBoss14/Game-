"""Rozgrywka 3D bez renderu: pokoje, gracz, latarka, Widmo, zdarzenia niepokoju, interakcje, zagadki,
prąd, punkty kontrolne, złapanie i zakończenia. Widok (game3d/view) tylko czyta ten stan i go rysuje,
a bot w testach steruje nim tym samym wejściem co gracz.

Wejście (inp): held(akcja), pressed(akcja), digit() -> int|None, look() -> (dx, dy) w pikselach myszy.
Akcje: forward back left right run flashlight battery interact hide notebook pause confirm backspace.
"""
import json
import math
import random

from game.engine import audio
from game.engine.config import DATA_DIR
from game.engine.events import EventBus
from game.engine.state import GameState
from game.mechanics.flashlight import Flashlight
from game.mechanics.jumpscare import Jumpscare
from game.mechanics.unease import UneaseDirector
from game.world.interactions import has_item, interact
from game.world.loader import load_content, load_rooms

from . import config as C
from .entity import Entity3D
from .player import Player3D
from .puzzles3d import make as make_puzzle
from .world import World, forward, load_world

AMBIENT_SOUNDS = ("ambient_flat", "ambient_stairs", "ambient_clock", "ambient_drip", "ambient_cellar",
                  "ambient_room7", "radio_static", "heartbeat", "entity_breath")
FADE_OUT, FADE_IN = 0.45, 0.6
HIDE_MODELS = {"wardrobe": 0.0, "closet": 0.0, "mailboxes": 0.05, "curtain": -0.12, "shower": 0.0,
               "washer_stack": 0.15, "cage_gate": 0.65}


def wrap(text: str, width: int = 64) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        lines.append(cur)
    return lines or [""]


class Dialogue:
    CPS = 55
    LINES = 3

    def __init__(self):
        self.pages: list[tuple[list[str], str | None]] = []
        self.t = 0.0

    @property
    def active(self) -> bool:
        return bool(self.pages)

    def show(self, messages, speaker=None) -> None:
        if not self.pages:
            self.t = 0.0
        for m in messages:
            if not m:
                continue
            lines = wrap(m)
            for i in range(0, len(lines), self.LINES):
                self.pages.append((lines[i:i + self.LINES], speaker))

    @property
    def page(self):
        return self.pages[0] if self.pages else None

    @property
    def shown_chars(self) -> int:
        return int(self.t * self.CPS)

    @property
    def typing(self) -> bool:
        return bool(self.pages) and self.shown_chars < sum(len(l) for l in self.pages[0][0])

    def advance(self) -> None:
        if not self.pages:
            return
        if self.typing:
            self.t = 999.0
            return
        self.pages.pop(0)
        self.t = 0.0
        audio.play("ui_tick", 0.35)

    def close(self) -> None:
        self.pages.clear()

    def update(self, dt: float) -> None:
        if self.pages:
            before = self.shown_chars
            self.t += dt
            if self.typing and self.shown_chars // 3 != before // 3:
                audio.play("type", 0.12)


class Captions:
    def __init__(self):
        self.items: list[list] = []  # [tekst, czas, długość, kolor]

    def add(self, text: str, seconds: float = 4.0, color=(178, 176, 196)) -> None:
        self.items = [i for i in self.items if i[0] != text][-1:]
        self.items.append([text, 0.0, seconds, color])

    def update(self, dt: float) -> None:
        for i in self.items:
            i[1] += dt
        self.items = [i for i in self.items if i[1] < i[2]]


class Menu:
    def __init__(self, items: list[tuple[str, str]]):
        self.items = items
        self.index = 0

    def update(self, inp) -> str | None:
        if inp.pressed("forward"):
            self.index = (self.index - 1) % len(self.items)
            audio.play("ui_move", 0.4)
        if inp.pressed("back"):
            self.index = (self.index + 1) % len(self.items)
            audio.play("ui_move", 0.4)
        if inp.pressed("confirm") or inp.pressed("interact"):
            audio.play("ui_select", 0.6)
            return self.items[self.index][0]
        return None


class Notebook:
    def __init__(self):
        self.open = False
        self.index = 0
        self.tab = 0  # 0 notatki, 1 kieszenie

    def show(self, state, note_id=None) -> None:
        ids = sorted(state.notes)
        self.index = ids.index(note_id) if note_id in ids else max(0, len(ids) - 1)
        self.tab = 0
        self.open = True
        audio.play("paper", 0.5)

    def handle(self, inp, state) -> None:
        n = len(state.notes)
        if inp.pressed("forward") or inp.pressed("back"):
            self.tab = 1 - self.tab
            audio.play("paper", 0.3)
        if self.tab == 0 and n:
            if inp.pressed("right"):
                self.index = (self.index + 1) % n
                audio.play("paper", 0.3)
            if inp.pressed("left"):
                self.index = (self.index - 1) % n
                audio.play("paper", 0.3)


class Unease3D(UneaseDirector):
    """Zdarzenia niepokoju z data/unease_events.json; pozycje dźwięków w 3D z data/unease3d.json."""

    def __init__(self, events, state, bus, session):
        super().__init__(events, state, bus)
        self.session = session

    def _fire(self, ev: dict, ctx: dict) -> None:
        st = self.state
        st.flags.add(f"unease:{ev['id']}")
        self.cooldowns[ev["id"]] = ev.get("cooldown", 30)
        self.global_cd = ev.get("gap", 14)
        st.unease += ev.get("unease", 3)
        for f in ev.get("set_flags", []):
            st.flags.add(f)
        if ev.get("sound"):
            vol = ev.get("volume", 0.8)
            at = self.session.event_position(ev)
            if ev["type"] == "steps_behind":
                audio.play(ev["sound"], vol, random.uniform(-0.35, 0.35))
            elif at:
                self.session.play_at(ev["sound"], at[0], at[1], vol)
            else:
                audio.play(ev["sound"], vol)
        self.bus.emit("unease", event=ev)


class Session:
    def __init__(self, state: GameState | None = None, bus: EventBus | None = None, checkpoint=None):
        self.content = load_content()
        self.rooms = load_rooms(self.content)
        self.event_pos = json.loads((DATA_DIR / "unease3d.json").read_text(encoding="utf-8"))
        self.state = state or GameState()
        self.bus = bus or EventBus()
        self.checkpoint = None
        resume = checkpoint is not None
        if resume:
            snap, (x, z, yaw) = checkpoint
            self.state.restore(snap)
            self.state.battery = max(self.state.battery, 35.0)
        self.room = self.rooms[self.state.room]
        self.world: World = load_world(self.state.room)
        if not resume:
            x, z, yaw = self.world.spawns.get(C.START_SPAWN) or next(iter(self.world.spawns.values()))
        self.player = Player3D(x, z, yaw)
        self.flashlight = Flashlight(self.state, self.bus)
        self.entity = Entity3D(self.state, self.bus)
        self.unease = Unease3D(self.content.unease, self.state, self.bus, self)
        self.dialogue = Dialogue()
        self.captions = Captions()
        self.notebook = Notebook()
        self.puzzle = None
        self.puzzle_close_t = 0.0
        self.hide = None  # {"obj", "pl", "back": (x, z, yaw, pitch), "t"}
        self.hide_cd = 0.0
        self.fade = 1.0
        self.transition = {"phase": "in", "door": None}
        self.t = 0.0
        self.room_t = 0.0
        self.fear = 0.0
        self.flash = 0.0
        self.power_t = 0.0
        self.paused: Menu | None = None
        self.show_controls = False
        self.gameover = None  # {"t", "line", "menu"}
        self.scare = Jumpscare()  # zasłużone jumpscare'y (data/jumpscares.json)
        self.ending_t = None
        self.ending_kind = None
        self.request = None  # dla aplikacji: ("ending", kind) | ("retry",) | ("menu",) | ("quit",) | ("fullscreen",)
        self.card = None  # (nazwa, podtytuł, czas)
        self.target = None
        self.target_t = 0.0
        self.version = 0  # rośnie przy zmianie pokoju (widok przebudowuje scenę)
        self._walked = 0.0
        self.shake = 0.0
        self._bind_events()
        self._enter_room(first=not resume)
        self.intro_t = 0.0 if not resume else None
        if resume:
            self.captions.add("...znowu tutaj.", 3.0)
            if "power_on" in self.state.flags:
                self.power_t = 2.5

    # --- zdarzenia ------------------------------------------------------------------------------

    def _bind_events(self) -> None:
        bus = self.bus
        bus._handlers.clear()
        UneaseDirector.__init__(self.unease, self.content.unease, self.state, bus)
        sounds = self.content.sounds

        def on_step(x, z, run):
            s = sounds.get("step_run" if run else "step", {})
            audio.play(s.get("name", "step"), s.get("volume", 0.3) * random.uniform(0.8, 1.1), random.uniform(-0.15, 0.15))

        bus.on("step", on_step)
        for name in ("item_picked", "note_picked", "container_opened"):
            bus.on(name, lambda **_: self.save_checkpoint())
        bus.on("unease", self._on_unease)
        bus.on("battery_empty", lambda: self.captions.add("Latarka gaśnie. Bateria wyczerpana.", 4, (200, 140, 120)))

    def _on_unease(self, event: dict) -> None:
        if event.get("caption"):
            self.captions.add(event["caption"], event.get("caption_time", 4.5))
        kind = event["type"]
        if kind == "glimpse":
            pos = self._ahead_point(self.event_pos.get(event["id"], {}).get("distance", 8.0), 3.0)
            if pos:
                self.flashlight.force_off(event.get("seconds", 2.5))
                self.entity.glimpse(pos[0], pos[1], event.get("seconds", 2.5))
        elif kind == "peek":
            pos = self._ahead_point(self.event_pos.get("peek", {}).get("distance", 5.0), 2.5)
            if pos:
                self.entity.peek(pos[0], pos[1], event.get("seconds", 0.16))

    def _ahead_point(self, want: float, minimum: float):
        p = self.player
        d = min(want, self.world.ray_length(p.x, p.z, p.yaw) - 0.6)
        if d < minimum:
            return None
        fx, fz = forward(p.yaw)
        return p.x + fx * d, p.z + fz * d

    def event_position(self, ev: dict):
        at = self.event_pos.get(ev["id"], {}).get("at")
        if not at:
            return None
        if at.startswith("door:"):
            pl = self.world.doors.get(at[5:])
        else:
            pl = self.world.objects.get(at)
        return (pl.center[0], pl.center[2]) if pl else None

    def play_at(self, name: str, x: float, z: float, volume: float = 0.8) -> None:
        p = self.player
        dx, dz = x - p.x, z - p.z
        d = math.hypot(dx, dz) or 1.0
        fx, fz = forward(p.yaw)
        pan = (dx * fz - dz * fx) / d
        audio.play(name, volume * max(0.25, min(1.0, 3.0 / d)), max(-1.0, min(1.0, pan)))

    # --- pomocnicze ------------------------------------------------------------------------------

    @property
    def power(self) -> bool:
        return "power_on" in self.state.flags and bool(self.world.lamps)

    @property
    def lit(self) -> bool:
        return self.flashlight.lit or self.power

    def obj(self, oid: str):
        return next((o for o in self.room.objects if o.id == oid), None)

    def visible(self, obj) -> bool:
        return obj.visible(self.state.flags, self.flashlight.lit, self.power)

    def door(self, to: str):
        return next((d for d in self.room.doors if d.to == to), None)

    def _candidates(self):
        for o in self.room.objects:
            if o.id in self.world.objects and self.visible(o):
                yield "object", o, self.world.objects[o.id]
        for d in self.room.doors:
            if d.to in self.world.doors:
                yield "door", d, self.world.doors[d.to]

    def find_target(self):
        """Obiekt, na który patrzy gracz (kąt od środka ekranu + zasięg + linia wzroku)."""
        if self.hide:
            return "object", self.hide["obj"], self.hide["pl"]
        p = self.player
        ex, ey, ez = p.eye
        lx, ly, lz = p.look_dir()
        best, best_score = None, 1e9
        for kind, thing, pl in self._candidates():
            cx, cy, cz = pl.center
            dx, dy, dz = cx - ex, cy - ey, cz - ez
            dist = math.sqrt(dx * dx + dy * dy + dz * dz)
            flat = math.hypot(dx, dz)
            if flat - pl.radius * 0.6 > C.REACH or dist < 1e-3:
                continue
            cos = (dx * lx + dy * ly + dz * lz) / dist
            ang = math.degrees(math.acos(max(-1.0, min(1.0, cos))))
            allow = max(11.0, math.degrees(math.atan2(pl.radius, dist)) + 5)
            if ang > allow:
                continue
            if not self.world.line_of_sight(p.x, p.z, cx, cz, "."):
                continue
            score = ang / allow + dist * 0.15
            if score < best_score:
                best, best_score = (kind, thing, pl), score
        return best

    def prompt(self, target=None) -> str:
        target = target or self.target
        if not target:
            return ""
        kind, thing, _ = target
        verbs = self.content.texts["verbs"]
        if kind == "door":
            if thing.puzzle and f"solved:{thing.puzzle}" not in self.state.flags:
                return f"{verbs['code']}: {thing.label}"
            return f"{verbs.get(thing.kind, verbs['door'])}: {thing.label}"
        if thing.type == "hide":
            return verbs["hide_out"] if self.hide else f"{verbs['hide_in']}: {thing.label}"
        return f"{verbs.get(thing.type, verbs['examine'])}: {thing.label}"

    def say(self, messages, speaker=None) -> None:
        if messages:
            self.dialogue.show(messages, speaker)

    def sound(self, key) -> None:
        if not key:
            return
        s = self.content.sounds.get(key, {"name": key, "volume": 0.7})
        audio.play(s.get("name", key), s.get("volume", 0.7))

    # --- pokoje ---------------------------------------------------------------------------------

    def _enter_room(self, first: bool = False) -> None:
        st = self.state
        first_visit = f"visited:{self.room.id}" not in st.flags
        st.room = self.room.id
        st.flags.add(f"visited:{self.room.id}")
        for o in self.room.objects:
            o.apply_variants(st.flags)
        self.world.apply_variants(st.flags)
        self.entity.enter_room(self.room.entity)
        self.unease.room_entered()
        self.room_t = 0.0
        self.card = [self.room.name, self.room.subtitle if first_visit else "", 0.0]
        for name in AMBIENT_SOUNDS:
            audio.loop(name, 0.0, 1.2)
        if self.room.sound:
            audio.loop(self.room.sound, 0.55, 1.5)
        self.version += 1
        self.save_checkpoint()
        self.bus.emit("room_entered", room=self.room.id)

    def save_checkpoint(self) -> None:
        p = self.player
        self.checkpoint = (self.state.snapshot(), (p.x, p.z, p.yaw))

    def _go(self, door) -> None:
        self.room = self.rooms[door.to]
        self.world = load_world(door.to)
        x, z, yaw = self.world.spawns[door.spawn]
        p = self.player
        p.x, p.z, p.yaw, p.pitch = x, z, yaw, 0.0
        p.vx = p.vz = 0.0
        self._enter_room()

    def use_door(self, door) -> None:
        st, texts = self.state, self.content.texts
        if door.puzzle and f"solved:{door.puzzle}" not in st.flags:
            self.puzzle = make_puzzle(door.puzzle, self.content.puzzles[door.puzzle], st)
            audio.play("ui_select", 0.4)
            return
        unlocked = f"unlocked:{self.room.id}:{door.to}"
        if door.requires and unlocked not in st.flags:
            if not has_item(st, door.requires):
                audio.play("door_locked", 0.8)
                self.say([door.locked_text or texts["door_locked"]])
                return
            if door.requires_flag and door.requires_flag not in st.flags:
                audio.play("door_locked", 0.8)
                self.say([door.flag_text or texts["door_locked"]])
                return
            st.flags.add(unlocked)
            audio.play("key_turn", 0.8)
            self.say([texts["door_unlocked"].format(name=self.content.items[door.requires]["name"])])
            return
        if door.requires_flag and door.requires_flag not in st.flags:
            audio.play("door_locked", 0.8)
            self.say([door.flag_text or texts["door_locked"]])
            return
        audio.play(door.sound, 0.75)
        self.transition = {"phase": "out", "door": door}

    def use_object(self, obj) -> None:
        st, texts = self.state, self.content.texts
        if obj.type == "fusebox":
            if f"solved:{obj.puzzle}" in st.flags:
                self.say([texts["fusebox_done"]])
                return
            order = self.content.puzzles[obj.puzzle]["order"]
            have = sum(1 for f in order if f in st.inventory)
            if have < len(order):
                self.say([texts["fusebox_missing"].format(n=have)])
                audio.play("metal_tap", 0.6)
                return
            self.puzzle = make_puzzle(obj.puzzle, self.content.puzzles[obj.puzzle], st)
            audio.play("drawer", 0.6)
            return
        if obj.type == "ending":
            if "taken:n10" not in st.flags and "examined:kasia" not in st.flags:
                st.flags.add("examined:kasia")
                self.say([texts["ending_locked"]])
                return
            self._start_ending()
            return
        if obj.type == "mirror":
            dark = not self.flashlight.lit
            if dark and self.scare.trigger("mirror", st.flags):  # raz na grę: Widmo tuż za tobą
                st.flags.add("unease:lustro")
                self.say([texts["mirror_dark"]])
                st.unease += 6
            elif dark and "unease:lustro" in st.flags:
                self.say([texts["mirror_dark"]])
                st.unease += 3
            else:
                self.say([texts["mirror_light"] if not dark else obj.text])
            return
        if obj.type == "hide":
            self.toggle_hide(obj)
            return
        if obj.type == "window":
            audio.play("ambient_wind", 0.0)
        outcome = interact(obj, st, self.bus, self.content)
        self.sound(outcome.sound)
        if obj.type == "radio":
            audio.play("radio_static_burst", 0.5)
        if outcome.messages:
            self.say(outcome.messages, outcome.speaker)
        if outcome.read_note:
            self.notebook.show(st, outcome.read_note)
        for o in self.room.objects:
            o.apply_variants(st.flags)
        self.world.apply_variants(st.flags)

    # --- kryjówki --------------------------------------------------------------------------------

    def toggle_hide(self, obj) -> None:
        p = self.player
        if self.hide:
            pl = self.hide["pl"]
            bx, bz, byaw, bpitch = self.hide["back"]
            fx, fz = forward(pl.yaw)
            out = pl.spec.d / 2 + 0.45 if pl.model != "cage_gate" else -0.35
            x, z = self.world.free_spot(pl.pos[0] + fx * out, pl.pos[2] + fz * out, C.PLAYER_RADIUS)
            p.x, p.z, p.pitch = x, z, 0.0
            p.hidden = False
            self.hide = None
            self.hide_cd = 0.6
            audio.play("wardrobe", 0.6)
            self.bus.emit("hide_ended", id=obj.id)
            return
        if self.hide_cd > 0:
            return
        pl = self.world.objects[obj.id]
        fx, fz = forward(pl.yaw)
        inset = HIDE_MODELS.get(pl.model, 0.0)
        self.hide = {"obj": obj, "pl": pl, "back": (p.x, p.z, p.yaw, p.pitch), "t": 0.0}
        p.x, p.z = pl.pos[0] + fx * inset, pl.pos[2] + fz * inset
        p.yaw, p.pitch = pl.yaw, 0.0
        p.vx = p.vz = 0.0
        p.hidden = True
        audio.play("wardrobe", 0.7)
        self.bus.emit("hide_started", id=obj.id)
        if "tip:hide" not in self.state.flags:
            self.state.flags.add("tip:hide")
            self.captions.add(self.content.texts["hide_tip"], 4.5)

    # --- prąd i zakończenia --------------------------------------------------------------------

    def _power_on(self) -> None:
        self.state.flags.update({"power_on", "power_restored"})
        self.power_t = C.POWER_SECONDS
        self.flash = 1.0
        audio.play("power_on", 1.0)
        self.captions.add(self.content.texts["power_on"], 5, (230, 220, 170))
        self.entity.mode = "none"

    def _overload(self) -> None:
        st = self.state
        st.flags.discard("power_on")
        st.flags.update({"door7_released", "overload"})
        st.unease += 12
        self.flash = 0.7
        self.shake = 0.6
        audio.play("power_down", 1.0)
        self.flashlight.force_off(3.4)
        self.captions.add(self.content.texts["power_overload"], 6, (220, 160, 130))
        for o in self.room.objects:
            o.apply_variants(st.flags)
        if self.room.entity:
            self.entity.chase(self.world, self.player)

    def _fuse_fail(self) -> None:
        self.flashlight.force_off(2.2)
        self.flash = 0.4
        self.scare.trigger("fuse", self.state.flags)  # w błysku przepięcia: jej twarz
        self.shake = 0.4
        self.state.unease += 8
        self.say([self.content.puzzles["bezpieczniki"].get("fail", "")])
        if self.room.entity:
            self.entity.chase(self.world, self.player, 5.5)

    def _start_ending(self) -> None:
        need = self.content.endings.get("threshold", 6)
        self.ending_kind = "good" if len(self.state.notes) >= need else "bad"
        self.ending_t = 0.0
        audio.play("ending_sting", 0.9)

    def _caught(self) -> None:
        st = self.state
        st.deaths += 1
        self.gameover = {"t": 0.0, "line": random.choice(self.content.texts["caught"]), "menu": None}
        if self.scare.trigger("caught"):
            self.gameover["t"] = -self.scare.cfg.get("dur", 1.0)  # najpierw twarz, potem ekran końca
        if self.hide:
            self.player.hidden = False
            self.hide = None
        audio.play("caught", 1.0)
        for name in AMBIENT_SOUNDS:
            audio.loop(name, 0.0, 0.3)

    # --- pętla ---------------------------------------------------------------------------------

    def escape(self) -> None:
        if self.gameover or self.ending_t is not None:
            return
        if self.puzzle:
            if not self.puzzle.result:
                self.puzzle = None
            return
        if self.notebook.open:
            self.notebook.open = False
            return
        if self.dialogue.active:
            self.dialogue.close()
            return
        if self.paused:
            if self.show_controls:
                self.show_controls = False
            else:
                self.paused = None
            return
        t = self.content.texts
        self.paused = Menu([("resume", t["pause_resume"]), ("controls", t["pause_controls"]),
                            ("fullscreen", t["pause_fullscreen"]), ("menu", t["pause_menu"]), ("quit", t["pause_quit"])])
        audio.play("ui_select", 0.5)

    @property
    def blocking_ui(self) -> bool:
        return bool(self.puzzle or self.notebook.open or self.paused or self.gameover or self.ending_t is not None
                    or self.scare.active)

    def update(self, dt: float, inp) -> None:
        st = self.state
        self.t += dt
        self.captions.update(dt)
        self.dialogue.update(dt)
        self.flash = max(0.0, self.flash - dt * 1.5)
        self.shake = max(0.0, self.shake - dt)
        self.scare.update(dt)
        if self.card:
            self.card[2] += dt
            if self.card[2] > 5.0:
                self.card = None
        audio.update(dt)
        if inp.pressed("pause"):
            self.escape()

        if self.gameover:
            self._update_gameover(dt, inp)
            return
        if self.scare.active:  # nakładka jumpscare'a: gra stoi
            return
        if self.ending_t is not None:
            self.ending_t += dt
            audio.loop("heartbeat", 0.0, 1.0)
            if self.ending_t > 2.2 and not self.request:
                for name in AMBIENT_SOUNDS:
                    audio.loop(name, 0.0, 1.0)
                self.request = ("ending", self.ending_kind)
            return
        if self.paused:
            self._update_pause(inp)
            return

        st.play_time += dt
        self.room_t += dt
        self.hide_cd = max(0.0, self.hide_cd - dt)
        if self.intro_t is not None:
            self.intro_t += dt
            if self.intro_t > 1.2 and "tip:wake" not in st.flags:
                st.flags.add("tip:wake")
                self.captions.add("Kasia?... Kasiu!", 3.5, (214, 210, 200))
            if self.intro_t > 5.0:
                self.captions.add("WSAD: ruch   mysz: rozglądanie   F: latarka   E: działaj   Tab: notatnik", 6,
                                  (160, 160, 150))
                self.intro_t = None

        if self.power_t > 0:
            self.power_t -= dt
            if self.power_t <= 0:
                self._overload()

        if self.puzzle:
            self._update_puzzle(dt, inp)
            self._update_world(dt, inp, moving=False)
            return
        if self.transition:
            self._update_transition(dt)
            self._update_world(dt, inp, moving=False)
            return
        if self.notebook.open:
            if inp.pressed("notebook") or inp.pressed("interact"):
                self.notebook.open = False
            else:
                self.notebook.handle(inp, st)
            return
        if self.dialogue.active:
            if inp.pressed("interact") or inp.pressed("confirm"):
                self.dialogue.advance()
            self._update_world(dt, inp, moving=False)
            return
        if inp.pressed("notebook"):
            self.notebook.show(st)
            return

        if inp.pressed("flashlight") and not self.hide:
            if self.flashlight.toggle() == "flashlight_dead":
                self.captions.add(self.content.texts["flashlight_dead"], 3)
            if not st.flashlight_on and "tip:dark" not in st.flags:
                st.flags.add("tip:dark")
                self.captions.add(self.content.texts["first_dark_tip"], 5)
        if inp.pressed("battery"):
            if self.flashlight.swap_battery():
                self.captions.add(self.content.texts["battery_swapped"], 3)
            else:
                self.captions.add(self.content.texts["battery_none"], 2.5)

        self._update_world(dt, inp, moving=True)
        if self.gameover:
            return
        target = self.find_target()
        if (target and target[1]) is not (self.target and self.target[1]):
            self.target_t = 0.0
        self.target = target
        self.target_t += dt
        if not target:
            return
        kind, thing, _ = target
        wants_hide = inp.pressed("hide") and kind == "object" and thing.type == "hide"
        if inp.pressed("interact") or wants_hide:
            self.use_door(thing) if kind == "door" else self.use_object(thing)

    def _update_puzzle(self, dt: float, inp) -> None:
        st = self.state
        pz = self.puzzle
        pz.update(inp, dt)
        if self.puzzle_close_t > 0:
            self.puzzle_close_t -= dt
            if self.puzzle_close_t <= 0:
                self.puzzle = None
                if pz.result == "solved":
                    st.flags.add(f"solved:{pz.id}")
                    if pz.kind == "fuses":
                        for f in pz.order:
                            if f in st.inventory:
                                st.inventory.remove(f)
                        self.say([pz.success])
                        self._power_on()
                    else:
                        self.say([pz.success])
                    self.save_checkpoint()
                else:
                    self._fuse_fail()
            return
        if pz.result:
            self.puzzle_close_t = 0.9 if pz.result == "solved" else 0.7

    def _update_world(self, dt: float, inp, moving: bool) -> None:
        st = self.state
        p = self.player
        dx, dy = inp.look()
        if not self.blocking_ui:
            p.turn(dx * C.MOUSE_SENS, dy * C.MOUSE_SENS)
            if self.hide:  # z kryjówki widać tylko przez szparę
                base = self.hide["pl"].yaw
                rel = (p.yaw - base + 180) % 360 - 180
                p.yaw = (base + max(-35, min(35, rel))) % 360
                p.pitch = max(-25, min(25, p.pitch))
        f = r = 0.0
        if moving and not self.hide:
            f = (1.0 if inp.held("forward") else 0.0) - (1.0 if inp.held("back") else 0.0)
            r = (1.0 if inp.held("right") else 0.0) - (1.0 if inp.held("left") else 0.0)
        p.update(dt, f, r, inp.held("run"), self.world, self.bus)
        if self.hide:
            self.hide["t"] += dt
            if st.flashlight_on:
                st.flashlight_on = False
        self.flashlight.update(dt, hidden=bool(self.hide))

        if self.transition:
            return
        result = self.entity.update(dt, self.world, p, self.flashlight, self.power)
        if result == "caught":
            self._caught()
            return
        ctx = {"lit": self.lit, "hidden": p.hidden, "entity_active": self.entity.active, "player": p,
               "stopped_time": p.stopped_time, "walked": self._walked, "cam_x": 0, "room_time": self.room_t}
        self.unease.update(dt, ctx)
        if p.moving:
            self._walked = p.walk_time
        elif p.stopped_time > 0.1:
            self._walked = 0.0

        target_fear = self.entity.proximity if self.entity.mode != "glimpse" else 0.35
        self.fear += (target_fear - self.fear) * min(1.0, dt * 3)
        audio.loop("heartbeat", min(1.0, self.fear * 1.3), 0.5)
        audio.loop("entity_breath", self.entity.proximity * (0.0 if self.flashlight.lit else 0.8), 0.4)
        radio = self.world.objects.get("radio")
        if radio:
            d = math.hypot(radio.pos[0] - p.x, radio.pos[2] - p.z)
            audio.loop("radio_static", max(0.0, 1 - d / 7.0) * 0.35, 0.8)
        else:
            audio.loop("radio_static", 0.0, 0.6)

    def _update_transition(self, dt: float) -> None:
        tr = self.transition
        if tr["phase"] == "out":
            self.fade = min(1.0, self.fade + dt / FADE_OUT)
            if self.fade >= 1.0:
                if tr["door"]:
                    self._go(tr["door"])
                tr["phase"] = "in"
        else:
            self.fade = max(0.0, self.fade - dt / FADE_IN)
            if self.fade <= 0.0:
                self.transition = None

    def _update_pause(self, inp) -> None:
        if self.show_controls:
            if inp.pressed("confirm") or inp.pressed("interact"):
                self.show_controls = False
            return
        choice = self.paused.update(inp)
        if choice == "resume":
            self.paused = None
        elif choice == "controls":
            self.show_controls = True
        elif choice in ("fullscreen", "menu", "quit"):
            self.request = (choice,)
            if choice == "fullscreen":
                self.paused = None

    def _update_gameover(self, dt: float, inp) -> None:
        go = self.gameover
        go["t"] += dt
        audio.loop("heartbeat", 0.0, 0.2)
        audio.loop("entity_breath", 0.0, 0.2)
        if go["t"] > 2.4 and go["menu"] is None:
            t = self.content.texts
            go["menu"] = Menu([("retry", t["gameover_retry"]), ("menu", t["gameover_menu"])])
        if go["menu"]:
            choice = go["menu"].update(inp)
            if choice:
                self.request = (choice,)
