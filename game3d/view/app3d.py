"""Aplikacja 3D: okno Ursina, ekran tytułowy, wstęp, gra, zakończenie. Dźwięk przez pygame.mixer
(ten sam moduł co w wersji 2D), więc dźwięk Panda3D jest wyłączony."""
import math
import random
import sys

from panda3d.core import loadPrcFileData

loadPrcFileData("", "audio-library-name null")
loadPrcFileData("", "sync-video 1")

from ursina import (Entity, Texture, Ursina, Vec3, application, camera, color, destroy, mouse,  # noqa: E402
                    window)

from game.engine import audio  # noqa: E402
from game.engine.config import ASSETS_DIR  # noqa: E402
from game.engine.state import GameState  # noqa: E402

from .. import config as C  # noqa: E402
from ..input3d import Input3D  # noqa: E402
from ..session import AMBIENT_SOUNDS, Session, wrap  # noqa: E402
from . import props as P  # noqa: E402
from . import textures as T  # noqa: E402
from .hud import Hud, X, Y, rect, rgb, text  # noqa: E402
from .scene3d import RoomView  # noqa: E402
from .shaders import post_shader  # noqa: E402


class Screen:
    def __init__(self, game):
        self.game = game

    def update(self, dt):
        pass

    def key(self, key):
        pass

    def exit(self):
        pass


class TitleScreen(Screen):
    """Klatka schodowa w ciemności, latarka błądzi po ścianach, menu po lewej."""

    def __init__(self, game):
        super().__init__(game)
        mouse.locked = False
        mouse.visible = False
        st = GameState(room="klatka")
        self.session = Session(st)
        self.session.player.x, self.session.player.z = 1.6, 2.0
        self.session.player.yaw = 95
        self.session.card = None
        self.session.captions.items.clear()
        game.view.update(self.session, 0.0)
        self.ui = Entity(parent=camera.ui)
        texts = game.content.texts
        rect(self.ui, -40, 150, 560, 140, (0, 0, 0), 150)
        self.title = text(self.ui, "CZY NA PEWNO", 240, 34, 22, (214, 206, 190))
        self.title2 = text(self.ui, "JESTEM TU SAM?", 240, 60, 26, (226, 60, 50))
        self.sub = text(self.ui, texts.get("tagline", ""), 240, 84, 10, (150, 146, 136))
        self.items = [("new", texts["menu_new"]), ("controls", texts["menu_controls"]), ("quit", texts["menu_quit"])]
        self.labels = [text(self.ui, label, 240, 190 + i * 18, 12, (200, 196, 180)) for i, (_, label) in enumerate(self.items)]
        self.hint = text(self.ui, texts["menu_hint"] + "   ·   wersja 3D", 240, 254, 8, (120, 116, 108))
        self.controls = None
        self.index = 0
        self.t = 0.0
        audio.loop("ambient_title", 0.6, 2.0)

    def update(self, dt):
        self.t += dt
        s = self.session
        p = s.player
        p.yaw = 95 + math.sin(self.t * 0.23) * 22
        p.pitch = math.sin(self.t * 0.17) * 6 - 2
        s.flashlight.update(dt)
        s.flashlight.struggle = 0.25 + 0.25 * math.sin(self.t * 0.7)
        audio.update(dt)
        self.game.view.update(s, dt)
        flick = 0.85 + 0.15 * math.sin(self.t * 9) * math.sin(self.t * 2.3)
        self.title2.color = rgb((226 * flick, 60, 50))
        for i, t in enumerate(self.labels):
            on = i == self.index
            t.color = rgb((255, 240, 200) if on else (140, 136, 126))
            t.text = f"» {self.items[i][1]} «" if on else self.items[i][1]
        self.game.post(fade=max(0.0, 1.0 - self.t / 1.5), fear=0.15)

    def key(self, key):
        if self.controls:
            if key in ("enter", "escape", "space", "e"):
                destroy(self.controls)
                self.controls = None
            return
        if key in ("w", "arrow_up"):
            self.index = (self.index - 1) % len(self.items)
            audio.play("ui_move", 0.4)
        elif key in ("s", "arrow_down"):
            self.index = (self.index + 1) % len(self.items)
            audio.play("ui_move", 0.4)
        elif key in ("enter", "space", "e"):
            audio.play("ui_select", 0.6)
            choice = self.items[self.index][0]
            if choice == "new":
                self.game.switch(IntroScreen)
            elif choice == "controls":
                from .hud import CONTROLS_3D
                self.controls = Entity(parent=camera.ui, z=-0.2)
                rect(self.controls, -40, -20, 560, 320, (0, 0, 0), 220)
                text(self.controls, "Sterowanie", 240, 46, 14, (232, 226, 206))
                for i, (k, v) in enumerate(CONTROLS_3D):
                    text(self.controls, k, 230, 72 + i * 14, 10, (230, 210, 170), origin=(0.5, 0))
                    text(self.controls, v, 250, 72 + i * 14, 10, (190, 186, 172), origin=(-0.5, 0))
            elif choice == "quit":
                application.quit()
        elif key == "escape":
            application.quit()

    def exit(self):
        destroy(self.ui)
        if self.controls:
            destroy(self.controls)
        audio.loop("ambient_title", 0.0, 1.0)


class IntroScreen(Screen):
    def __init__(self, game):
        super().__init__(game)
        self.lines = game.content.texts["intro"]
        self.ui = Entity(parent=camera.ui, z=-0.3)
        rect(self.ui, -40, -20, 560, 320, (0, 0, 0), 255)
        self.texts = [text(self.ui, "", 240, 80 + i * 22, 12, (210, 204, 190)) for i in range(len(self.lines))]
        self.skip = text(self.ui, "Enter: dalej", 240, 250, 8, (110, 106, 98))
        self.t = 0.0
        audio.loop("ambient_wind", 0.5, 2.0)

    def update(self, dt):
        self.t += dt
        audio.update(dt)
        per = 2.4
        for i, (t, line) in enumerate(zip(self.texts, self.lines)):
            lt = self.t - i * per
            if lt <= 0:
                t.text = ""
                continue
            t.text = line[:int(lt * 30)]
            t.color = rgb((210, 204, 190), 255 * min(1.0, lt / 0.5))
        if self.t > len(self.lines) * per + 2.5:
            self.game.switch(GameScreen)

    def key(self, key):
        if key in ("enter", "space", "e", "escape"):
            self.game.switch(GameScreen)

    def exit(self):
        destroy(self.ui)
        audio.loop("ambient_wind", 0.0, 1.5)


class GameScreen(Screen):
    def __init__(self, game, checkpoint=None, state=None):
        super().__init__(game)
        self.inp = game.inp
        self.session = Session(state, checkpoint=checkpoint)
        self.hud = Hud(game.content)
        mouse.locked = True
        mouse.visible = False
        self.view = game.view
        self.view.version = -1

    def update(self, dt):
        s = self.session
        self.inp.begin_frame()
        if mouse.locked and not s.blocking_ui:
            v = mouse.velocity
            self.inp.mouse_move(v[0] * window.size[1], -v[1] * window.size[1])
        dt = min(dt, 1 / 20)
        s.update(dt, self.inp)
        self.view.update(s, dt)
        self.hud.update(s, dt)
        go = s.gameover
        red = min(1.0, go["t"] / 0.5) * 0.85 if go else 0.0
        self.game.post(fade=max(s.fade, s.ending_t / 2.2 if s.ending_t else 0.0), flash=s.flash,
                       fear=min(1.0, s.fear * 1.2), red=red, vignette=0.6 if s.hide else s.fear * 0.5,
                       glitch=s.entity.proximity if not s.flashlight.lit else 0.0)
        req = s.request
        if req:
            s.request = None
            kind = req[0]
            if kind == "ending":
                self.game.switch(EndingScreen, kind=req[1], state=s.state)
            elif kind == "retry":
                self.game.switch(GameScreen, checkpoint=s.checkpoint, state=s.state)
            elif kind == "menu":
                audio.stop_all()
                self.game.switch(TitleScreen)
            elif kind == "quit":
                application.quit()
            elif kind == "fullscreen":
                window.fullscreen = not window.fullscreen

    def key(self, key):
        self.inp.key_down(key)

    def key_up(self, key):
        self.inp.key_up(key)

    def exit(self):
        self.hud.destroy()
        self.inp.release_all()
        for name in AMBIENT_SOUNDS:
            audio.loop(name, 0.0, 0.8)


class EndingScreen(Screen):
    CPS = 34

    def __init__(self, game, kind="bad", state=None):
        super().__init__(game)
        mouse.locked = False
        self.kind = kind
        self.state = state or GameState()
        content = game.content
        self.data = content.endings[kind]
        self.pages = list(self.data["pages"])
        self.page = 0
        self.t = 0.0
        self.phase = "pages"
        self.ui = Entity(parent=camera.ui, z=-0.3)
        rect(self.ui, -40, -20, 560, 320, (0, 0, 0), 255)
        img_path = ASSETS_DIR / "images" / f"ending_{kind}.png"
        if img_path.exists():
            from PIL import Image
            tex = Texture(Image.open(img_path).convert("RGBA"))
            tex.filtering = None
            self.img = rect(self.ui, 90, 18, 300, 169, (255, 255, 255), 255, tex, z=-0.01)
        else:
            self.img = rect(self.ui, 90, 18, 300, 169, (20, 20, 30), 255, z=-0.01)
        self.title = text(self.ui, self.data["title"], 240, 200, 12, (230, 200, 160), z=-0.02)
        self.lines = [text(self.ui, "", 240, 220 + i * 12, 10, (214, 208, 194), z=-0.02) for i in range(3)]
        self.hint = text(self.ui, "Enter: dalej", 240, 260, 8, (110, 106, 98), z=-0.02)
        audio.loop("heartbeat", 0.0, 0.5)
        audio.loop("entity_breath", 0.0, 0.5)
        audio.loop("ending_good" if kind == "good" else "ending_bad", 0.75, 3.0)

    def update(self, dt):
        self.t += dt
        audio.update(dt)
        self.game.post(fade=max(0.0, 1.0 - self.t / 1.0) if self.phase == "pages" and self.page == 0 else 0.0)
        if self.phase == "pages":
            page = self.pages[self.page]
            n = int(self.t * self.CPS)
            ls = wrap(page, 70)
            for i, t in enumerate(self.lines):
                if i < len(ls):
                    t.text = ls[i][:max(0, n)]
                    n -= len(ls[i])
                else:
                    t.text = ""
            if self.t * self.CPS > len(page) + self.CPS * 5:
                self._next()
        elif self.phase == "stats":
            pass
        elif self.phase == "credits":
            pass

    def _next(self):
        self.page += 1
        self.t = 0.0
        if self.page >= len(self.pages):
            self._stats()

    def _stats(self):
        self.phase = "stats"
        for c in list(self.ui.children):
            destroy(c)
        rect(self.ui, -40, -20, 560, 320, (0, 0, 0), 255)
        st = self.state
        c = self.game.content
        text(self.ui, self.data["title"], 240, 50, 14, (230, 200, 160), z=-0.02)
        mins = int(st.play_time // 60)
        secs = int(st.play_time % 60)
        rows = [("Notatki", f"{len(st.notes)}/{len(c.notes)}"), ("Czas", f"{mins}:{secs:02d}"),
                ("Bateria", f"{int(st.battery)}%"), ("Złapana/y", str(st.deaths))]
        for i, (k, v) in enumerate(rows):
            text(self.ui, k, 230, 90 + i * 16, 10, (180, 176, 160), origin=(0.5, 0), z=-0.02)
            text(self.ui, v, 250, 90 + i * 16, 10, (230, 226, 206), origin=(-0.5, 0), z=-0.02)
        if self.kind == "bad":
            need = c.endings.get("threshold", 6)
            hint = c.endings.get("hint_bad", "").format(n=len(st.notes), total=len(c.notes), need=need)
            text(self.ui, hint, 240, 170, 9, (200, 140, 120), z=-0.02)
        for i, line in enumerate(c.texts.get("credits", [])[:4]):
            text(self.ui, line, 240, 200 + i * 12, 9, (140, 136, 126), z=-0.02)
        text(self.ui, "Enter: menu", 240, 258, 8, (110, 106, 98), z=-0.02)

    def key(self, key):
        if key not in ("enter", "space", "e", "escape"):
            return
        if self.phase == "pages":
            page = self.pages[self.page]
            if self.t * self.CPS < len(page):
                self.t = len(page) / self.CPS + 0.01
            else:
                self._next()
        else:
            audio.loop("ending_good", 0.0, 1.0)
            audio.loop("ending_bad", 0.0, 1.0)
            self.game.switch(TitleScreen)

    def exit(self):
        destroy(self.ui)


class Game3D(Entity):
    def __init__(self, start="title"):
        super().__init__()
        from game.world.loader import load_content
        self.content = load_content()
        self.inp = Input3D()
        self.view = RoomView()
        camera.shader = post_shader
        camera.set_shader_input("u_pixels", (C.RENDER_PIXELS[0], C.RENDER_PIXELS[1]))
        self.screen = None
        self.pt = 0.0
        self.switch({"title": TitleScreen, "game": GameScreen, "intro": IntroScreen}[start])

    def post(self, fade=0.0, flash=0.0, fear=0.0, red=0.0, vignette=0.0, glitch=0.0):
        camera.set_shader_input("u_fade", float(fade))
        camera.set_shader_input("u_flash", float(flash))
        camera.set_shader_input("u_fear", float(fear))
        camera.set_shader_input("u_red", float(red))
        camera.set_shader_input("u_vignette", float(vignette))
        camera.set_shader_input("u_glitch", float(glitch))
        camera.set_shader_input("u_time", float(self.pt))

    def switch(self, cls, **kw):
        if self.screen:
            self.screen.exit()
        self.screen = None
        self.screen = cls(self, **kw)

    def update(self):
        from ursina import time
        dt = min(time.dt, 0.1)
        self.pt += dt
        if self.screen:
            self.screen.update(dt)

    def input(self, key):
        if key == "f11":
            window.fullscreen = not window.fullscreen
            return
        if key.endswith(" up"):
            if hasattr(self.screen, "key_up"):
                self.screen.key_up(key)
            return
        if self.screen:
            self.screen.key(key)


def run(start: str = "title"):
    app = Ursina(title="Czy na pewno jestem tu sam? (3D)", size=C.WINDOW_SIZE, borderless=False,
                 development_mode=False, vsync=True)
    application.fonts_folder = ASSETS_DIR / "fonts"
    window.color = color.black
    window.exit_button.visible = False
    window.fps_counter.enabled = "--fps" in sys.argv
    if getattr(window, "cog_button", None):
        window.cog_button.enabled = False
    audio.init()
    Texture.default_filtering = None
    Game3D(start)
    app.run()
