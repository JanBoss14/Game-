"""Główna scena rozgrywki.

Kolejność rysowania: tło, okna, drzwi, obiekty, gracz -> mapa światła (mnożenie) -> rzeczy świecące same
(farba fosforyzująca, Widmo, diody) -> kryjówka -> efekty ekranu -> interfejs.
"""
import math
import random
from collections import deque

import pygame

from .engine import assets, audio, lighting, postfx
from .engine.config import FLOOR_Y, HEIGHT, START_SPAWN, WIDTH
from .engine.scene import Scene
from .engine.textfx import painted
from .mechanics.entity import EntityDirector
from .mechanics.flashlight import Flashlight
from .mechanics.hiding import Hiding
from .mechanics.jumpscare import Jumpscare
from .mechanics.player import CELL as PLAYER_CELL
from .mechanics.player import Player
from .mechanics.puzzles import make_puzzle
from .mechanics.unease import UneaseDirector
from .ui.captions import Captions
from .ui.dialogue_box import DialogueBox
from .ui.hud import Hud
from .ui.jumpscare import draw_jumpscare
from .ui.menu import Menu
from .ui.notebook import Notebook
from .world.interactions import has_item, interact
from .world.loader import load_content, load_rooms

FADE_OUT = 0.35
FADE_IN = 0.45
REACH = 12  # o ile pikseli poza obiekt można stać, żeby go użyć
POWER_SECONDS = 7.5
AMBIENT_SOUNDS = ("ambient_flat", "ambient_stairs", "ambient_clock", "ambient_drip", "ambient_cellar", "ambient_room7")


class PlayScene(Scene):
    def __init__(self, app, resume: bool = False):
        super().__init__(app)
        self.content = load_content()
        self.rooms = load_rooms(self.content)
        state = self.app.state
        bus = self.app.bus
        self.bus = bus
        if resume and getattr(app, "checkpoint", None):
            snap, x = app.checkpoint
            state.restore(snap)
            state.battery = max(state.battery, 35.0)
            spawn_x = x
        else:
            spawn_x = self.rooms[state.room].spawns.get(START_SPAWN, 100)
        self.room = self.rooms[state.room]
        self.player = Player(spawn_x)
        self.flashlight = Flashlight(state, bus)
        self.entity = EntityDirector(state, bus)
        self.hiding = Hiding()
        self.unease = UneaseDirector(self.content.unease, state, bus)
        self.dialogue = DialogueBox()
        self.captions = Captions()
        self.notebook = Notebook(self.content)
        self.hud = Hud(self.content)
        self.puzzle = None
        self.puzzle_close_t = 0.0
        self.lightmap = lighting.LightMap()
        self.world = pygame.Surface((WIDTH, HEIGHT))
        self.cam_x = 0.0
        self.fade = 1.0
        self.transition = {"phase": "in", "door": None}
        self.open_door = None
        self.t = 0.0
        self.room_t = 0.0
        self.fear = 0.0
        self.flash = 0.0  # biały błysk (prąd, przepięcie)
        self.power_t = 0.0
        self.paused = None  # Menu pauzy
        self.show_controls = False
        self.gameover = None  # {"t", "line", "menu"}
        self.scare = Jumpscare()  # zasłużone jumpscare'y (data/jumpscares.json)
        self.ending_t = None
        self.ending_kind = None
        self.mirror_hist: deque = deque(maxlen=90)
        rng = random.Random(5)
        self.motes = [[rng.uniform(0, 1000), rng.uniform(60, 215), rng.uniform(0, 6.28)] for _ in range(70)]
        self.breath: list[list[float]] = []  # [x, y, wiek]
        self.breath_t = 1.0
        self.last_target = None
        self.prompt_a = 0.0
        self._bind_events()
        self._enter_room(first=not resume)
        if not resume and not state.flags & {"intro_done"}:
            state.flags.add("intro_done")
            self.intro_t = 0.0
        else:
            self.intro_t = None
        if resume:
            self.captions.add("...znowu tutaj.", 3.0)
            if "power_on" in state.flags:  # zginął w trakcie sekwencji prądu: dokończ ją
                self.power_t = 2.5

    # --- zdarzenia ---------------------------------------------------------------------------

    def _bind_events(self) -> None:
        bus = self.bus
        bus._handlers.clear()
        self.unease.__init__(self.content.unease, self.app.state, bus)
        sounds = self.content.sounds

        def snd(key, default, vol):
            s = sounds.get(key, {})
            return s.get("name", default), s.get("volume", vol)

        def on_step(x, run):
            name, vol = snd("step_run" if run else "step", "step", 0.4 if run else 0.28)
            audio.play_at(name, x, self.cam_x, vol * random.uniform(0.8, 1.1))

        bus.on("step", on_step)
        bus.on("item_picked", lambda **_: self._save_checkpoint())
        bus.on("note_picked", lambda **_: self._save_checkpoint())
        bus.on("container_opened", lambda **_: self._save_checkpoint())
        bus.on("unease", self._on_unease)
        bus.on("entity_spawned", lambda **_: None)
        bus.on("battery_empty", lambda: self.captions.add("Latarka gaśnie. Bateria wyczerpana.", 4, (200, 140, 120)))

    def _on_unease(self, event: dict) -> None:
        kind = event["type"]
        if event.get("caption"):
            self.captions.add(event["caption"], event.get("caption_time", 4.5))
        if kind == "glimpse":
            x = self.player.x + self.player.facing * event.get("offset", 300)
            x = max(30, min(self.room.width - 30, x))
            self.flashlight.force_off(event.get("seconds", 2.5))
            self.entity.glimpse(x, event.get("seconds", 2.5))

    # --- pomocnicze -------------------------------------------------------------------------

    @property
    def power(self) -> bool:
        return "power_on" in self.app.state.flags and bool(self.room.lamps)

    def _update_camera(self, dt: float = 1.0) -> None:
        look = self.player.facing * 40 if not self.player.hidden else 0
        target = max(0, min(self.room.width - WIDTH, self.player.x + look - WIDTH / 2))
        self.cam_x += (target - self.cam_x) * min(1.0, dt * 4.0)
        self.cam_x = max(0, min(self.room.width - WIDTH, self.cam_x))

    def _snap_camera(self) -> None:
        self.cam_x = max(0, min(self.room.width - WIDTH, self.player.x + self.player.facing * 40 - WIDTH / 2))

    def _in_reach(self, rect: pygame.Rect) -> bool:
        p = self.player.rect
        return p.left - REACH < rect.right and p.right + REACH > rect.left

    def _visible(self, obj) -> bool:
        return obj.visible(self.app.state.flags, self.flashlight.lit, self.power)

    def _target(self):
        """Najbliższy obiekt lub drzwi w zasięgu: ("object"|"door", rzecz) albo None."""
        if self.hiding.active:
            return ("object", self.hiding.spot)
        candidates = [("object", o) for o in self.room.objects if self._visible(o) and self._in_reach(o.rect)]
        candidates += [("door", d) for d in self.room.doors if self._in_reach(d.rect)]
        if not candidates:
            return None
        return min(candidates, key=lambda c: abs(c[1].rect.centerx - self.player.x) + (6 if c[0] == "door" else 0))

    def _prompt(self, target) -> str:
        kind, thing = target
        verbs = self.content.texts["verbs"]
        if kind == "door":
            if thing.puzzle and f"solved:{thing.puzzle}" not in self.app.state.flags:
                return f"{verbs['code']}: {thing.label}"
            verb = verbs.get(thing.kind, verbs["door"])
            return f"{verb}: {thing.label}"
        if thing.type == "hide":
            return verbs["hide_out"] if self.hiding.active else f"{verbs['hide_in']}: {thing.label}"
        return f"{verbs.get(thing.type, verbs['examine'])}: {thing.label}"

    def _say(self, messages, speaker=None) -> None:
        if messages:
            self.dialogue.show(messages, speaker)

    def _sound(self, key: str | None) -> None:
        if not key:
            return
        s = self.content.sounds.get(key, {"name": key, "volume": 0.7})
        audio.play(s.get("name", key), s.get("volume", 0.7))

    # --- pokoje ------------------------------------------------------------------------------

    def _enter_room(self, first: bool = False) -> None:
        state = self.app.state
        state.room = self.room.id
        first_visit = f"visited:{self.room.id}" not in state.flags
        state.flags.add(f"visited:{self.room.id}")
        for obj in self.room.objects:
            obj.apply_variants(state.flags)
        self.entity.enter_room(self.room)
        self.unease.room_entered()
        self.room_t = 0.0
        self.mirror_hist.clear()
        self._snap_camera()
        self.hud.show_room(self.room.name, self.room.subtitle if first_visit else "")
        for name in AMBIENT_SOUNDS:
            audio.loop(name, 0.0, 1.2)
        audio.loop(self.room.sound, 0.55, 1.5)
        self._save_checkpoint()
        self.bus.emit("room_entered", room=self.room.id)

    def _save_checkpoint(self) -> None:
        """Punkt powrotu po złapaniu: wejście do pokoju i każdy znaleziony przedmiot."""
        self.app.checkpoint = (self.app.state.snapshot(), self.player.x)

    def _enter(self, door) -> None:
        self.room = self.rooms[door.to]
        self.player.x = self.room.spawns[door.spawn]
        self._enter_room()

    def _use_door(self, door) -> None:
        state, texts = self.app.state, self.content.texts
        if door.puzzle and f"solved:{door.puzzle}" not in state.flags:
            self.puzzle = make_puzzle(door.puzzle, self.content.puzzles[door.puzzle], state)
            return
        unlocked = f"unlocked:{self.room.id}:{door.to}"
        if door.requires and unlocked not in state.flags:
            if not has_item(state, door.requires):
                audio.play("door_locked", 0.8)
                self._say([door.locked_text or texts["door_locked"]])
                return
            if door.requires_flag and door.requires_flag not in state.flags:
                audio.play("door_locked", 0.8)
                self._say([door.flag_text or texts["door_locked"]])
                return
            state.flags.add(unlocked)
            audio.play("key_turn", 0.8)
            self._say([texts["door_unlocked"].format(name=self.content.items[door.requires]["name"])])
            return
        if door.requires_flag and door.requires_flag not in state.flags:
            audio.play("door_locked", 0.8)
            self._say([door.flag_text or texts["door_locked"]])
            return
        audio.play(door.sound, 0.75)
        self.open_door = door
        self.transition = {"phase": "out", "door": door}

    def _use_object(self, obj) -> None:
        state, texts = self.app.state, self.content.texts
        if obj.type == "fusebox":
            if f"solved:{obj.puzzle}" in state.flags:
                self._say([texts["fusebox_done"]])
                return
            order = self.content.puzzles[obj.puzzle]["order"]
            have = sum(1 for f in order if f in state.inventory)
            if have < len(order):
                self._say([texts["fusebox_missing"].format(n=have)])
                audio.play("metal_tap", 0.6)
                return
            self.puzzle = make_puzzle(obj.puzzle, self.content.puzzles[obj.puzzle], state)
            audio.play("drawer", 0.6)
            return
        if obj.type == "ending":
            if "taken:n10" not in state.flags and "examined:kasia" not in state.flags:
                state.flags.add("examined:kasia")
                self._say([texts["ending_locked"]])
                return
            self._start_ending()
            return
        if obj.type == "mirror":
            dark = not self.flashlight.lit
            if dark and self.scare.trigger("mirror", state.flags):  # raz na grę: Widmo tuż za tobą
                state.flags.add("unease:lustro")
                self._say([texts["mirror_dark"]])
                state.unease += 6
            elif dark and "unease:lustro" in state.flags:
                self._say([texts["mirror_dark"]])
                state.unease += 3
            else:
                self._say([texts["mirror_light"] if not dark else obj.text])
            return
        if obj.type == "hide":
            self._toggle_hide(obj)
            return
        outcome = interact(obj, state, self.bus, self.content)
        self._sound(outcome.sound)
        if obj.type == "radio":
            audio.play("radio_static_burst", 0.5)
        if outcome.messages:
            self._say(outcome.messages, outcome.speaker)
        if outcome.read_note:
            self.notebook.show(state, outcome.read_note)
        for o in self.room.objects:
            o.apply_variants(state.flags)

    def _toggle_hide(self, obj) -> None:
        state = self.app.state
        if self.hiding.active:
            self.hiding.exit(self.player, state)
            self.bus.emit("hide_ended", id=obj.id)
        else:
            if self.hiding.cooldown > 0:
                return
            self.hiding.enter(obj, self.player, state)
            self.bus.emit("hide_started", id=obj.id)
            if "tip:hide" not in state.flags:
                state.flags.add("tip:hide")
                self.captions.add(self.content.texts["hide_tip"], 4.5)

    # --- prąd i zakończenia --------------------------------------------------------------------

    def _power_on(self) -> None:
        state = self.app.state
        state.flags.update({"power_on", "power_restored"})
        self.power_t = POWER_SECONDS
        self.flash = 1.0
        audio.play("power_on", 1.0)
        self.captions.add(self.content.texts["power_on"], 5, (230, 220, 170))
        self.entity.mode = "none"

    def _overload(self) -> None:
        state = self.app.state
        state.flags.discard("power_on")
        state.flags.update({"door7_released", "overload"})
        state.unease += 12
        self.flash = 0.7
        audio.play("power_down", 1.0)
        self.flashlight.force_off(3.4)
        self.captions.add(self.content.texts["power_overload"], 6, (220, 160, 130))
        for o in self.room.objects:
            o.apply_variants(state.flags)
        if self.room.entity:
            self.entity.chase(self.player, dist=270)

    def _fuse_fail(self) -> None:
        self.flashlight.force_off(2.2)
        self.flash = 0.4
        self.scare.trigger("fuse", self.app.state.flags)  # w błysku przepięcia: jej twarz
        self.app.state.unease += 8
        self._say([self.content.puzzles["bezpieczniki"].get("fail", "")])
        if self.room.entity:
            self.entity.chase(self.player, dist=240)

    def _start_ending(self) -> None:
        state = self.app.state
        need = self.content.endings.get("threshold", 6)
        self.ending_kind = "good" if len(state.notes) >= need else "bad"
        self.ending_t = 0.0
        audio.play("ending_sting", 0.9)

    def _caught(self) -> None:
        state = self.app.state
        state.deaths += 1
        self.gameover = {"t": 0.0, "line": random.choice(self.content.texts["caught"]), "menu": None}
        self.hiding.spot = None
        if self.scare.trigger("caught"):
            self.gameover["t"] = -self.scare.cfg.get("dur", 1.0)  # najpierw twarz, potem ekran końca
        audio.play("caught", 1.0)
        for name in AMBIENT_SOUNDS:
            audio.loop(name, 0.0, 0.3)

    # --- pętla ------------------------------------------------------------------------------

    def on_escape(self) -> bool:
        if self.gameover or self.ending_t is not None:
            return False
        if self.puzzle:
            self.puzzle = None
            return False
        if self.notebook.open:
            self.notebook.close()
            return False
        if self.dialogue.active:
            self.dialogue.close()
            return False
        if self.paused:
            if self.show_controls:
                self.show_controls = False
            else:
                self.paused = None
            return False
        t = self.content.texts
        self.paused = Menu([("resume", t["pause_resume"]), ("controls", t["pause_controls"]),
                            ("fullscreen", t["pause_fullscreen"]), ("menu", t["pause_menu"]), ("quit", t["pause_quit"])])
        audio.play("ui_select", 0.5)
        return False

    def update(self, dt: float) -> None:
        inp = self.app.input
        state = self.app.state
        self.t += dt
        self.captions.update(dt)
        self.hud.update(dt)
        self.dialogue.update(dt)
        self.flash = max(0.0, self.flash - dt * 1.5)
        self.scare.update(dt)

        if self.gameover:
            self._update_gameover(dt, inp)
            return
        if self.scare.active:  # nakładka jumpscare'a: gra stoi
            return
        if self.ending_t is not None:
            self.ending_t += dt
            audio.loop("heartbeat", 0.0, 1.0)
            if self.ending_t > 2.2:
                from .ending_scene import EndingScene
                from .ending_film_scene import EndingFilmScene
                for name in AMBIENT_SOUNDS:
                    audio.loop(name, 0.0, 1.0)
                if self.ending_kind == "good":  # prawdziwe zakończenie: film końcowy
                    self.app.switch(EndingFilmScene)
                else:
                    self.app.switch(EndingScene, kind=self.ending_kind)
            return
        if self.paused:
            self._update_pause(inp)
            return

        state.play_time += dt
        self.room_t += dt
        if self.intro_t is not None:
            self.intro_t += dt
            if self.intro_t > 1.2 and "tip:wake" not in state.flags:
                state.flags.add("tip:wake")
                self.captions.add("Kasia?... Kasiu!", 3.5, (214, 210, 200))
            if self.intro_t > 5.0:
                self.captions.add("F: latarka   R: bateria   E: działaj   Tab: notatnik", 6, (160, 160, 150))
                self.intro_t = None

        # sekwencja prądu działa niezależnie od okienek
        if self.power_t > 0:
            self.power_t -= dt
            if self.power_t <= 0:
                self._overload()

        if self.puzzle:
            puzzle = self.puzzle
            if self.puzzle_close_t > 0:
                puzzle.update(inp, dt)
                self.puzzle_close_t -= dt
                if self.puzzle_close_t <= 0:
                    self.puzzle = None
                    if puzzle.result == "solved":
                        state.flags.add(f"solved:{puzzle.id}")
                        self._save_checkpoint()
                        if puzzle.data.get("type") == "fuses":
                            for f in puzzle.order:
                                if f in state.inventory:
                                    state.inventory.remove(f)
                            self._say([puzzle.success])
                            self._power_on()
                        else:
                            self._say([puzzle.success])
                    else:
                        self._fuse_fail()
                return
            puzzle.update(inp, dt)
            if puzzle.result:
                self.puzzle_close_t = 0.9 if puzzle.result == "solved" else 0.7
            return

        if self.transition:
            self._update_transition(dt)
            self._update_world(dt, moving_allowed=False)
            return

        if self.notebook.open:
            if inp.pressed("notebook") or inp.pressed("interact"):
                self.notebook.close()
            else:
                self.notebook.handle(inp, state)
            return
        if self.dialogue.active:
            if inp.pressed("interact") or inp.pressed("confirm"):
                self.dialogue.advance()
            self._update_world(dt, moving_allowed=False)
            return
        if inp.pressed("notebook"):
            self.notebook.show(state)
            return

        # latarka i bateria
        if inp.pressed("flashlight") and not self.hiding.active:
            if self.flashlight.toggle() == "flashlight_dead":
                self.captions.add(self.content.texts["flashlight_dead"], 3)
            if not state.flashlight_on and "tip:dark" not in state.flags:
                state.flags.add("tip:dark")
                self.captions.add(self.content.texts["first_dark_tip"], 5)
        if inp.pressed("battery"):
            if self.flashlight.swap_battery():
                self.captions.add(self.content.texts["battery_swapped"], 3)
            else:
                self.captions.add(self.content.texts["battery_none"], 2.5)

        self._update_world(dt, moving_allowed=True)
        if self.gameover:
            return

        target = self._target()
        if target != self.last_target:
            self.prompt_a = 0.0
            self.last_target = target
        if not target:
            return
        kind, thing = target
        wants_hide = inp.pressed("hide") and kind == "object" and thing.type == "hide"
        if inp.pressed("interact") or wants_hide:
            self._use_door(thing) if kind == "door" else self._use_object(thing)

    def _update_world(self, dt: float, moving_allowed: bool) -> None:
        inp = self.app.input
        state = self.app.state
        axis = inp.axis() if moving_allowed else 0
        self.player.update(dt, axis, self.room.width, inp.held("run"), self.bus)
        self.hiding.update(dt)
        self.flashlight.update(dt, hidden=self.hiding.active)
        self._update_camera(dt)
        self.prompt_a = min(1.0, self.prompt_a + dt * 6)
        self.mirror_hist.append((self.player.x, self.player.frame_index(state.flashlight_on), self.player.facing))
        self._update_breath(dt)

        if self.transition:
            return
        result = self.entity.update(dt, self.player, self.flashlight, self.power)
        if result == "caught":
            self._caught()
            return
        ctx = {
            "lit": self.flashlight.lit or self.power, "hidden": self.player.hidden,
            "entity_active": self.entity.mode != "none", "player": self.player,
            "stopped_time": self.player.stopped_time, "walked": self._walked, "cam_x": self.cam_x,
            "room_time": self.room_t,
        }
        self.unease.update(dt, ctx)
        if self.player.moving:
            self._walked = self.player.walk_time
        elif self.player.stopped_time > 0.1:
            self._walked = 0.0

        # strach -> serce, winieta
        target_fear = self.entity.proximity if self.entity.mode != "glimpse" else 0.35
        self.fear += (target_fear - self.fear) * min(1.0, dt * 3)
        audio.loop("heartbeat", min(1.0, self.fear * 1.3), 0.5)
        audio.loop("entity_breath", self.entity.proximity * (0.0 if self.flashlight.lit else 0.8), 0.4)
        radio = next((o for o in self.room.objects if o.type == "radio"), None)
        if radio:
            d = abs(radio.rect.centerx - self.player.x)
            audio.loop("radio_static", max(0.0, 1 - d / 320) * 0.35, 0.8)
        else:
            audio.loop("radio_static", 0.0, 0.6)

    _walked = 0.0

    def _update_breath(self, dt: float) -> None:
        """Para z ust: jest zimno, ogrzewanie nie działa od trzech dni."""
        for b in self.breath:
            b[0] += self.player.facing * 6 * dt + math.sin(b[2] * 5) * 3 * dt
            b[1] -= 5 * dt
            b[2] += dt
        self.breath = [b for b in self.breath if b[2] < 1.4]
        if self.player.hidden:
            return
        self.breath_t -= dt * (1.0 + self.fear * 2.5 + (0.8 if self.player.running else 0))
        if self.breath_t <= 0:
            self.breath_t = random.uniform(2.2, 3.0)
            fx = self.player.x + self.player.facing * 6
            for k in range(3):
                self.breath.append([fx + self.player.facing * k * 2, FLOOR_Y - 46 + random.uniform(-1, 1), -k * 0.08])

    def _update_transition(self, dt: float) -> None:
        tr = self.transition
        if tr["phase"] == "out":
            self.fade = min(1.0, self.fade + dt / FADE_OUT)
            if self.fade >= 1.0:
                self.open_door = None
                if tr["door"]:
                    self._enter(tr["door"])
                tr["phase"] = "in"
        else:
            self.fade = max(0.0, self.fade - dt / FADE_IN)
            if self.fade <= 0.0:
                self.transition = None

    def _update_pause(self, inp) -> None:
        if self.show_controls:
            if inp.pressed("confirm"):
                self.show_controls = False
            return
        choice = self.paused.update(inp)
        if choice == "resume":
            self.paused = None
        elif choice == "controls":
            self.show_controls = True
        elif choice == "fullscreen":
            pygame.display.toggle_fullscreen()
        elif choice == "menu":
            from .title_scene import TitleScene
            audio.stop_all()
            self.app.switch(TitleScene)
        elif choice == "quit":
            self.app.running = False

    def _update_gameover(self, dt: float, inp) -> None:
        go = self.gameover
        go["t"] += dt
        self.entity.reach = max(0.0, min(1.0, go["t"] / 0.6))
        audio.loop("heartbeat", 0.0, 0.2)
        audio.loop("entity_breath", 0.0, 0.2)
        if go["t"] > 2.4 and go["menu"] is None:
            t = self.content.texts
            go["menu"] = Menu([("retry", t["gameover_retry"]), ("menu", t["gameover_menu"])])
        if go["menu"]:
            choice = go["menu"].update(inp)
            if choice == "retry":
                self.app.switch(PlayScene, resume=True)
            elif choice == "menu":
                from .title_scene import TitleScene
                audio.stop_all()
                self.app.switch(TitleScene)

    # --- rysowanie --------------------------------------------------------------------------

    def draw(self, surface: pygame.Surface) -> None:
        if self.gameover and self.gameover["t"] > 0.75:
            self._draw_gameover(surface)
            return
        state = self.app.state
        cam = int(self.cam_x)
        world = self.world
        lit = self.flashlight.lit
        power = self.power
        darkness = 1.0 - min(1.0, self.flashlight.intensity * 1.4) if not power else 0.0
        if self.hiding.active:
            darkness = 1.0

        # 1. scena
        self.room.draw_background(world, cam)
        for obj in self.room.objects:
            if obj.type == "window" and obj.visible(state.flags, lit, power):
                self._draw_window_sky(world, obj, cam)
        self.room.draw_doors(world, cam, self.open_door)
        for obj in self.room.objects:
            self._draw_object(world, obj, cam, lit, power)
        if self.unease.peek:
            self._draw_peek(world, cam)
        self.player.draw(world, cam, state.flashlight_on)
        for bx, by, age in self.breath:
            if age < 0:
                continue
            a = max(0.0, 1 - age / 1.4)
            r = 1 + int(age * 3)
            puff = pygame.Surface((r * 2 + 1, r * 2 + 1), pygame.SRCALPHA)
            pygame.draw.circle(puff, (225, 230, 240, int(120 * a)), (r, r), r)
            world.blit(puff, (int(bx) - cam - r, int(by) - r))

        # 2. światło
        self._build_light(cam, power)
        self.lightmap.apply(world)

        # 3. rzeczy świecące same
        self._draw_motes(world, cam)
        self._draw_emissive(world, cam, darkness)
        self.entity.draw(world, cam, darkness)
        self.hiding.draw_overlay(world, cam, self.fear)

        # 4. efekty ekranu
        shake = self.fear * 0.6 + (1.0 if self.gameover else 0.0) + self.flash * 0.6
        ox, oy = postfx.shake_offset(self.t, shake)
        surface.fill((0, 0, 0))
        surface.blit(world, (ox, oy))
        if self.flash > 0:
            postfx.tint(surface, (255, 250, 230), int(200 * self.flash * self.flash))
        if self.fear > 0.05:
            pulse = 0.5 + 0.5 * math.sin(self.t * (4 + self.fear * 6))
            postfx.tint(surface, (60, 0, 0), int(40 * self.fear * pulse))
            postfx.glitch(surface, max(0.0, self.fear - 0.45) * 1.4)
        postfx.grain(surface, self.t, 0.55 + self.fear * 0.4)
        postfx.vignette(surface, 0.85 + self.fear * 0.15)

        # 5. interfejs
        busy = self.transition or self.dialogue.active or self.notebook.open or self.puzzle or self.paused \
            or self.gameover or self.ending_t is not None
        target = None if busy else self._target()
        if target:
            self._draw_prompt(surface, target, cam)
        if not self.hiding.active or True:
            self.hud.draw(surface, state, self.flashlight)
        self.captions.draw(surface, HEIGHT - 84 if self.dialogue.active else HEIGHT - 14)
        self.dialogue.draw(surface)
        self.notebook.draw(surface, state)
        if self.puzzle:
            self.puzzle.draw(surface)
        if self.paused:
            self._draw_pause(surface)

        if self.fade > 0:
            postfx.tint(surface, (0, 0, 0), int(255 * self.fade))
        if self.gameover:
            postfx.tint(surface, (0, 0, 0), int(255 * min(1.0, self.gameover["t"] / 0.75)))
        if self.ending_t is not None:
            postfx.tint(surface, (0, 0, 0), int(255 * min(1.0, self.ending_t / 2.0)))
        if self.scare.active:
            draw_jumpscare(surface, self.scare)

    def _build_light(self, cam: int, power: bool) -> None:
        lm = self.lightmap
        room = self.room
        flags = self.app.state.flags
        if power:
            flick = 1.0 if self.power_t > 1.2 else (0.4 + 0.6 * random.random())
            amb = tuple(int(c * flick) for c in room.power_ambient)
            lm.begin(amb)
            for lamp in room.lamps:
                glow = lighting.radial(lamp["r"], (120, 104, 70))
                lm.add(glow, (lamp["x"] - lamp["r"] - cam, lamp["y"] - lamp["r"] // 2), flick)
        else:
            lm.begin(room.ambient)
        # księżyc przez okna
        for obj in room.objects:
            if obj.type != "window":
                continue
            r = obj.rect
            if r.right < cam - 120 or r.left > cam + WIDTH + 40:
                continue
            h = FLOOR_Y - r.top + 30
            lm.add(lighting.shaft(r.width - 6, h, 70, (58, 70, 98)), (r.left + 3 - cam, r.top + 2))
            lm.add(lighting.radial(30, (40, 50, 74)), (r.centerx - 30 - cam, r.centery - 30))
        # gracz widzi własny zarys
        if not self.player.hidden:
            px = int(self.player.x) - cam
            lm.add(lighting.radial(56, (30, 29, 38)), (px - 56, FLOOR_Y - 32 - 56))
        # latarka
        fl = self.flashlight
        if fl.intensity > 0.02 and not self.player.hidden:
            level = round(min(1.0, fl.intensity) * 12) / 12
            hx, hy = self.player.hand
            hx -= cam
            if level > 0:
                lm.add(lighting.radial(20, (150, 140, 120)), (hx - 20, hy - 20), level)
                c = lighting.cone(level=level)
                if self.player.facing > 0:
                    lm.add(c, (hx, hy - c.get_height() // 2))
                else:
                    cl = lighting.cone_left(level=level)
                    lm.add(cl, (hx - cl.get_width(), hy - cl.get_height() // 2))
        # radio i diody
        for obj in room.objects:
            if obj.type == "radio":
                lm.add(lighting.radial(16, (60, 40, 20)), (obj.rect.centerx - 16 - cam, obj.rect.centery - 16))
        for door in room.doors:
            if door.puzzle or door.sprite == "prop_door7":
                lm.add(lighting.radial(10, (50, 16, 12)), (door.rect.right - 10 - cam + (14 if door.puzzle else -6), FLOOR_Y - 50))
        if "power_on" in flags and not room.lamps:
            pass

    def _draw_window_sky(self, surf: pygame.Surface, obj, cam: int) -> None:
        r = obj.rect.move(-cam, 0)
        inner = r.inflate(-6, -6)
        if inner.right < 0 or inner.left > WIDTH:
            return
        sky = assets.image("sky_night", (64, 64), (20, 26, 44))
        surf.blit(pygame.transform.scale(sky, inner.size), inner.topleft)
        prev = surf.get_clip()
        surf.set_clip(inner)
        # dachy bloków naprzeciwko z jednym światłem
        pygame.draw.rect(surf, (14, 16, 24), (inner.x, inner.bottom - inner.height // 3, inner.width, inner.height))
        for i in range(18):
            seed = i * 7919 + obj.x
            sx = (seed * 13 + self.t * (4 + i % 3) + math.sin(self.t * 0.9 + i) * 3) % inner.width
            sy = (seed * 7 + self.t * (10 + (i % 5) * 4)) % inner.height
            c = 210 if i % 3 else 160
            surf.set_at((int(inner.x + sx), int(inner.y + sy)), (c, c, c + 15))
        surf.set_clip(prev)

    def _draw_object(self, surf: pygame.Surface, obj, cam: int, lit: bool, power: bool) -> None:
        flags = self.app.state.flags
        r = obj.rect
        if r.right < cam - 10 or r.left > cam + WIDTH + 10:
            return
        if not obj.visible(flags, lit, power):
            return
        x, y = r.x - cam, r.y
        if obj.type == "graffiti":
            g = self.content.graffiti[obj.graffiti]
            if g.get("phosphor"):
                return  # rysowany w przebiegu emisyjnym
            img = painted(g["ru"], tuple(g["color"]), g.get("size", 10))
            surf.blit(img, (r.centerx - img.get_width() // 2 - cam, y + 2))
            return
        if obj.type == "mirror":
            self._draw_mirror(surf, obj, cam, lit)
            return
        if obj.sprite == "":
            return
        frames = assets.frames(obj.sprite, obj.size, obj.frames, obj.color, obj.label)
        frame = obj.frame(flags, self.hiding.spot.id if self.hiding.spot else None)
        sprite = frames[min(frame, len(frames) - 1)]
        if obj.type == "hide" and self.entity.mode == "linger" and self.hiding.spot is obj:
            x += random.choice((-1, 0, 0, 1))
        surf.blit(sprite, (x, y))

    def _draw_mirror(self, surf: pygame.Surface, obj, cam: int, lit: bool, emissive: bool = False) -> None:
        """Lustro: odbicie gracza (z opóźnieniem). Po ciemku, po zdarzeniu 'lustro', za odbiciem ktoś stoi.

        Przebieg zwykły (przed światłem) rysuje ramę i zwykłe odbicie; przebieg emisyjny (po świetle) rysuje
        to, co widać w lustrze w ciemności: blade odbicie spóźniające się o sekundę i postać za plecami.
        """
        r = obj.rect
        frames = assets.frames(obj.sprite, obj.size, obj.frames, obj.color, obj.label)
        if not emissive:
            surf.blit(frames[0], (r.x - cam, r.y))
        glass = pygame.Rect(r.x + 4 - cam, r.y + 4, r.width - 8, r.height - 10)
        if not self.mirror_hist or self.player.hidden:
            return
        haunted = "unease:lustro" in self.app.state.flags and not lit
        if emissive and not haunted:
            return
        lag = 60 if haunted else 4
        idx = max(0, len(self.mirror_hist) - 1 - lag)
        hx, hframe, hface = self.mirror_hist[idx]
        if abs(hx - r.centerx) > 70:
            return
        frames_p = assets.frames("player", PLAYER_CELL, 11, (170, 60, 60), "ja")
        img = frames_p[hframe].copy()
        if hface > 0:
            img = pygame.transform.flip(img, True, False)
        prev = surf.get_clip()
        surf.set_clip(glass)
        rx = int(r.centerx + (hx - r.centerx) * 0.5) - PLAYER_CELL[0] // 2 - cam
        if not emissive:
            img.fill((150, 160, 175), special_flags=pygame.BLEND_RGB_MULT)
            surf.blit(img, (rx, glass.y + 2))
        else:
            glow = pygame.Surface(glass.size, pygame.SRCALPHA)
            glow.fill((60, 80, 96, 70))
            surf.blit(glow, glass.topleft)
            img.fill((110, 120, 140), special_flags=pygame.BLEND_RGB_MULT)
            img.set_alpha(150)
            surf.blit(img, (rx, glass.y + 2))
            ent = assets.frames("entity", (40, 64), 13, (215, 220, 230), "?")[int(self.t * 2) % 4].copy()
            ent.set_alpha(int(170 + 60 * math.sin(self.t * 3)))
            surf.blit(ent, (rx - 14 * hface - 4, glass.y - 6))
        surf.set_clip(prev)

    def _draw_peek(self, surf: pygame.Surface, cam: int) -> None:
        x, _ = self.unease.peek
        ent = assets.frames("entity", (40, 64), 13, (215, 220, 230), "?")[0].copy()
        ent.fill((70, 70, 76), special_flags=pygame.BLEND_RGB_MULT)
        if self.player.facing < 0:
            ent = pygame.transform.flip(ent, True, False)
        surf.blit(ent, (int(x) - 20 - cam, FLOOR_Y - 64))

    def _draw_emissive(self, surf: pygame.Surface, cam: int, darkness: float) -> None:
        state = self.app.state
        flags = state.flags
        for obj in self.room.objects:
            r = obj.rect
            if r.right < cam - 20 or r.left > cam + WIDTH + 20:
                continue
            if obj.type == "graffiti":
                g = self.content.graffiti[obj.graffiti]
                vis = obj.visible(flags, self.flashlight.lit, self.power)
                if g.get("phosphor") and obj.present(flags):
                    a = max(0.0, darkness - 0.15) / 0.85
                    if a > 0.02:
                        glow = 0.75 + 0.25 * math.sin(self.t * 1.3)
                        img = painted(g["ru"], tuple(g["color"]), 10).copy()
                        img.set_alpha(int(255 * a * glow))
                        surf.blit(img, (r.centerx - img.get_width() // 2 - cam, r.y + 2))
                        self._draw_fuse_dots(surf, r, cam, a * glow)
                if vis and f"seen:{obj.graffiti}" in flags:
                    tr = assets.text(g["pl"], (214, 196, 120), 10).copy()
                    tr.set_alpha(150 if not g.get("phosphor") else int(150 * max(0.2, darkness)))
                    surf.blit(tr, (r.centerx - tr.get_width() // 2 - cam, r.y + (30 if g.get("size", 10) > 10 else 18)))
            elif obj.type in ("pickup", "note") and obj.visible(flags, self.flashlight.lit, self.power):
                # delikatny błysk, żeby przedmioty dało się znaleźć po ciemku
                phase = (self.t * 0.8 + (obj.x % 97) / 97) % 1.0
                if phase < 0.12:
                    a = math.sin(phase / 0.12 * math.pi)
                    cx, cy = r.centerx - cam, r.top + 3
                    col = (int(200 * a) + 30, int(190 * a) + 30, int(150 * a) + 30)
                    pygame.draw.line(surf, col, (cx - 2, cy), (cx + 2, cy))
                    pygame.draw.line(surf, col, (cx, cy - 2), (cx, cy + 2))
            elif obj.type == "mirror":
                self._draw_mirror(surf, obj, cam, self.flashlight.lit, emissive=True)
            elif obj.type == "radio":
                on = int(self.t * 1.7) % 2 == 0
                surf.set_at((r.right - 4 - cam, r.top + 4), (230, 80, 40) if on else (120, 40, 20))
        for door in self.room.doors:
            if door.puzzle:
                ok = f"solved:{door.puzzle}" in flags
                col = (60, 220, 90) if ok else ((220, 50, 40) if int(self.t * 2) % 2 else (110, 30, 24))
                surf.set_at((door.x + 32 + 4 + 18 - cam, FLOOR_Y - 46), col)
                surf.set_at((door.x + 32 + 4 + 19 - cam, FLOOR_Y - 46), col)
            if door.sprite == "prop_door7" and self.room.id == "piwnica":
                ok = "door7_released" in flags
                col = (60, 220, 90) if ok else (220, 40, 30)
                pygame.draw.rect(surf, col, (door.x + 24 - cam, FLOOR_Y - 40, 2, 2))

    def _draw_motes(self, surf: pygame.Surface, cam: int) -> None:
        fl = self.flashlight
        if fl.intensity < 0.1 or self.player.hidden:
            return
        hx, hy = self.player.hand
        face = self.player.facing
        for m in self.motes:
            m[2] += 0.004
            wx = (m[0] + math.sin(self.t * 0.3 + m[2]) * 8) % self.room.width
            wy = m[1] + math.sin(self.t * 0.5 + m[2] * 3) * 6
            dx = (wx - hx) * face
            if dx < 12 or dx > 200:
                continue
            if abs(wy - hy) > dx * 0.30:
                continue
            k = (1 - dx / 200) * fl.intensity * (0.5 + 0.5 * math.sin(self.t * 2 + m[2] * 7))
            if k > 0.08:
                v = int(120 + 120 * k)
                surf.set_at((int(wx) - cam, int(wy)), (v, v - 6, v - 20))

    def _draw_fuse_dots(self, surf, r, cam, a):
        order = self.content.puzzles.get("bezpieczniki", {}).get("order", [])
        colors = {"fuse_a": (230, 70, 60), "fuse_b": (70, 120, 240), "fuse_c": (240, 210, 70)}
        for i, f in enumerate(order):
            c = colors.get(f, (200, 200, 200))
            col = tuple(int(v * a) for v in c)
            cx = r.centerx - 30 + i * 30 - cam
            pygame.draw.circle(surf, col, (cx, r.y - 8), 3)
            num = assets.text(str(i + 1), tuple(int(v * a) for v in (150, 255, 170)), 10, None)
            surf.blit(num, (cx - num.get_width() // 2, r.y - 22))

    def _draw_prompt(self, surface: pygame.Surface, target, cam: int) -> None:
        label = self._prompt(target)
        rect = target[1].rect
        key = "Q" if (target[0] == "object" and target[1].type == "hide" and self.hiding.active) else "E"
        txt = assets.text(label, (232, 228, 214), 10)
        cap = assets.image("prompt_e", (12, 12), (220, 210, 180), key) if key == "E" else None
        w = txt.get_width() + 16
        x = rect.centerx - cam - w // 2
        x = max(4, min(WIDTH - w - 4, x))
        y = FLOOR_Y + 7  # na pasie podłogi: nie zasłania scenerii ani postaci
        back = pygame.Surface((w + 4, 14), pygame.SRCALPHA)
        back.fill((0, 0, 0, int(150 * self.prompt_a)))
        surface.blit(back, (x - 2, y - 1))
        if cap:
            surface.blit(cap, (x, y))
            if not assets.exists("prompt_e"):
                k = assets.text("E", (20, 20, 20), 10, None)
                surface.blit(k, (x + 3, y - 1))
        else:
            k = assets.text("[Q]", (220, 210, 180), 10)
            surface.blit(k, (x - 6, y - 1))
        txt = txt.copy()
        txt.set_alpha(int(255 * self.prompt_a))
        surface.blit(txt, (x + 15, y - 1))

    def _draw_pause(self, surface: pygame.Surface) -> None:
        postfx.tint(surface, (0, 0, 0), 180)
        t = self.content.texts
        title = assets.text(t["pause_title"], (226, 220, 204), 20)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 54))
        if self.show_controls:
            draw_controls(surface, t, 86)
            return
        self.paused.draw(surface, WIDTH // 2, 100)
        st = self.app.state
        info = f"Notatki {len(st.notes)}/{len(self.content.notes)}   czas {int(st.play_time // 60)}:{int(st.play_time % 60):02d}"
        it = assets.text(info, (120, 118, 110), 10)
        surface.blit(it, (WIDTH // 2 - it.get_width() // 2, HEIGHT - 24))

    def _draw_gameover(self, surface: pygame.Surface) -> None:
        go = self.gameover
        surface.fill((0, 0, 0))
        t = go["t"] - 0.75
        a = max(0.0, min(1.0, (t - 0.4) / 1.0))
        line = assets.text(go["line"], (200, 190, 180), 20).copy()
        line.set_alpha(int(255 * a))
        surface.blit(line, (WIDTH // 2 - line.get_width() // 2, 96))
        if random.random() < 0.08:
            postfx.glitch(surface, 0.5)
        if go["menu"]:
            go["menu"].draw(surface, WIDTH // 2, 150)
        postfx.grain(surface, self.t, 0.8)
        postfx.vignette(surface)


def draw_controls(surface: pygame.Surface, texts: dict, y: int) -> None:
    for key, what in texts["controls_list"]:
        k = assets.text(key, (222, 214, 190), 10)
        w = assets.text(what, (150, 146, 138), 10)
        surface.blit(k, (WIDTH // 2 - 8 - k.get_width(), y))
        surface.blit(w, (WIDTH // 2 + 8, y))
        y += 13
    back = assets.text("Enter / Esc: wróć", (110, 108, 100), 10)
    surface.blit(back, (WIDTH // 2 - back.get_width() // 2, y + 8))
