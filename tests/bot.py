"""Bot przechodzący grę prawdziwym wejściem (wciśnięcia klawiszy), bez okna i dźwięku."""
import random
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game.engine.app import App  # noqa: E402
from game.play_scene import PlayScene  # noqa: E402

DT = 1 / 60


class Bot:
    def __init__(self, log=False):
        self.app = App()
        self.app.new_game()
        self.app.scene = PlayScene(self.app)
        self.log = log
        self.frames = 0

    @property
    def sc(self):
        return self.app.scene

    @property
    def st(self):
        return self.app.state

    def tick(self, n=1):
        for _ in range(n):
            self.app.tick(DT, [])
            self.frames += 1
            self._autopilot()

    def _autopilot(self):
        sc = self.sc
        if not isinstance(sc, PlayScene) or sc.gameover:
            return
        if self.st.battery < 12 and "battery" in self.st.inventory and not sc.dialogue.active:
            self.app.input.press("battery")

    def press(self, action, settle=2):
        self.app.input.press(action)
        self.tick(settle)

    def wait(self, sec):
        self.tick(int(sec / DT))

    def clear_ui(self, limit=600):
        """Przewija dialogi, zamyka notatnik i czeka na koniec przejść."""
        for _ in range(limit):
            sc = self.sc
            if not isinstance(sc, PlayScene):
                return
            if sc.transition:
                self.tick()
                continue
            if sc.notebook.open:
                self.press("notebook")
                continue
            if sc.dialogue.active:
                self.press("interact")
                continue
            return
        raise AssertionError("UI nie daje się zamknąć")

    def walk_to(self, x, tol=2, limit=60 * 40):
        inp = self.app.input
        for _ in range(limit):
            self.clear_ui()
            px = self.sc.player.x
            if abs(px - x) <= tol:
                inp.hold("left", False)
                inp.hold("right", False)
                self.tick()
                return
            inp.hold("right", px < x)
            inp.hold("left", px > x)
            self.tick()
            if self.sc.gameover:
                inp.hold("left", False)
                inp.hold("right", False)
                raise AssertionError(f"złapany w {self.st.room} przy x={self.sc.player.x:.0f}")
        raise AssertionError(f"nie doszedł do x={x} w {self.st.room}")

    def use(self, obj_id):
        sc = self.sc
        obj = next((o for o in sc.room.objects if o.id == obj_id), None)
        assert obj, f"brak obiektu {obj_id} w {sc.room.id}"
        self.walk_to(obj.rect.centerx)
        target = sc._target()
        assert target and target[1] is obj, f"cel to {target and getattr(target[1], 'id', target[1])}, a nie {obj_id}"
        self.press("interact")
        if self.log:
            print(f"  {sc.room.id}: {obj_id}")

    def door(self, to, expect_room=None):
        sc = self.sc
        d = next(d for d in sc.room.doors if d.to == to)
        self.walk_to(d.rect.centerx)
        self.press("interact")
        self.clear_ui()
        if expect_room is not False:
            assert self.st.room == (expect_room or to), f"jestem w {self.st.room}, a miałem w {expect_room or to}"
        if self.log:
            print(f"-> {self.st.room}")

    def type_code(self, code):
        for ch in code:
            self.press(f"puzzle_digit_{ch}")
        self.press("puzzle_confirm", 70)


def playthrough(good=True, log=False, seed=7):
    random.seed(seed)  # deterministyczne zdarzenia niepokoju
    b = Bot(log)
    b.wait(1.0)
    st = b.st
    # mieszkanie
    b.use("n01")
    b.clear_ui()
    if good:
        b.use("n02")
        b.clear_ui()
    b.use("radio")
    b.clear_ui()
    b.use("szafa_mieszkanie")
    b.clear_ui()
    b.use("komoda")
    b.clear_ui()
    assert "fuse_c" in st.inventory and "battery" in st.inventory
    b.door("klatka")
    b.wait(3.5)  # przebłysk Widma na końcu korytarza
    b.clear_ui()
    if good:
        b.use("n03")
        b.clear_ui()
    b.use("g_dzien")
    b.clear_ui()
    b.door("sasiadka")
    b.use("szafa_sasiadka")
    b.clear_ui()
    assert "key_7" in st.inventory
    if good:
        b.use("n04")
        b.clear_ui()
        b.use("n05")
        b.clear_ui()
    b.use("kalendarz")
    b.clear_ui()
    b.door("lazienka")
    b.use("szafka_lazienka")
    b.clear_ui()
    if good:
        b.use("n06")
        b.clear_ui()
    assert "fuse_a" in st.inventory
    b.door("sasiadka")
    b.door("klatka")
    b.door("pralnia")
    b.use("kosz_pralnia")
    b.clear_ui()
    b.use("fuse_b")
    b.clear_ui()
    b.use("n08")
    b.clear_ui()
    # zamek szyfrowy: najpierw zły kod, potem dobry
    b.door("piwnica", expect_room="pralnia")
    assert b.sc.puzzle is not None, "zamek szyfrowy się nie otworzył"
    b.type_code("0000")
    assert b.sc.puzzle and not b.sc.puzzle.solved
    b.type_code("1704")
    b.clear_ui()
    assert "solved:zamek_piwnica" in st.flags
    b.door("piwnica")
    # siódemka przed prądem: zamknięta
    b.door("pokoj7", expect_room="piwnica")
    assert "door7_released" not in st.flags
    b.use("n09")
    b.clear_ui()
    b.use("skrzynia_piwnica")
    b.clear_ui()
    b.use("skrzynka")
    assert b.sc.puzzle is not None, "skrzynka bezpieczników się nie otworzyła"
    order = b.sc.content.puzzles["bezpieczniki"]["order"]
    for fuse in order:
        avail = sorted(b.sc.puzzle.fuses)
        b.press(f"puzzle_digit_{avail.index(fuse) + 1}")
    b.press("interact", 120)
    b.clear_ui()
    assert "power_on" in st.flags, "prąd nie wrócił"
    b.wait(POWER_WAIT)
    assert "door7_released" in st.flags and "power_on" not in st.flags
    e = b.sc.entity  # jak gracz: odwraca się w stronę Widma, latarka wraca i je rozwiewa
    if e.mode in ("stalk", "chase"):
        key = "right" if e.x > b.sc.player.x else "left"
        b.app.input.hold(key, True)
        b.tick(2)
        b.app.input.hold(key, False)
    b.wait(3.5)
    b.door("pokoj7", expect_room="piwnica")  # klucz: przekręcenie
    b.door("pokoj7")
    if good:
        b.use("n10")
        b.clear_ui()
    b.use("kasia")
    b.clear_ui()
    if b.sc.__class__.__name__ == "PlayScene" and b.sc.ending_t is None:
        b.use("kasia")
    b.wait(3.0)
    name = b.app.scene.__class__.__name__
    assert name in ("EndingScene", "EndingFilmScene"), name
    kind = "good" if name == "EndingFilmScene" else b.app.scene.kind  # prawdziwe zakończenie = film końcowy
    return b, kind


POWER_WAIT = 8.0

if __name__ == "__main__":
    for good in (True, False):
        bot, kind = playthrough(good, log="-v" in sys.argv)
        st = bot.st
        print(f"{'dobra' if good else 'zła'} ścieżka -> zakończenie {kind}; notatki {len(st.notes)}; "
              f"czas gry {st.play_time / 60:.1f} min; bateria {st.battery:.0f}%; zgony {st.deaths}")
