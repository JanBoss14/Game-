"""Siatki: prostopadłościany, prostokąty i geometria pokoju z mapy (ściany, podłoga, sufit, schody)."""
from ursina import Mesh

from ..world import DIRS, World


class MeshBuilder:
    def __init__(self):
        self.v: list = []
        self.t: list = []
        self.uv: list = []
        self.n: list = []
        self.c: list = []

    def quad(self, bl, br, tr, tl, normal, uvs=((0, 0), (1, 0), (1, 1), (0, 1)), color=(1, 1, 1, 1)):
        """Wierzchołki w kolejności: lewy dół, prawy dół, prawy góra, lewy góra (patrząc od strony normalnej)."""
        i = len(self.v)
        self.v += [bl, br, tr, tl]
        self.uv += list(uvs)
        self.n += [normal] * 4
        self.c += [color] * 4
        self.t += [i, i + 2, i + 1, i + 2, i, i + 3]

    def box(self, x0, y0, z0, x1, y1, z1, tile=None, color=(1, 1, 1, 1), faces="nsewtb"):
        """Prostopadłościan; tile = metry na powtórzenie tekstury (None: każda ściana 0..1)."""
        def uv(a0, a1, b0, b1):
            if tile is None:
                return (0, 0), (1, 0), (1, 1), (0, 1)
            return (a0 / tile, b0 / tile), (a1 / tile, b0 / tile), (a1 / tile, b1 / tile), (a0 / tile, b1 / tile)
        if "s" in faces:  # +z (przód)
            self.quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), (0, 0, 1), uv(x0, x1, y0, y1), color)
        if "n" in faces:  # -z (tył)
            self.quad((x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (0, 0, -1), uv(-x1, -x0, y0, y1), color)
        if "e" in faces:  # +x
            self.quad((x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (1, 0, 0), uv(-z1, -z0, y0, y1), color)
        if "w" in faces:  # -x
            self.quad((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (-1, 0, 0), uv(z0, z1, y0, y1), color)
        if "t" in faces:
            self.quad((x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0), (0, 1, 0), uv(x0, x1, -z1, -z0), color)
        if "b" in faces:
            self.quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (0, -1, 0), uv(x0, x1, z0, z1), color)

    def front_quad(self, w, h, z=0.0, y0=0.0, color=(1, 1, 1, 1), uvs=((0, 0), (1, 0), (1, 1), (0, 1))):
        """Prostokąt zwrócony w +z, wyśrodkowany w x, od wysokości y0."""
        self.quad((-w / 2, y0, z), (w / 2, y0, z), (w / 2, y0 + h, z), (-w / 2, y0 + h, z), (0, 0, 1),
                  [(1 - u, v) for u, v in uvs], color)

    def floor_quad(self, w, d, y=0.0, color=(1, 1, 1, 1)):
        self.quad((-w / 2, y, d / 2), (w / 2, y, d / 2), (w / 2, y, -d / 2), (-w / 2, y, -d / 2), (0, 1, 0),
                  color=color)

    @property
    def empty(self) -> bool:
        return not self.v

    def mesh(self) -> Mesh:
        return Mesh(vertices=self.v, triangles=self.t, uvs=self.uv, normals=self.n, colors=self.c)


def box_mesh(w, h, d, tile=None, faces="nsewtb", y0=0.0) -> Mesh:
    b = MeshBuilder()
    b.box(-w / 2, y0, -d / 2, w / 2, y0 + h, d / 2, tile, faces=faces)
    return b.mesh()


def quad_mesh(w, h, y0=0.0) -> Mesh:
    b = MeshBuilder()
    b.front_quad(w, h, 0.0, y0)
    return b.mesh()


SOLID = "# "


def level_meshes(world: World) -> dict[str, MeshBuilder]:
    """Ściany/podłogi/sufity pogrupowane wg materiału: {"wall_flat": MeshBuilder, ...}."""
    groups: dict[str, MeshBuilder] = {}
    H = world.height
    mat = world.mat

    def g(name):
        return groups.setdefault(name, MeshBuilder())

    def zone_mat(c, r, key):
        for z in world.zones:
            (c0, r0), (c1, r1) = z["cells"]
            if c0 <= c <= c1 and r0 <= r <= r1 and key in z:
                return z[key]
        return mat.get(key, {"wall": "wall_flat", "floor": "floor_concrete", "ceil": "ceil_plaster"}[key])

    stairs = world.stairs or {}
    up = stairs.get("dir") == "up"
    toward = stairs.get("toward", "E")
    s_cells = [(c, r) for r in range(world.rows) for c in range(world.cols) if world.cell(c, r) == "S"]
    if s_cells:
        if toward == "E":
            order = sorted(s_cells, key=lambda p: p[0])
        else:
            order = sorted(s_cells, key=lambda p: -p[0])
        span = len(order)
    drop = 2.2 if not up else 0.0
    rise = 2.4 if up else 0.0

    def stair_h(c, r, frac):
        """Wysokość schodów w kratce S (frac: 0..1 wzdłuż biegu)."""
        idx = order.index((c, r))
        t = (idx + frac) / span
        return -drop * t if not up else rise * t

    for r in range(world.rows):
        for c in range(world.cols):
            ch = world.cell(c, r)
            if ch in SOLID:
                continue
            x0, z0, x1, z1 = c, r, c + 1, r + 1
            wall_mat = zone_mat(c, r, "wall")
            if ch == ".":
                b = g(zone_mat(c, r, "floor"))
                b.quad((x0, 0, z1), (x1, 0, z1), (x1, 0, z0), (x0, 0, z0), (0, 1, 0),
                       ((x0, -z1), (x1, -z1), (x1, -z0), (x0, -z0)))
            if ch == "c":
                b = g("floor_dirt")
                b.quad((x0, 0, z1), (x1, 0, z1), (x1, 0, z0), (x0, 0, z0), (0, 1, 0),
                       ((x0, -z1), (x1, -z1), (x1, -z0), (x0, -z0)))
            ceil_h = H + (1.6 if (ch == "S" and up) else 0.0)
            b = g(zone_mat(c, r, "ceil"))
            b.quad((x0, ceil_h, z0), (x1, ceil_h, z0), (x1, ceil_h, z1), (x0, ceil_h, z1), (0, -1, 0),
                   ((x0, z0), (x1, z0), (x1, z1), (x0, z1)))
            if ch == "S":
                _stairs(g("steps"), c, r, stair_h, toward, up)
            low = -drop - 0.2 if ch == "S" else 0.0
            top = ceil_h
            for d, (dx, dz) in DIRS.items():
                nb = world.cell(c + dx, r + dz)
                if ch == "c":
                    continue  # kraty rysuje widok osobno
                if nb in SOLID or (nb == "c" and ch != "c"):
                    if nb == "c":
                        continue
                    _wall(g(wall_mat), c, r, d, low, top, H)
                elif ch == "." and nb == "S" and not up:
                    # krawędź biegu schodów w dół: ściana od podłogi w głąb
                    _wall(g("wall_concrete"), c + dx, r + dz, {"N": "S", "S": "N", "E": "W", "W": "E"}[d], -drop - 0.2, 0.0, H)
                elif ch == "S" and nb == "." and up:
                    pass
    return groups


def _wall(b: MeshBuilder, c, r, d, y0, y1, H):
    """Ściana na krawędzi kratki (c, r) od strony d, zwrócona do środka kratki."""
    v0, v1 = y0 / H, y1 / H
    if d == "N":
        b.quad((c, y0, r), (c + 1, y0, r), (c + 1, y1, r), (c, y1, r), (0, 0, 1), ((c, v0), (c + 1, v0), (c + 1, v1), (c, v1)))
    elif d == "S":
        b.quad((c + 1, y0, r + 1), (c, y0, r + 1), (c, y1, r + 1), (c + 1, y1, r + 1), (0, 0, -1),
               ((-c - 1, v0), (-c, v0), (-c, v1), (-c - 1, v1)))
    elif d == "W":
        b.quad((c, y0, r + 1), (c, y0, r), (c, y1, r), (c, y1, r + 1), (1, 0, 0), ((-r - 1, v0), (-r, v0), (-r, v1), (-r - 1, v1)))
    elif d == "E":
        b.quad((c + 1, y0, r), (c + 1, y0, r + 1), (c + 1, y1, r + 1), (c + 1, y1, r), (-1, 0, 0),
               ((r, v0), (r + 1, v0), (r + 1, v1), (r, v1)))


def _stairs(b: MeshBuilder, c, r, stair_h, toward, up, n=4):
    """Stopnie w kratce S: n stopni na metr wzdłuż biegu."""
    for i in range(n):
        f0, f1 = i / n, (i + 1) / n
        h = stair_h(c, r, f1 if up else f0)
        h_next = stair_h(c, r, f1)
        if toward == "E":
            xa, xb = c + f0, c + f1
        else:
            xa, xb = c + 1 - f1, c + 1 - f0
        # stopnica (pozioma)
        b.box(min(xa, xb), h - 0.04, r, max(xa, xb), h, r + 1, tile=1.0, faces="t")
        # podstopnica (pionowa) w stronę schodzącego
        if not up:
            xr = xb if toward == "E" else xa
            nrm = (-1 if toward == "E" else 1, 0, 0)
            if toward == "E":
                b.quad((xr, h_next, r), (xr, h_next, r + 1), (xr, h, r + 1), (xr, h, r), nrm)
            else:
                b.quad((xr, h_next, r + 1), (xr, h_next, r), (xr, h, r), (xr, h, r + 1), nrm)
        else:
            xr = xa if toward == "E" else xb
            prev = stair_h(c, r, f0)
            if toward == "E":
                b.quad((xr, prev, r), (xr, prev, r + 1), (xr, h, r + 1), (xr, h, r), (-1, 0, 0))
            else:
                b.quad((xr, prev, r + 1), (xr, prev, r), (xr, h, r), (xr, h, r + 1), (1, 0, 0))
