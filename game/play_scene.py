"""Główna scena rozgrywki. Plik współdzielony A i B: zmiany w nim zgłaszajcie na czacie, żeby uniknąć konfliktów."""
import pygame

from .engine import assets
from .engine.config import HEIGHT, START_ROOM, START_SPAWN, WIDTH
from .engine.scene import Scene
from .mechanics.player import Player
from .mechanics.puzzles import CodePuzzle
from .ui.dialogue_box import DialogueBox
from .ui.hud import draw_hud
from .ui.notebook import Notebook
from .world.interactions import has_item, interact
from .world.loader import load_content, load_rooms

FADE_TIME = 0.25
REACH = 12  # o ile pikseli poza obiekt można stać, żeby go użyć


class PlayScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.content = load_content()
        self.rooms = load_rooms(self.content)
        self.room = self.rooms[START_ROOM]
        self.app.state.room = self.room.id
        self.player = Player(self.room.spawns[START_SPAWN])
        self.dialogue = DialogueBox()
        self.notebook = Notebook(self.content)
        self.puzzle = None
        self.hiding_in = None  # id kryjówki, w której siedzi gracz
        self.cam_x = 0
        self.fade = 0.0
        self.transition = None  # {"phase": "out"|"in", "door": Door}
        self._update_camera()

    # --- pomocnicze -------------------------------------------------------------------------

    def _update_camera(self) -> None:
        self.cam_x = int(max(0, min(self.room.width - WIDTH, self.player.x - WIDTH / 2)))

    def _in_reach(self, rect: pygame.Rect) -> bool:
        p = self.player.rect
        return p.left - REACH < rect.right and p.right + REACH > rect.left

    def _target(self):
        """Najbliższy obiekt lub drzwi w zasięgu: ("object"|"door", rzecz) albo None."""
        flags = self.app.state.flags
        if self.hiding_in:
            obj = next(o for o in self.room.objects if o.id == self.hiding_in)
            return ("object", obj)
        candidates = [("object", o) for o in self.room.objects if o.visible(flags) and self._in_reach(o.rect)]
        candidates += [("door", d) for d in self.room.doors if self._in_reach(d.rect)]
        if not candidates:
            return None
        return min(candidates, key=lambda c: abs(c[1].rect.centerx - self.player.x))

    def _prompt(self, target) -> str:
        kind, thing = target
        verbs = self.content.texts["verbs"]
        if kind == "door":
            return f"[E] {verbs['door']}: {thing.label}"
        if thing.type == "hide":
            verb = verbs["hide_out"] if self.hiding_in else verbs["hide_in"]
            return f"[E] {verb}: {thing.label}" if not self.hiding_in else f"[E] {verb}"
        return f"[E] {verbs[thing.type]}: {thing.label}"

    def _enter(self, door) -> None:
        self.room = self.rooms[door.to]
        self.app.state.room = self.room.id
        self.player.x = self.room.spawns[door.spawn]
        self._update_camera()
        self.app.bus.emit("room_entered", room=self.room.id)

    def _use_door(self, door) -> None:
        state, texts = self.app.state, self.content.texts
        unlocked = f"unlocked:{self.room.id}:{door.to}"
        if door.requires and unlocked not in state.flags:
            if has_item(state, door.requires):
                state.flags.add(unlocked)
                name = self.content.items[door.requires]["name"]
                self.dialogue.show([texts["door_unlocked"].format(name=name)])
            else:
                self.dialogue.show([door.locked_text or texts["door_locked"]])
            return
        self.transition = {"phase": "out", "door": door}

    def _use_object(self, obj) -> None:
        if obj.id in self.content.puzzles and f"solved:{obj.id}" not in self.app.state.flags:
            self.puzzle = CodePuzzle(obj.id, self.content.puzzles[obj.id])
            return
        outcome = interact(obj, self.app.state, self.app.bus, self.content)
        if outcome.toggle_hide:
            self._toggle_hide(obj)
        if outcome.messages:
            self.dialogue.show(outcome.messages)
        if outcome.read_note:
            self.notebook.show(self.app.state, outcome.read_note)

    def _toggle_hide(self, obj) -> None:
        if self.hiding_in:
            self.hiding_in = None
            self.player.hidden = False
            self.app.bus.emit("hide_ended", id=obj.id)
        else:
            self.hiding_in = obj.id
            self.player.hidden = True
            self.player.x = obj.rect.centerx
            self.app.bus.emit("hide_started", id=obj.id)

    # --- pętla ------------------------------------------------------------------------------

    def on_escape(self) -> bool:
        if self.puzzle:
            self.puzzle = None
            return False
        if self.notebook.open:
            self.notebook.close()
            return False
        if self.dialogue.active:
            self.dialogue.close()
            return False
        return True

    def update(self, dt: float) -> None:
        inp = self.app.input
        if self.puzzle:
            puzzle = self.puzzle
            puzzle.update(inp)
            if puzzle.solved:
                self.app.state.flags.add(f"solved:{puzzle.id}")
                self.puzzle = None
                obj = next(o for o in self.room.objects if o.id == puzzle.id)
                outcome = interact(obj, self.app.state, self.app.bus, self.content)
                self.dialogue.show([puzzle.success, *outcome.messages])
            return
        if self.transition:
            if self.transition["phase"] == "out":
                self.fade = min(1.0, self.fade + dt / FADE_TIME)
                if self.fade >= 1.0:
                    self._enter(self.transition["door"])
                    self.transition["phase"] = "in"
            else:
                self.fade = max(0.0, self.fade - dt / FADE_TIME)
                if self.fade <= 0.0:
                    self.transition = None
            return

        if self.notebook.open:
            if inp.pressed("notebook") or inp.pressed("interact"):
                self.notebook.close()
            else:
                self.notebook.handle(inp, self.app.state)
            return
        if self.dialogue.active:
            if inp.pressed("interact"):
                self.dialogue.advance()
            return
        if inp.pressed("notebook"):
            self.notebook.show(self.app.state)
            return

        self.player.update(dt, inp.axis(), self.room.width)
        self._update_camera()
        target = self._target()
        if not target:
            return
        kind, thing = target
        wants_hide = inp.pressed("hide") and kind == "object" and thing.type == "hide"
        if inp.pressed("interact") or wants_hide:
            self._use_door(thing) if kind == "door" else self._use_object(thing)

    def draw(self, surface: pygame.Surface) -> None:
        state = self.app.state
        self.room.draw_background(surface, self.cam_x)
        self.room.draw_doors(surface, self.cam_x)
        self.room.draw_objects(surface, self.cam_x, state.flags, self.hiding_in)
        self.player.draw(surface, self.cam_x)

        busy = self.transition or self.dialogue.active or self.notebook.open or self.puzzle
        target = None if busy else self._target()
        if target:
            label = assets.text(self._prompt(target), size=10)
            rect = target[1].rect
            surface.blit(label, (rect.centerx - self.cam_x - label.get_width() // 2, rect.y - 14))

        draw_hud(surface, state, self.content, self.room.name)
        self.dialogue.draw(surface)
        self.notebook.draw(surface, state)
        if self.puzzle:
            self.puzzle.draw(surface)

        if self.fade > 0:
            veil = pygame.Surface((WIDTH, HEIGHT))
            veil.set_alpha(int(255 * self.fade))
            surface.blit(veil, (0, 0))
