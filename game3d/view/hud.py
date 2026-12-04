"""Interfejs 3D (Ursina): HUD, podpowiedź celu, napisy, okno dialogu, notatnik, zagadki, kryjówka,
pauza i ekran złapania. Pozycje w „pikselach logicznych” 480 x 270 jak w wersji 2D."""
import math

from panda3d.core import SamplerState
from ursina import Entity, Text, Vec2, Vec3, camera, color, destroy

from game.engine.config import ASSETS_DIR

from ..session import wrap
from . import props as P
from . import textures as T

FONT = "main.ttf"
FUSE_COLORS = {"fuse_a": (196, 58, 52), "fuse_b": (60, 104, 196), "fuse_c": (214, 182, 58)}


def X(px):
    return (px - 240) / 270


def Y(py):
    return (135 - py) / 270


def S(px):
    return px / 270


def rgb(c, a=255):
    return color.rgba32(int(c[0]), int(c[1]), int(c[2]), int(a))


class PText(Text):
    """Text bez znaczników Ursiny: "<" i ">" zamieniamy na cudzysłowy, żeby nie były brane za kolory."""

    def text_setter(self, value):
        super().text_setter(str(value).replace("<", "«").replace(">", "»"))


def _crisp(t: Text):
    f = t.font
    if f:
        f.setMinfilter(SamplerState.FT_nearest)
        f.setMagfilter(SamplerState.FT_nearest)
    return t


def text(parent, s="", x=240, y=135, size=10, col=(220, 216, 200), origin=(0, 0), z=-0.01):
    t = PText(parent=parent, text=s, font=FONT, origin=origin, position=(X(x), Y(y), z), scale=size / 6.75 * 0.98,
             color=rgb(col))
    return _crisp(t)


def rect(parent, x, y, w, h, col=(0, 0, 0), a=255, texture=None, z=0.0):
    """Prostokąt w px logicznych (x, y = lewy górny róg)."""
    e = Entity(parent=parent, model="quad", texture=texture, origin=(-0.5, 0.5), position=(X(x), Y(y), z),
               scale=(S(w), S(h)), color=rgb(col, a))
    if texture is not None:
        texture.filtering = None
    return e


class Hud:
    def __init__(self, content):
        self.content = content
        self.texts = content.texts
        ui = camera.ui
        self.root = Entity(parent=ui)
        # celownik i podpowiedź
        self.cross = rect(self.root, 239, 134, 2, 2, (230, 226, 210), 160)
        self.prompt_bg = rect(self.root, 160, 156, 160, 13, (8, 8, 10), 150)
        self.prompt_key = rect(self.root, 162, 157, 11, 11, (220, 214, 190), 230)
        self.prompt_key_t = text(self.root, "E", 167.5, 162.5, 9, (20, 20, 20))
        self.prompt = text(self.root, "", 178, 162.5, 10, (232, 226, 206), origin=(-0.5, 0))
        # bateria
        bat = T.sprite("hud_battery")
        self.bat_frames = []
        if bat:
            n = 5
            fw = bat.width // n
            for i in range(n):
                self.bat_frames.append(P.custom(f"bat{i}", bat.crop((i * fw, 0, i * fw + fw, bat.height))))
        self.bat = rect(self.root, 8, 8, 24, 10, (255, 255, 255), 255, self.bat_frames[-1] if self.bat_frames else None)
        self.bat_t = text(self.root, "", 36, 13.5, 10, (210, 206, 190), origin=(-0.5, 0))
        self.spare_t = text(self.root, "", 8, 26, 8, (170, 166, 150), origin=(-0.5, 0))
        # notatki
        note = T.sprite("item_note")
        self.note_icon = rect(self.root, 438, 7, 12, 12, (255, 255, 255), 255, P.custom("hud_note", note) if note else None)
        self.note_t = text(self.root, "", 472, 13.5, 10, (210, 206, 190), origin=(0.5, 0))
        # przedmioty
        self.items = []
        # karta pokoju
        self.card_t = text(self.root, "", 240, 40, 16, (232, 226, 206))
        self.card_s = text(self.root, "", 240, 58, 10, (176, 172, 160))
        # napisy
        self.captions = [text(self.root, "", 240, 0, 10, (178, 176, 196)) for _ in range(6)]
        # dialog
        self.dlg = Entity(parent=self.root)
        box_img = T.sprite("dialogue_box")
        self.dlg_bg = rect(self.dlg, 20, 204, 440, 58, (255, 255, 255), 235,
                           P.custom("dlg_box", box_img) if box_img else None)
        if not box_img:
            self.dlg_bg.color = rgb((14, 14, 18), 230)
        self.dlg_lines = [text(self.dlg, "", 32, 218 + i * 13, 10, (226, 220, 200), origin=(-0.5, 0)) for i in range(3)]
        self.dlg_speaker_bg = rect(self.dlg, 28, 196, 70, 11, (60, 20, 18), 240)
        self.dlg_speaker = text(self.dlg, "", 33, 201.5, 9, (230, 200, 180), origin=(-0.5, 0))
        self.dlg_more = text(self.dlg, "▼", 450, 254, 8, (200, 196, 180))
        self.dlg.enabled = False
        # kryjówka
        self.hide_root = Entity(parent=self.root)
        self.hide_l = rect(self.hide_root, -40, -20, 238, 320, (0, 0, 0), 255, P.tex("black"))
        self.hide_r = rect(self.hide_root, 282, -20, 238, 320, (0, 0, 0), 255, P.tex("black"))
        self.hide_lf = rect(self.hide_root, 198, -20, 14, 320, (0, 0, 0), 150)
        self.hide_rf = rect(self.hide_root, 268, -20, 14, 320, (0, 0, 0), 150)
        self.hide_root.enabled = False
        # warstwa nakładek (notatnik, zagadki, pauza, złapanie)
        self.overlay = Entity(parent=self.root, z=-0.1)
        self.overlay_kind = None
        # jumpscare: twarz Widma na wierzchu wszystkiego
        self.scare_root = Entity(parent=self.root, z=-0.3)
        self.scare_bg = rect(self.scare_root, -40, -20, 560, 320, (0, 0, 0), 0)
        self.scare_faces = self._load_faces()
        self.scare_face = rect(self.scare_root, 0, 0, 120, 136, (255, 255, 255), 255,
                               self.scare_faces[0] if self.scare_faces else None, z=-0.01)
        if not self.scare_faces:
            self.scare_face.color = rgb((226, 228, 234))
        self.scare_red = rect(self.scare_root, -40, -20, 560, 320, (120, 0, 0), 0, z=-0.02)
        self.scare_flash = rect(self.scare_root, -40, -20, 560, 320, (255, 250, 235), 0, z=-0.03)
        self.scare_root.enabled = False
        self.t = 0.0

    # --- pomocnicze -----------------------------------------------------------------------------

    @staticmethod
    def _load_faces():
        from PIL import Image
        path = ASSETS_DIR / "images" / "jumpscare_face.png"
        if not path.exists():
            return []
        img = Image.open(path).convert("RGBA")
        n = max(1, img.width // 120)
        fw = img.width // n
        return [P.custom(f"scare{i}", img.crop((i * fw, 0, i * fw + fw, img.height))) for i in range(n)]

    def _update_scare(self, s):
        look = s.scare.look()
        self.scare_root.enabled = bool(look)
        if not look:
            return
        self.scare_bg.color = rgb((0, 0, 0), 255 * look["dark"])
        h = 270 * look["scale"]
        w = h * 120 / 136
        sh = look["shake"]
        ox = math.sin(look["t"] * 97) * sh
        oy = math.cos(look["t"] * 83) * sh * 0.6
        self.scare_face.position = (X(240 - w / 2 + ox), Y(135 - h * 0.48 + oy), -0.01)
        self.scare_face.scale = (S(w), S(h))
        if self.scare_faces:
            self.scare_face.texture = self.scare_faces[look["frame"] % len(self.scare_faces)]
            self.scare_face.color = rgb((255, 255, 255), 255 * look["alpha"])
        self.scare_red.color = rgb((120, 0, 0), 70 * look["red"] * look["alpha"])
        self.scare_flash.color = rgb((255, 250, 235), 255 * look["flash"])

    def _clear_overlay(self):
        for c in list(self.overlay.children):
            destroy(c)
        self.overlay_kind = None

    # --- aktualizacja --------------------------------------------------------------------------

    def update(self, s, dt: float) -> None:
        self.t += dt
        st = s.state
        texts = self.texts
        busy = s.blocking_ui or s.dialogue.active
        # celownik i podpowiedź
        tgt = s.target if not busy and not s.transition else None
        label = s.prompt(tgt) if tgt else ""
        show_prompt = bool(label) and s.target_t > 0.08
        for e in (self.prompt_bg, self.prompt_key, self.prompt_key_t, self.prompt):
            e.enabled = show_prompt
        if show_prompt:
            self.prompt.text = label
            w = len(label) * 5.6 + 22
            x0 = 240 - w / 2
            self.prompt_bg.position = (X(x0), Y(156), 0)
            self.prompt_bg.scale_x = S(w)
            self.prompt_key.position = (X(x0 + 3), Y(157), -0.005)
            self.prompt_key_t.position = (X(x0 + 8.5), Y(162.5), -0.01)
            self.prompt.position = (X(x0 + 18), Y(162.5), -0.01)
            key = "Q" if (tgt and tgt[0] == "object" and tgt[1].type == "hide" and s.hide) else "E"
            self.prompt_key_t.text = key
        self.cross.enabled = not busy and not s.hide
        self.cross.color = rgb((255, 240, 200), 230) if tgt else rgb((230, 226, 210), 110)
        self.cross.scale = (S(3), S(3)) if tgt else (S(2), S(2))

        # bateria
        b = st.battery
        idx = 0 if b <= 0 else min(4, 1 + int(b / 25))
        if self.bat_frames:
            self.bat.texture = self.bat_frames[idx]
        low = b < 20
        blink = low and int(self.t * 3) % 2 == 0
        self.bat.color = rgb((255, 120, 110) if blink else (255, 255, 255))
        self.bat_t.text = f"{int(b)}%"
        spares = st.inventory.count("battery")
        hint = "  [R]" if (spares and b < 30) else ""
        self.spare_t.text = (f"zapas: {spares}" + hint) if spares else ""
        self.note_t.text = f"{len(st.notes)}/{len(self.content.notes)}"
        self._update_items(st)

        # karta pokoju
        if s.card:
            name, sub, t = s.card
            a = max(0.0, min(1.0, (t - 0.4) / 0.6, (5.0 - t) / 1.0))
            self.card_t.text, self.card_s.text = name.upper(), sub
            self.card_t.color = rgb((232, 226, 206), 255 * a)
            self.card_s.color = rgb((176, 172, 160), 255 * a)
        else:
            self.card_t.text = self.card_s.text = ""

        # napisy (nad dialogiem, gdy otwarty)
        base_y = 186 if s.dialogue.active else 252
        lines = []
        for txt, t, dur, col in reversed(s.captions.items):
            a = max(0.0, min(1.0, t / 0.4, (dur - t) / 0.8))
            for ln in reversed(wrap(txt, 70)):
                lines.append((ln, col, a))
        for i, ctext in enumerate(self.captions):
            if i < len(lines):
                ln, col, a = lines[i]
                ctext.text = ln
                ctext.color = rgb(col, 255 * a)
                ctext.position = (X(240), Y(base_y - i * 12), -0.01)
            else:
                ctext.text = ""

        # dialog
        page = s.dialogue.page
        self.dlg.enabled = page is not None and not s.notebook.open
        if page:
            lines, speaker = page
            n = s.dialogue.shown_chars
            for i, t in enumerate(self.dlg_lines):
                if i < len(lines):
                    t.text = lines[i][:max(0, n)]
                    n -= len(lines[i])
                else:
                    t.text = ""
            self.dlg_speaker_bg.enabled = self.dlg_speaker.enabled = bool(speaker)
            if speaker:
                self.dlg_speaker.text = speaker
                self.dlg_speaker_bg.scale_x = S(len(speaker) * 5.2 + 12)
            self.dlg_more.enabled = not s.dialogue.typing and int(self.t * 2.5) % 2 == 0
            self.dlg_more.text = "▼" if len(s.dialogue.pages) > 1 else "E"

        # kryjówka
        self.hide_root.enabled = bool(s.hide)
        if s.hide:
            model = s.hide["pl"].model
            gap = {"curtain": 46, "shower": 40, "cage_gate": 140, "mailboxes": 30, "washer_stack": 34}.get(model, 22)
            gap *= min(1.0, s.hide["t"] / 0.35)
            self.hide_l.scale_x = S(240 - gap / 2 + 40)
            self.hide_r.position = (X(240 + gap / 2), Y(-20), 0)
            self.hide_lf.position = (X(240 - gap / 2 - 2), Y(-20), -0.001)
            self.hide_rf.position = (X(240 + gap / 2 - 12), Y(-20), -0.001)
            tint = {"curtain": (40, 4, 6), "shower": (20, 26, 30)}.get(model, (0, 0, 0))
            for e in (self.hide_l, self.hide_r):
                e.color = rgb(tint)

        # nakładki
        kind = None
        if s.gameover:
            kind = "gameover"
        elif s.paused:
            kind = "controls" if s.show_controls else "pause"
        elif s.puzzle:
            kind = s.puzzle.kind
        elif s.notebook.open:
            kind = "notebook"
        if kind != self.overlay_kind:
            self._clear_overlay()
            self.overlay_kind = kind
            if kind:
                getattr(self, f"_build_{kind}")(s)
        if kind:
            getattr(self, f"_update_{kind}")(s)
        self._update_scare(s)

    def _update_items(self, st):
        keys = [i for i in ("key_7", "fuse_a", "fuse_b", "fuse_c") if i in st.inventory]
        if [k for k, _ in self.items] == keys:
            return
        for _, e in self.items:
            destroy(e)
        self.items = []
        for i, k in enumerate(keys):
            img = T.sprite(f"item_{k}")
            e = rect(self.root, 456 - i * 18, 244, 16, 16, (255, 255, 255), 255,
                     P.custom(f"icon_{k}", img) if img else None)
            self.items.append((k, e))

    # --- notatnik --------------------------------------------------------------------------------

    def _build_notebook(self, s):
        o = self.overlay
        rect(o, -40, -20, 560, 320, (0, 0, 0), 160)
        paper = T.sprite("note_paper")
        self.nb_bg = rect(o, 110, 37, 260, 180, (205, 195, 150), 255, P.custom("note_paper", paper) if paper else None)
        if paper:
            self.nb_bg.color = rgb((255, 255, 255))
        self.nb_tab0 = text(o, "NOTATKI", 170, 48, 9, (60, 50, 40), z=-0.02)
        self.nb_tab1 = text(o, "KIESZENIE", 310, 48, 9, (60, 50, 40), z=-0.02)
        self.nb_title = text(o, "", 240, 66, 11, (40, 30, 24), z=-0.02)
        self.nb_lines = [text(o, "", 124, 84 + i * 11, 9, (38, 30, 24), origin=(-0.5, 0), z=-0.02) for i in range(11)]
        self.nb_nav = text(o, "", 240, 208, 9, (110, 96, 80), z=-0.02)
        self.nb_hint = text(o, "W/S: zakładki   A/D: strony   Tab: zamknij", 240, 232, 8, (170, 166, 150), z=-0.02)

    def _update_notebook(self, s):
        nb = s.notebook
        st = s.state
        texts = self.texts
        self.nb_tab0.color = rgb((40, 30, 24) if nb.tab == 0 else (140, 126, 106))
        self.nb_tab1.color = rgb((40, 30, 24) if nb.tab == 1 else (140, 126, 106))
        lines = []
        title = ""
        if nb.tab == 0:
            ids = sorted(st.notes)
            if ids:
                nid = ids[nb.index % len(ids)]
                note = self.content.notes[nid]
                title = note.get("title", "")
                for para in note.get("text", "").split("\n"):
                    lines += wrap(para, 46) if para else [""]
                self.nb_nav.text = texts["notebook_nav"].format(i=nb.index % len(ids) + 1, n=len(ids))
            else:
                lines = wrap(texts["notebook_empty"], 46)
                self.nb_nav.text = ""
        else:
            title = texts["notebook_items"]
            counts = {}
            for item in st.inventory:
                counts[item] = counts.get(item, 0) + 1
            for item, n in counts.items():
                info = self.content.items[item]
                lines.append(f"{info['name']}" + (f" x{n}" if n > 1 else ""))
                lines += ["  " + l for l in wrap(info.get("desc", ""), 44)]
            if not counts:
                lines = ["(puste)"]
            self.nb_nav.text = ""
        self.nb_title.text = title
        for i, t in enumerate(self.nb_lines):
            t.text = lines[i] if i < len(lines) else ""

    # --- zamek szyfrowy ----------------------------------------------------------------------------

    def _build_code(self, s):
        o = self.overlay
        pz = s.puzzle
        rect(o, -40, -20, 560, 320, (0, 0, 0), 175)
        rect(o, 182, 40, 116, 170, (30, 32, 34), 255)
        rect(o, 183, 41, 114, 168, (44, 46, 48), 255)
        text(o, pz.data.get("title", "Zamek szyfrowy"), 240, 30, 10, (200, 200, 190), z=-0.02)
        self.cl_lcd_bg = rect(o, 194, 52, 92, 20, (36, 60, 40), 255, z=-0.01)
        self.cl_lcd = text(o, "", 240, 62, 14, (150, 255, 160), z=-0.02)
        self.cl_keys = []
        from ..puzzles3d import KEYPAD
        for i, k in enumerate(KEYPAD):
            cx, cy = 200 + (i % 3) * 28, 82 + (i // 3) * 28
            bg = rect(o, cx, cy, 24, 22, (70, 72, 70), 255, z=-0.01)
            t = text(o, {"<": "C"}.get(k, k), cx + 12, cy + 11, 10, (220, 220, 210), z=-0.02)
            self.cl_keys.append((bg, t))
        text(o, pz.data.get("hint", ""), 240, 222, 9, (190, 180, 160), z=-0.02)
        text(o, "cyfry / strzałki + E · Enter: zatwierdź · Esc: odejdź", 240, 246, 8, (150, 146, 136), z=-0.02)

    def _update_code(self, s):
        pz = s.puzzle
        shown = pz.entered + "_" * (len(pz.code) - len(pz.entered))
        self.cl_lcd.text = " ".join(shown) if not pz.result else "OK"
        col = (255, 120, 110) if pz.wrong > 0 else ((150, 255, 160) if not pz.result else (200, 255, 200))
        self.cl_lcd.color = rgb(col)
        self.cl_lcd_bg.color = rgb((70, 30, 30) if pz.wrong > 0 else (36, 60, 40))
        for i, (bg, t) in enumerate(self.cl_keys):
            on = i == pz.cursor
            bg.color = rgb((150, 140, 110) if on and pz.flash > 0 else ((110, 112, 104) if on else (70, 72, 70)))

    # --- bezpieczniki ------------------------------------------------------------------------------

    def _build_fuses(self, s):
        o = self.overlay
        pz = s.puzzle
        rect(o, -40, -20, 560, 320, (0, 0, 0), 175)
        rect(o, 125, 46, 230, 150, (38, 42, 40), 255)
        rect(o, 126, 47, 228, 148, (52, 56, 52), 255)
        text(o, pz.data.get("title", "Skrzynka bezpieczników"), 240, 34, 10, (200, 200, 190), z=-0.02)
        rect(o, 135, 54, 60, 14, (200, 170, 40), 255, z=-0.01)
        text(o, "380 V", 165, 61, 9, (20, 20, 20), z=-0.02)
        self.fz_slots = []
        roman = ("I", "II", "III")
        for i in range(len(pz.order)):
            sx = 175 + i * 65
            rect(o, sx - 14, 86, 28, 54, (210, 205, 190), 255, z=-0.01)
            fuse = rect(o, sx - 9, 92, 18, 42, (0, 0, 0), 0, z=-0.02)
            text(o, roman[i], sx, 148, 9, (200, 200, 190), z=-0.02)
            self.fz_slots.append(fuse)
        self.fz_lever = rect(o, 335, 80, 8, 30, (180, 40, 30), 255, z=-0.02)
        self.fz_avail = text(o, "", 240, 176, 9, (210, 206, 190), z=-0.02)
        self.fz_info = text(o, "1-3: włóż · Backspace: wyjmij · E: dźwignia · Esc: odejdź", 240, 246, 8,
                            (150, 146, 136), z=-0.02)
        self.fz_spark = text(o, "", 240, 118, 22, (255, 230, 120), z=-0.03)

    def _update_fuses(self, s):
        pz = s.puzzle
        for i, e in enumerate(self.fz_slots):
            if i < len(pz.slots):
                e.color = rgb(FUSE_COLORS.get(pz.slots[i], (200, 200, 200)))
            else:
                e.color = rgb((0, 0, 0), 0)
        self.fz_lever.position = (X(335), Y(80 + 34 * pz.lever), -0.02)
        names = {"fuse_a": "czerwony", "fuse_b": "niebieski", "fuse_c": "żółty"}
        avail = pz.fuses
        if pz.result == "solved":
            self.fz_avail.text = "..."
        elif avail:
            self.fz_avail.text = "   ".join(f"[{i + 1}] {names.get(f, f)}" + (" «" if i == pz.cursor else "")
                                           for i, f in enumerate(avail))
        else:
            self.fz_avail.text = "Wszystkie włożone. E: opuść dźwignię."
        self.fz_spark.text = "* * *" if pz.spark_t > 0 and int(pz.t * 20) % 2 == 0 else ""

    # --- pauza i sterowanie -----------------------------------------------------------------------

    def _build_pause(self, s):
        o = self.overlay
        rect(o, -40, -20, 560, 320, (0, 0, 0), 190)
        text(o, self.texts["pause_title"], 240, 70, 16, (232, 226, 206), z=-0.02)
        self.menu_items = [text(o, label, 240, 108 + i * 18, 11, (200, 196, 180), z=-0.02)
                           for i, (_, label) in enumerate(s.paused.items)]

    def _update_pause(self, s):
        for i, t in enumerate(self.menu_items):
            on = i == s.paused.index
            t.color = rgb((255, 240, 200) if on else (150, 146, 136))
            label = s.paused.items[i][1]
            t.text = f"» {label} «" if on else label

    def _build_controls(self, s):
        o = self.overlay
        rect(o, -40, -20, 560, 320, (0, 0, 0), 205)
        text(o, self.texts["pause_controls"], 240, 46, 14, (232, 226, 206), z=-0.02)
        for i, (k, v) in enumerate(CONTROLS_3D):
            text(o, k, 230, 72 + i * 14, 10, (230, 210, 170), origin=(0.5, 0), z=-0.02)
            text(o, v, 250, 72 + i * 14, 10, (190, 186, 172), origin=(-0.5, 0), z=-0.02)
        text(o, "Enter: wróć", 240, 250, 8, (150, 146, 136), z=-0.02)

    def _update_controls(self, s):
        pass

    # --- złapanie ----------------------------------------------------------------------------------

    def _build_gameover(self, s):
        o = self.overlay
        self.go_bg = rect(o, -40, -20, 560, 320, (0, 0, 0), 0)
        self.go_line = text(o, s.gameover["line"], 240, 120, 14, (220, 200, 196), z=-0.02)
        self.go_items = []

    def _update_gameover(self, s):
        go = s.gameover
        t = go["t"]
        self.go_bg.color = rgb((0, 0, 0), 255 * max(0.0, min(1.0, (t - 0.9) / 0.8)))
        self.go_line.color = rgb((220, 200, 196), 255 * max(0.0, min(1.0, (t - 1.4) / 0.8)))
        if go["menu"] and not self.go_items:
            self.go_items = [text(self.overlay, label, 240, 160 + i * 18, 11, (200, 196, 180), z=-0.02)
                             for i, (_, label) in enumerate(go["menu"].items)]
        for i, tt in enumerate(self.go_items):
            on = i == go["menu"].index
            label = go["menu"].items[i][1]
            tt.text = f"» {label} «" if on else label
            tt.color = rgb((255, 240, 200) if on else (150, 146, 136))

    def destroy(self):
        destroy(self.root)


CONTROLS_3D = [
    ("W S A D", "ruch"), ("mysz", "rozglądanie"), ("Shift", "bieg (głośniej)"), ("F", "latarka"),
    ("R", "wymiana baterii"), ("E / LPM", "interakcja"), ("Q", "ukryj się / wyjdź"), ("Tab", "notatnik"),
    ("F11", "pełny ekran"), ("Esc", "pauza"),
]
