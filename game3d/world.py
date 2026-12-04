"""Pokój 3D: siatka z data/rooms3d/<id>.json, rozmieszczenie obiektów, kolizje, linia wzroku, ścieżki.

Układ współrzędnych: x w prawo (kolumny mapy), z w dół mapy (wiersze), y w górę. Kratka = 1 m.
Kierunki: N = -z, S = +z, W = -x, E = +x. Kąt yaw 0 patrzy na S (+z), 90 na E (+x).
Znaki mapy: '#' ściana, '.' podłoga, 'S' schody (otwarte, nie do chodzenia), 'c' komórka lokatorska (kraty).
"""
import json
import math
from collections import deque
from dataclasses import dataclass, field

from game.engine.config import DATA_DIR

from .models import DOOR_MODELS, MODELS, Spec, spec

DIRS = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
OPPOSITE = {"N": "S", "S": "N", "W": "E", "E": "W"}
YAW = {"S": 0.0, "E": 90.0, "N": 180.0, "W": 270.0}
WALKABLE = "."
SEE_THROUGH = ".Sc"


def forward(yaw: float) -> tuple[float, float]:
    r = math.radians(yaw)
    return math.sin(r), math.cos(r)


@dataclass
class Placement:
    kind: str  # object | door | prop
    id: str
    model: str
    pos: tuple  # floor/surface: środek podstawy; wall: środek
    yaw: float
    spec: Spec
    raw: dict = field(default_factory=dict)
    wall: str | None = None

    @property
    def center(self) -> tuple:
        x, y, z = self.pos
        if self.spec.mount in ("wall", "special") or self.kind == "door":
            return self.pos
        return x, y + self.spec.h / 2, z

    @property
    def footprint(self) -> tuple[float, float]:
        w, d = self.spec.w, self.spec.d
        if round(self.yaw / 90) % 2 == 1 and abs(self.yaw % 90) < 1:
            return d, w
        if abs(self.yaw % 90) > 1:
            m = max(w, d) * 0.85
            return m, m
        return w, d

    def aabb(self) -> tuple[float, float, float, float]:
        fw, fd = self.footprint
        x, _, z = self.pos
        return x - fw / 2, z - fd / 2, x + fw / 2, z + fd / 2

    @property
    def radius(self) -> float:
        s = self.spec
        return max(0.12, min(0.7, max(s.w, s.h) / 2))


class World:
    def __init__(self, room_id: str, raw: dict | None = None):
        if raw is None:
            raw = json.loads((DATA_DIR / "rooms3d" / f"{room_id}.json").read_text(encoding="utf-8"))
        self.raw = raw
        self.id = raw["id"]
        self.map = [row for row in raw["map"]]
        self.rows = len(self.map)
        self.cols = max(len(r) for r in self.map)
        self.height = raw.get("height", 2.6)
        self.mat = raw.get("mat", {})
        self.zones = raw.get("zones", [])
        self.stairs = raw.get("stairs")
        self.lamps = [tuple(l) for l in raw.get("lamps", [])]
        self.candles = [tuple(c) for c in raw.get("candles", [])]
        self.spawns = {k: self._spawn(v) for k, v in raw.get("spawns", {}).items()}
        self.objects: dict[str, Placement] = {}
        self.object_variants: dict[str, dict] = {}
        for oid, p in raw.get("objects", {}).items():
            self.objects[oid] = self.place("object", oid, p)
            self.object_variants[oid] = p.get("variants", {})
        self._base_objects = dict(self.objects)
        self.doors: dict[str, Placement] = {to: self.place_door(to, p) for to, p in raw.get("doors", {}).items()}
        self.props = [self.place("prop", f"prop{i}", p) for i, p in enumerate(raw.get("props", []))]
        self.solids: list[tuple] = []
        self.rebuild_solids()

    # --- siatka ------------------------------------------------------------------------------

    def cell(self, c: int, r: int) -> str:
        if 0 <= r < self.rows and 0 <= c < len(self.map[r]):
            return self.map[r][c]
        return " "

    def walkable(self, c: int, r: int) -> bool:
        return self.cell(c, r) in WALKABLE

    def cell_of(self, x: float, z: float) -> tuple[int, int]:
        return int(math.floor(x)), int(math.floor(z))

    def walkable_cells(self) -> list[tuple[int, int]]:
        return [(c, r) for r in range(self.rows) for c in range(self.cols) if self.walkable(c, r)]

    def _spawn(self, v: dict) -> tuple[float, float, float]:
        c, r = v["cell"]
        return c + 0.5 + v.get("dx", 0.0), r + 0.5 + v.get("dz", 0.0), float(v.get("yaw", 0.0))

    # --- rozmieszczenie ----------------------------------------------------------------------

    def place(self, kind: str, pid: str, p: dict) -> Placement:
        model = p["model"]
        sp = spec(model, p.get("small", False), p.get("width"), p.get("big", False))
        if sp.mount == "special":
            return Placement(kind, pid, model, (0.0, 0.0, 0.0), 0.0, sp, p)
        if "pos" in p:
            x, y, z = p["pos"]
            return Placement(kind, pid, model, (x, y, z), float(p.get("yaw", 0.0)), sp, p)
        c, r = p["cell"]
        cx, cz = c + 0.5 + p.get("dx", 0.0), r + 0.5 + p.get("dz", 0.0)
        if "wall" in p:
            w = p["wall"]
            dx, dz = DIRS[w]
            face = OPPOSITE[w]
            off = 0.5 - sp.d / 2 - 0.006
            along = p.get("along", 0.0)
            x = cx + dx * off + (along if w in "NS" else 0.0)
            z = cz + dz * off + (along if w in "EW" else 0.0)
            return Placement(kind, pid, model, (x, p.get("h", 1.5), z), float(p.get("yaw", YAW[face])), sp, p, w)
        against = p.get("against")
        yaw = float(p.get("yaw", YAW[OPPOSITE[against]] if against else 0.0))
        x, z = cx, cz
        if against:
            dx, dz = DIRS[against]
            depth = sp.d if against in "NS" else sp.d
            off = 0.5 - depth / 2 - 0.01
            x, z = cx + dx * off, cz + dz * off
        return Placement(kind, pid, model, (x, p.get("y", 0.0), z), yaw, sp, p)

    def place_door(self, to: str, p: dict) -> Placement:
        if "stairs" in p:
            c, r = p["stairs"]
            up = (self.stairs or {}).get("dir") == "up"
            sp = Spec(0.9, 1.2, 0.9, "wall", False)
            return Placement("door", to, "stairs_up" if up else "stairs_down",
                             (c + 0.5, 1.1 if up else 0.35, r + 0.5), 0.0, sp, p)
        pl = self.place("door", to, {**p, "h": 1.03})
        pl.model = p.get("model", "door")
        assert pl.model in DOOR_MODELS, pl.model
        return pl

    def apply_variants(self, flags: set[str]) -> None:
        for oid, variants in self.object_variants.items():
            pl = self._base_objects[oid]
            for flag, override in variants.items():
                if flag in flags:
                    pl = self.place("object", oid, {**pl.raw, **override})
            self.objects[oid] = pl
        self.rebuild_solids()

    def rebuild_solids(self) -> None:
        self.solids = [pl.aabb() for pl in list(self.objects.values()) + self.props
                       if pl.spec.solid and pl.spec.mount == "floor"]

    # --- kolizje ----------------------------------------------------------------------------

    def _blocked(self, x: float, z: float, rad: float) -> bool:
        for c in range(int(math.floor(x - rad)), int(math.floor(x + rad)) + 1):
            for r in range(int(math.floor(z - rad)), int(math.floor(z + rad)) + 1):
                if not self.walkable(c, r):
                    nx = min(max(x, c), c + 1)
                    nz = min(max(z, r), r + 1)
                    if (nx - x) ** 2 + (nz - z) ** 2 < rad * rad:
                        return True
        for x0, z0, x1, z1 in self.solids:
            nx = min(max(x, x0), x1)
            nz = min(max(z, z0), z1)
            if (nx - x) ** 2 + (nz - z) ** 2 < rad * rad:
                return True
        return False

    def move(self, x: float, z: float, dx: float, dz: float, rad: float) -> tuple[float, float]:
        """Ruch z kolizjami, osobno w osiach (ślizganie po ścianach)."""
        steps = max(1, int(max(abs(dx), abs(dz)) / 0.08) + 1)
        sx, sz = dx / steps, dz / steps
        for _ in range(steps):
            if not self._blocked(x + sx, z, rad):
                x += sx
            if not self._blocked(x, z + sz, rad):
                z += sz
        return x, z

    def free_spot(self, x: float, z: float, rad: float) -> tuple[float, float]:
        """Najbliższe wolne miejsce (po wyjściu z kryjówki, po wczytaniu punktu kontrolnego)."""
        if not self._blocked(x, z, rad):
            return x, z
        for dist in (0.2, 0.35, 0.5, 0.7, 0.9, 1.2, 1.5):
            for i in range(16):
                a = i / 16 * math.tau
                nx, nz = x + math.cos(a) * dist, z + math.sin(a) * dist
                if not self._blocked(nx, nz, rad):
                    return nx, nz
        return x, z

    # --- linia wzroku i ścieżki --------------------------------------------------------------

    def line_of_sight(self, ax: float, az: float, bx: float, bz: float, through: str = SEE_THROUGH) -> bool:
        dist = math.hypot(bx - ax, bz - az)
        n = max(2, int(dist / 0.1))
        end = self.cell_of(bx, bz)
        for i in range(1, n):
            t = i / n
            c, r = self.cell_of(ax + (bx - ax) * t, az + (bz - az) * t)
            if (c, r) == end:
                continue
            if self.cell(c, r) not in through:
                return False
        return True

    def ray_length(self, x: float, z: float, yaw: float, max_d: float = 20.0) -> float:
        fx, fz = forward(yaw)
        d = 0.0
        while d < max_d:
            d += 0.1
            if not self.walkable(*self.cell_of(x + fx * d, z + fz * d)):
                return d - 0.1
        return max_d

    def path_distances(self, start: tuple[int, int]) -> dict[tuple[int, int], int]:
        dist = {start: 0}
        q = deque([start])
        while q:
            c, r = q.popleft()
            for dx, dz in DIRS.values():
                n = (c + dx, r + dz)
                if n not in dist and self.walkable(*n):
                    dist[n] = dist[(c, r)] + 1
                    q.append(n)
        return dist

    def next_step(self, frm: tuple[int, int], to: tuple[int, int]) -> tuple[int, int] | None:
        """Kolejna kratka na najkrótszej drodze z frm do to (BFS od celu)."""
        dist = self.path_distances(to)
        if frm not in dist:
            return None
        best, best_d = None, dist[frm]
        c, r = frm
        for dx, dz in DIRS.values():
            n = (c + dx, r + dz)
            if n in dist and dist[n] < best_d:
                best, best_d = n, dist[n]
        return best


_cache: dict[str, dict] = {}


def load_world(room_id: str) -> World:
    if room_id not in _cache:
        _cache[room_id] = json.loads((DATA_DIR / "rooms3d" / f"{room_id}.json").read_text(encoding="utf-8"))
    return World(room_id, _cache[room_id])


def room_ids() -> list[str]:
    return sorted(p.stem for p in (DATA_DIR / "rooms3d").glob("*.json"))
