"""Bot przechodzący wersję 3D na samej logice (bez okna): chodzi po siatce, patrzy na obiekty myszą
i naciska E, tak jak gracz."""
import math
import random
import os
import sys
from collections import deque
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game3d import config as C  # noqa: E402
from game3d.input3d import Input3D  # noqa: E402
from game3d.session import Session  # noqa: E402

DT = 1 / 60
STEP = 0.25


class Bot3D:
    def __init__(self, log=False):
        self.inp = Input3D()
        self.s = Session()
        self.log = log
        self.frames = 0

    @property
    def st(self):
        return self.s.state

    def tick(self, n=1):
        for _ in range(n):
            if self.st.battery < 12 and "battery" in self.st.inventory and not self.s.dialogue.active:
                self.inp.press("battery")
            self.inp.begin_frame()
            self.s.update(DT, self.inp)
            self.frames += 1
            if self.s.request and self.s.request[0] == "retry":
                self.retry()

    def retry(self):
        cp = self.s.checkpoint
        self.s = Session(self.st, self.s.bus, checkpoint=cp)

    def press(self, action, settle=2):
        self.inp.press(action)
        self.tick(settle)

    def wait(self, sec):
        self.tick(int(sec / DT))

    def clear_ui(self, limit=900):
        for _ in range(limit):
            s = self.s
            if s.transition:
                self.tick()
                continue
            if s.notebook.open:
                self.press("notebook")
                continue
            if s.dialogue.active:
                self.press("interact")
                continue
            return
        raise AssertionError("UI nie daje się zamknąć")

    # --- patrzenie i chodzenie ----------------------------------------------------------------

    def look_at(self, x, y, z):
        p = self.s.player
        ex, ey, ez = p.eye
        yaw = math.degrees(math.atan2(x - ex, z - ez))
        pitch = -math.degrees(math.atan2(y - ey, math.hypot(x - ex, z - ez)))
        dyaw = (yaw - p.yaw + 180) % 360 - 180
        self.inp.mouse_move(dyaw / C.MOUSE_SENS, (pitch - p.pitch) / C.MOUSE_SENS)
        self.tick()

    def defend(self, limit=12.0):
        """Jak gracz: odwraca się do Widma, cofa i czeka, aż latarka je rozwieje."""
        e = self.s.entity
        for _ in range(int(limit / DT)):
            if e.mode not in ("stalk", "chase") or self.s.gameover:
                break
            self.inp.hold("back", True)
            self.look_at(e.x, 1.3, e.z)
        self.inp.release_all()
        self.tick(4)

    def _free(self, x, z):
        w = self.s.world
        return w.walkable(*w.cell_of(x, z)) and not w._blocked(x, z, C.PLAYER_RADIUS + 0.03)

    def _path(self, goal):
        """BFS po siatce 0,25 m omijającej ściany i meble."""
        p = self.s.player
        w = self.s.world
        start = (round(p.x / STEP), round(p.z / STEP))
        g = (round(goal[0] / STEP), round(goal[1] / STEP))
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == g:
                break
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (cur[0] + dx, cur[1] + dz)
                if n in prev or not (0 <= n[0] * STEP <= w.cols and 0 <= n[1] * STEP <= w.rows):
                    continue
                if not self._free(n[0] * STEP, n[1] * STEP) and n != g:
                    continue
                prev[n] = cur
                q.append(n)
        if g not in prev:
            raise AssertionError(f"brak drogi do {goal} w {w.id}")
        path = []
        cur = g
        while cur:
            path.append((cur[0] * STEP, cur[1] * STEP))
            cur = prev[cur]
        return path[::-1][1:] + [goal]

    def walk_to(self, x, z, tol=0.12, limit=60 * 40):
        path = self._path((x, z))
        p = self.s.player
        frames = 0
        for wx, wz in path:
            last = len(path) and (wx, wz) == path[-1]
            while True:
                self.clear_ui()
                d = math.hypot(wx - p.x, wz - p.z)
                if d <= (tol if last else 0.18):
                    break
                yaw = math.degrees(math.atan2(wx - p.x, wz - p.z))
                dyaw = (yaw - p.yaw + 180) % 360 - 180
                self.inp.mouse_move(dyaw / C.MOUSE_SENS, -p.pitch / C.MOUSE_SENS)
                self.inp.hold("forward", True)
                self.tick()
                p = self.s.player
                frames += 1
                if self.s.gameover:
                    self.inp.release_all()
                    raise AssertionError(f"złapany w {self.st.room} przy ({p.x:.1f}, {p.z:.1f})")
                if frames > limit:
                    self.inp.release_all()
                    raise AssertionError(f"nie doszedł do ({x:.1f}, {z:.1f}) w {self.st.room}")
        self.inp.release_all()
        self.tick(4)

    def _stand_point(self, pl):
        cx, cy, cz = pl.center
        w = self.s.world
        best, best_d = None, 1e9
        p = self.s.player
        for dist in (0.75, 0.95, 1.15, 0.6, 1.35):
            for i in range(24):
                a = i / 24 * math.tau
                x, z = cx + math.sin(a) * dist, cz + math.cos(a) * dist
                if not self._free(x, z) or not w.line_of_sight(x, z, cx, cz, "."):
                    continue
                # od frontu obiektu ściennego/mebla, nie zza ściany
                fx, fz = math.sin(math.radians(pl.yaw)), math.cos(math.radians(pl.yaw))
                if (pl.spec.mount in ("wall", "floor") or pl.kind == "door") and not pl.model.startswith("stairs"):
                    if (x - cx) * fx + (z - cz) * fz < 0.15 and pl.model not in ("note_flat",):
                        continue
                d = math.hypot(x - p.x, z - p.z) + dist
                if d < best_d:
                    best, best_d = (x, z), d
            if best:
                return best
        raise AssertionError(f"brak miejsca przy {pl.id}")

    def approach(self, pl):
        x, z = self._stand_point(pl)
        self.walk_to(x, z)
        self.look_at(*pl.center)
        self.tick(2)

    def use(self, obj_id):
        pl = self.s.world.objects.get(obj_id)
        assert pl, f"brak obiektu {obj_id} w {self.st.room}"
        self.approach(pl)
        t = self.s.target
        assert t and t[1].id == obj_id, f"cel to {t and t[1].id}, a nie {obj_id}"
        self.press("interact")
        if self.log:
            print(f"  {self.st.room}: {obj_id}")

    def door(self, to, expect_room=None):
        pl = self.s.world.doors[to]
        self.approach(pl)
        t = self.s.target
        assert t and t[0] == "door" and t[1].to == to, f"cel to {t and getattr(t[1], 'to', t[1].id)}, a nie drzwi {to}"
        self.press("interact")
        self.clear_ui()
        if expect_room is not False:
            want = expect_room or to
            assert self.st.room == want, f"jestem w {self.st.room}, a miałem być w {want}"
        if self.log:
            print(f"-> {self.st.room}")

    def type_code(self, code):
        for ch in code:
            self.press(f"digit_{ch}")
        self.press("confirm", 70)


def playthrough(good=True, log=False, seed=7):
    random.seed(seed)
    b = Bot3D(log)
    st = b.st
    b.wait(1.0)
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
    b.wait(3.5)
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
    b.door("piwnica", expect_room="pralnia")
    assert b.s.puzzle is not None, "zamek szyfrowy się nie otworzył"
    b.type_code("0000")
    assert b.s.puzzle and not b.s.puzzle.result
    b.type_code("1704")
    b.clear_ui()
    assert "solved:zamek_piwnica" in st.flags
    b.door("piwnica")
    b.door("pokoj7", expect_room="piwnica")
    assert "door7_released" not in st.flags
    b.use("n09")
    b.clear_ui()
    b.use("skrzynia_piwnica")
    b.clear_ui()
    b.use("skrzynka")
    assert b.s.puzzle is not None, "skrzynka bezpieczników się nie otworzyła"
    for fuse in b.s.content.puzzles["bezpieczniki"]["order"]:
        avail = b.s.puzzle.fuses
        b.press(f"digit_{avail.index(fuse) + 1}")
    b.press("interact", 120)
    b.clear_ui()
    assert "power_on" in st.flags, "prąd nie wrócił"
    b.wait(8.0)
    assert "door7_released" in st.flags and "power_on" not in st.flags
    b.defend()
    b.wait(1.0)
    b.door("pokoj7", expect_room="piwnica")
    b.door("pokoj7")
    if good:
        b.use("n10")
        b.clear_ui()
    b.use("kasia")
    b.clear_ui()
    if b.s.ending_t is None:
        b.use("kasia")
    b.wait(3.0)
    assert b.s.request and b.s.request[0] == "ending", b.s.request
    return b, b.s.request[1]


if __name__ == "__main__":
    for good in (True, False):
        bot, kind = playthrough(good, log="-v" in sys.argv)
        st = bot.st
        print(f"{'dobra' if good else 'zła'} ścieżka -> {kind}; notatki {len(st.notes)}; "
              f"czas {st.play_time / 60:.1f} min; bateria {st.battery:.0f}%; zgony {st.deaths}")
