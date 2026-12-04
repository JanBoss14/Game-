"""Modele 3D obiektów i dekoracji złożone z prostych brył; fronty mebli to sprite'y z wersji 2D.

Układ lokalny: przód modelu patrzy w +z. Modele podłogowe mają początek w środku podstawy,
modele ścienne (mount = wall) w swoim środku.
"""
import math

from panda3d.core import ColorBlendAttrib, TransparencyAttrib
from ursina import Entity, Texture, Vec3, color

from ..world import Placement
from . import textures as T
from .meshes import MeshBuilder, box_mesh, quad_mesh
from .shaders import glow_shader, unlit_shader, world_shader

_tex: dict = {}


def tex(name: str) -> Texture:
    if name not in _tex:
        _tex[name] = Texture(T.image(name))
        _tex[name].filtering = None
    return _tex[name]


def spr(name: str, frame: int = 0, fallback: str = "wood") -> Texture:
    key = f"spr:{name}:{frame}"
    if key not in _tex:
        img = T.sprite(name, frame)
        if img is None:
            _tex[key] = tex(fallback)
        else:
            _tex[key] = Texture(img)
            _tex[key].filtering = None
    return _tex[key]


def custom(key: str, img) -> Texture:
    if key not in _tex:
        _tex[key] = Texture(img)
        _tex[key].filtering = None
    return _tex[key]


def part(parent, model, texture, pos=(0, 0, 0), rot=(0, 0, 0), scale=1, col=None, double=False, alpha_cut=0.5,
         shader=None):
    e = Entity(parent=parent, model=model, texture=texture, position=pos, rotation=rot, scale=scale,
               shader=shader or world_shader)
    if col is not None:
        e.color = col
    if double:
        e.double_sided = True
    e.set_shader_input("u_alpha_cut", alpha_cut)
    return e


def box(parent, w, h, d, texture, pos=(0, 0, 0), tile=0.5, col=None, rot=(0, 0, 0)):
    return part(parent, box_mesh(w, h, d, tile), tex(texture) if isinstance(texture, str) else texture, pos, rot, col=col)


def front(parent, w, h, texture, z, y0=0.0, x=0.0, double=False, alpha_cut=0.5):
    e = part(parent, quad_mesh(w, h, y0), texture, (x, 0, z), double=double, alpha_cut=alpha_cut)
    return e


def blend(e, additive=False):
    if additive:
        e.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne, ColorBlendAttrib.OOne))
        e.setDepthWrite(False)
        e.setBin("fixed", 10)
    else:
        e.setTransparency(TransparencyAttrib.MAlpha)
        e.setDepthWrite(False)
        e.setBin("transparent", 0)
    return e


class Prop:
    """Węzeł obiektu: root (Entity) + części do zmiany stanu (frames: lista frontów, glow itd.)."""

    def __init__(self, root: Entity):
        self.root = root
        self.fronts: list = []  # (Entity, sprite_name, w, h) dla klatek 0/1
        self.frame = 0
        self.emit_parts: list = []
        self.extra: dict = {}

    def set_frame(self, frame: int) -> None:
        if frame == self.frame:
            return
        self.frame = frame
        for ent, name in self.fronts:
            ent.texture = spr(name, frame)

    def set_highlight(self, v: float) -> None:
        for e in self.root.children:
            e.set_shader_input("u_highlight", v)
            for c in e.children:
                c.set_shader_input("u_highlight", v)


# --- budowa modeli ---------------------------------------------------------------------------------

def furniture(p: Prop, w, h, d, body_tex, sprite_name, tile=0.5, inset=0.0):
    r = p.root
    box(r, w, h, d - 0.01, body_tex, (0, 0, -0.005), tile)
    f = front(r, w, h, spr(sprite_name, 0, body_tex), d / 2 + 0.002 - inset)
    p.fronts.append((f, sprite_name))
    return f


def build(pl: Placement, graffiti: dict | None = None, room_h: float = 2.6) -> Prop:
    root = Entity(position=Vec3(*pl.pos), rotation_y=pl.yaw)
    p = Prop(root)
    m = pl.model
    s = pl.spec
    w, h, d = s.w, s.h, s.d
    fn = BUILDERS.get(m)
    if fn:
        fn(p, w, h, d, pl, graffiti or {}, room_h)
    else:
        box(root, w, h, d, "wood", (0, 0 if s.mount != "wall" else -h / 2, 0))
    return p


def _wardrobe(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "wood_dark", "prop_wardrobe")
    box(p.root, w + 0.06, 0.05, d + 0.04, "wood_dark", (0, h, 0))


def _closet(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "wood_dark", "prop_closet")


def _dresser(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "wood", "prop_dresser")
    box(p.root, w + 0.04, 0.03, d + 0.03, "wood_dark", (0, h, 0))
    box(p.root, 0.18, 0.25, 0.12, "enamel", (0.32, h + 0.03, -0.05), col=color.rgb(0.75, 0.6, 0.5))  # wazon


def _sink_cabinet(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "enamel", "prop_sink_cabinet")
    box(p.root, w + 0.06, 0.12, d + 0.04, "enamel", (0, h, 0))
    box(p.root, 0.04, 0.16, 0.04, "metal", (0, h + 0.12, -d / 2 + 0.06))
    box(p.root, 0.04, 0.03, 0.14, "metal", (0, h + 0.26, -d / 2 + 0.12))


def _mirror(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w + 0.08, h + 0.08, 0.03, "wood_dark", (0, -h / 2 - 0.04, -d / 2 + 0.015))
    glass = part(r, quad_mesh(w, h, -h / 2), tex("black"), (0, 0, d / 2 + 0.002), shader=unlit_shader)
    p.extra["glass"] = glass
    box(r, w + 0.1, 0.03, 0.1, "enamel", (0, -h / 2 - 0.08, 0.03))


def _radio(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "wood_dark", "prop_radio")
    box(p.root, 0.01, 0.25, 0.01, "metal", (w / 2 - 0.05, h, -0.04), rot=(0, 0, 20))


def _basket(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "wood", (0, 0, 0), 0.3)
    for rot in (0, 90, 180, 270):
        f = part(r, quad_mesh(w if rot in (0, 180) else d, h), spr("prop_basket", 0, "wood"), (0, 0, 0), (0, rot, 0))
        f.z = 0
        f.position = Vec3(math.sin(math.radians(rot)) * (d / 2 + 0.003 if rot in (0, 180) else w / 2 + 0.003), 0,
                          math.cos(math.radians(rot)) * (d / 2 + 0.003 if rot in (0, 180) else w / 2 + 0.003))
        if rot == 0:
            p.fronts.append((f, "prop_basket"))
    box(r, w * 0.8, 0.06, d * 0.8, "sheet", (0, h - 0.04, 0))


def _chest(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "wood_dark", "prop_chest")


def _fusebox(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d - 0.01, "metal", (0, -h / 2, -0.005), 0.3)
    f = front(r, w, h, spr("prop_fusebox", 0, "metal"), d / 2 + 0.002, -h / 2)
    p.fronts.append((f, "prop_fusebox"))
    box(r, 0.05, 1.2, 0.05, "metal", (w / 2 - 0.1, h / 2, -0.04))  # kabel do sufitu


def _mailboxes(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "metal", "prop_mailboxes")


def _curtain(p, w, h, d, pl, g, H):
    r = p.root
    f = front(r, w, h, spr("prop_curtain", 0, "cloth_red"), d / 2 - 0.05, 0.0, double=True)
    p.fronts.append((f, "prop_curtain"))
    box(r, w + 0.2, 0.03, 0.03, "metal", (0, h - 0.02, d / 2 - 0.05))


def _shower(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.12, d, "enamel", (0, 0, 0))
    f = front(r, w, h - 0.15, spr("prop_shower", 0, "sheet"), d / 2, 0.12, double=True)
    p.fronts.append((f, "prop_shower"))
    box(r, w, 0.025, 0.025, "metal", (0, h - 0.02, d / 2))
    box(r, 0.04, 0.6, 0.04, "metal", (0, h - 0.6, -d / 2 + 0.05))
    box(r, 0.16, 0.04, 0.16, "metal", (0, h - 0.62, -d / 2 + 0.12))


def _washer_stack(p, w, h, d, pl, g, H):
    furniture(p, w, h, d, "enamel", "prop_washer_stack")


def _washer(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "enamel", (0, 0, 0))
    front(r, w, h, tex("washer_front"), d / 2 + 0.002)


def _frania(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d - 0.01, "enamel", (0, 0, 0))
    front(r, w, h, spr("obj_frania", 0, "enamel"), d / 2 + 0.002)
    box(r, w * 0.9, 0.04, d * 0.9, "metal", (0, h, 0))


def _cage_gate(p, w, h, d, pl, g, H):
    r = p.root
    r.y = h / 2  # brama stoi na podłodze
    f = front(r, w, h, tex("slats"), 0.0, -h / 2, double=True)
    p.extra["gate"] = f


def _bed(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.3, d, "rust", (0, 0.05, 0))
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(r, 0.04, 0.05, 0.04, "rust", (sx * (w / 2 - 0.03), 0, sz * (d / 2 - 0.03)))
    box(r, 0.05, 0.8, d, "rust", (w / 2 - 0.025, 0, 0))
    box(r, 0.05, 0.6, d, "rust", (-w / 2 + 0.025, 0, 0))
    box(r, w - 0.1, 0.12, d - 0.06, "sheet", (0, 0.35, 0))
    box(r, 0.4, 0.1, d * 0.7, "sheet", (w / 2 - 0.28, 0.47, 0))
    box(r, w * 0.62, 0.08, d - 0.02, "fabric", (-0.15, 0.47, 0))
    lump = box(r, 0.7, 0.22, 0.42, "fabric", (0.12, 0.5, 0.0))  # ktoś pod kocem
    p.extra["lump"] = lump


def _wall_sprite(name, fallback="paper"):
    def fn(p, w, h, d, pl, g, H):
        r = p.root
        img = T.sprite(name)
        if img is None:
            img = T.image(fallback)
        front(r, w, h, custom(f"spr:{name}", img), d / 2 - 0.004, -h / 2)
    return fn


def _meter(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d - 0.01, "metal", (0, -h / 2, -0.005), 0.3)
    img = T.sprite("obj_licznik")
    front(r, w * 0.9, h * 0.9, custom("spr:obj_licznik", img) if img else tex("metal"), d / 2 + 0.002, -h * 0.45)


def _window(p, w, h, d, pl, g, H):
    r = p.root
    back = -d / 2 + 0.01
    sky = part(r, quad_mesh(w, h, -h / 2), tex("snow_scene"), (0, 0, back), shader=unlit_shader)
    sky.color = color.rgb(0.55, 0.6, 0.75)
    p.extra["sky"] = sky
    t = 0.06
    for x in (-w / 2 + t / 2, 0.0, w / 2 - t / 2):
        box(r, t, h, d * 0.6, "enamel", (x, -h / 2, -d * 0.1), col=color.rgb(0.8, 0.8, 0.76))
    for y in (-h / 2, -0.02 + h * 0.18, h / 2 - t):
        box(r, w, t, d * 0.6, "enamel", (0, y, -d * 0.1), col=color.rgb(0.8, 0.8, 0.76))
    box(r, w + 0.16, 0.04, d + 0.06, "enamel", (0, -h / 2 - 0.04, 0.03), col=color.rgb(0.75, 0.75, 0.72))
    fr = part(r, quad_mesh(w - 0.02, h - 0.02, -h / 2 + 0.01), tex("frost"), (0, 0, d * 0.15), alpha_cut=0.01,
              shader=unlit_shader)
    fr.color = color.rgba(0.6, 0.66, 0.78, 0.55)
    blend(fr)
    p.extra["frost"] = fr


def _graffiti(p, w, h, d, pl, g, H):
    r = p.root
    gid = g.get("id")
    data = g.get("data") or {}
    text = data.get("ru", "?")
    if data.get("phosphor"):
        style = "phosphor"
    elif "Kreda" in data.get("comment", ""):
        style = "chalk"
    elif "świeży" in data.get("comment", ""):
        style = "fresh"
    else:
        style = "paint"
    img = T.graffiti(text, style, 22 if style != "fresh" else 30)
    aspect = img.width / img.height
    gw = min(w, h * aspect * 1.6)
    gh = gw / aspect
    e = part(r, quad_mesh(gw, gh, -gh / 2), custom(f"graf:{gid}:{style}", img), (0, 0, d / 2), alpha_cut=0.04,
             shader=unlit_shader if style == "phosphor" else None)
    if style != "phosphor":
        e.set_shader_input("u_alpha_cut", 0.25)
    else:
        blend(e, additive=True)
    p.extra["style"] = style
    p.extra["decal"] = e


def _note_flat(p, w, h, d, pl, g, H):
    e = part(p.root, quad_mesh(w, d, -d / 2), tex("paper"), (0, 0.004, 0), (90, 0, 0))
    p.extra["paper"] = e


def _note_wall(p, w, h, d, pl, g, H):
    part(p.root, quad_mesh(w, h, -h / 2), tex("paper"), (0, 0, d / 2))


def _notebook(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "fabric", (0, 0, 0), col=color.rgb(0.5, 0.3, 0.25))
    part(r, quad_mesh(w * 0.9, d * 0.9, -d * 0.45), tex("paper"), (0, h + 0.002, 0), (90, 0, 0))


def _mug(p, w, h, d, pl, g, H):
    box(p.root, w, h, d, "enamel", (0, 0, 0), col=color.rgb(0.85, 0.75, 0.6))
    box(p.root, 0.02, 0.05, 0.02, "enamel", (w / 2 + 0.01, 0.03, 0), col=color.rgb(0.85, 0.75, 0.6))


def _phone(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h * 0.6, d, "metal", (0, 0, 0), col=color.rgb(0.25, 0.32, 0.26))
    box(r, w * 1.1, 0.04, 0.06, "metal", (0, h * 0.6, 0), col=color.rgb(0.2, 0.26, 0.2))
    part(r, quad_mesh(0.09, 0.09, -0.045), tex("clock_face"), (0, h * 0.6 + 0.002, 0.04), (90, 0, 0))


def _drain(p, w, h, d, pl, g, H):
    r = p.root
    part(r, quad_mesh(w, d, -d / 2), tex("grate"), (0, 0.003, 0), (90, 0, 0))
    fuse = box(r, 0.07, 0.03, 0.12, "enamel", (0.03, -0.01, 0.02), col=color.rgb(0.3, 0.45, 0.95))
    p.extra["item"] = fuse


DOOR_SPRITES = {"door": "prop_door", "door_4": "prop_door_4", "door_ajar": "prop_door_ajar",
                "door_metal": "prop_door_metal", "door7": "prop_door7", "door_bath": "prop_door"}


def build_door(pl: Placement, codelock: bool = False) -> Prop:
    root = Entity(position=Vec3(*pl.pos), rotation_y=pl.yaw)
    p = Prop(root)
    w, h = 0.92, 2.05
    name = DOOR_SPRITES.get(pl.model, "prop_door")
    frame_tex = "metal" if pl.model in ("door_metal", "door7") else "wood_dark"
    y0 = -h / 2
    box(root, 0.08, h + 0.08, 0.09, frame_tex, (-w / 2 - 0.04, y0, 0))
    box(root, 0.08, h + 0.08, 0.09, frame_tex, (w / 2 + 0.04, y0, 0))
    box(root, w + 0.16, 0.08, 0.09, frame_tex, (0, y0 + h, 0))
    f = front(root, w, h, spr(name, 0, frame_tex), 0.0, y0)
    p.fronts.append((f, name))
    if codelock:
        img = T.sprite("prop_codelock")
        front(root, 0.16, 0.24, custom("spr:prop_codelock", img) if img else tex("metal"), 0.01, 0.0, x=w / 2 + 0.25)
    return p


# --- dekoracje -----------------------------------------------------------------------------------

def _table(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.04, d, "wood", (0, h - 0.04, 0))
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(r, 0.05, h - 0.04, 0.05, "wood_dark", (sx * (w / 2 - 0.06), 0, sz * (d / 2 - 0.06)))
    part(r, quad_mesh(w * 0.9, d * 0.8, -d * 0.4), tex("sheet"), (0, h + 0.002, 0), (90, 0, 0), col=color.rgb(0.9, 0.86, 0.78))


def _kitchen_table(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.04, d, "enamel", (0, h - 0.04, 0), col=color.rgb(0.7, 0.75, 0.8))
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(r, 0.04, h - 0.04, 0.04, "metal", (sx * (w / 2 - 0.05), 0, sz * (d / 2 - 0.05)))


def _chair(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.04, d, "wood", (0, 0.44, 0))
    box(r, w, 0.45, 0.04, "wood", (0, 0.48, -d / 2 + 0.02))
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(r, 0.04, 0.44, 0.04, "wood_dark", (sx * (w / 2 - 0.04), 0, sz * (d / 2 - 0.04)))


def _stool(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.04, d, "wood", (0, h - 0.04, 0))
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(r, 0.03, h - 0.04, 0.03, "metal", (sx * (w / 2 - 0.04), 0, sz * (d / 2 - 0.04)))


def _tv_stand(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "wood_dark", (0, 0, 0))
    box(r, w * 0.9, 0.01, 0.01, "wood", (0, h * 0.5, d / 2))
    box(r, 0.01, h * 0.9, 0.01, "wood", (0, h * 0.05, d / 2))


def _sofa(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.4, d, "fabric", (0, 0, 0))
    box(r, w, 0.45, 0.2, "fabric", (0, 0.4, -d / 2 + 0.1))
    for sx in (-1, 1):
        box(r, 0.15, 0.25, d, "fabric", (sx * (w / 2 - 0.075), 0.4, 0))
    box(r, 0.5, 0.15, 0.35, "sheet", (-w / 2 + 0.45, 0.4, -0.1))  # poduszka
    box(r, w * 0.5, 0.05, d * 0.7, "fabric", (0.2, 0.4, 0.05), col=color.rgb(0.6, 0.35, 0.3))  # koc


def _armchair(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.42, d, "fabric", (0, 0, 0), col=color.rgb(0.75, 0.6, 0.5))
    box(r, w, 0.45, 0.18, "fabric", (0, 0.42, -d / 2 + 0.09), col=color.rgb(0.75, 0.6, 0.5))
    for sx in (-1, 1):
        box(r, 0.14, 0.2, d, "fabric", (sx * (w / 2 - 0.07), 0.42, 0), col=color.rgb(0.75, 0.6, 0.5))


def _rug_floor(p, w, h, d, pl, g, H):
    part(p.root, quad_mesh(w, d, -d / 2), tex("rug"), (0, 0.003, 0), (90, 0, 0))


def _wall_rug(p, w, h, d, pl, g, H):
    part(p.root, quad_mesh(w, h, -h / 2), tex("rug"), (0, 0, d / 2))


def _fridge(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "enamel", (0, 0, 0))
    box(r, w * 0.98, 0.01, 0.01, "metal", (0, h * 0.62, d / 2))
    box(r, 0.03, 0.3, 0.04, "metal", (w / 2 - 0.08, h * 0.68, d / 2 + 0.02))
    box(r, 0.14, 0.04, 0.02, "metal", (0, h - 0.12, d / 2 + 0.005), col=color.rgb(0.6, 0.2, 0.2))


def _counter(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h - 0.04, d, "enamel", (0, 0, 0), col=color.rgb(0.75, 0.78, 0.72))
    box(r, w + 0.02, 0.04, d + 0.02, "wood", (0, h - 0.04, 0))
    box(r, 0.45, 0.1, 0.35, "metal", (0.15, h - 0.08, 0.0))  # zlew
    for x in (-0.25, 0.25):
        box(r, 0.01, h * 0.8, 0.01, "metal", (x, 0.05, d / 2))


def _stove(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "enamel", (0, 0, 0))
    box(r, w * 0.8, h * 0.45, 0.01, "black", (0, 0.15, d / 2 + 0.003))
    for x in (-0.13, 0.13):
        for z in (-0.13, 0.13):
            box(r, 0.16, 0.015, 0.16, "black", (x, h, z))
    box(r, 0.4, 0.2, 0.25, "metal", (0.1, h, 0.0))  # garnek


def _coat_rack(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.06, 0.04, "wood_dark", (0, h - 0.2, -d / 2 + 0.02))
    for i, x in enumerate((-0.25, 0.05, 0.28)):
        box(r, 0.34, 0.95, 0.2, "fabric", (x, h - 1.2, -d / 2 + 0.12),
            col=[color.rgb(0.3, 0.3, 0.35), color.rgb(0.5, 0.2, 0.2), color.rgb(0.35, 0.3, 0.25)][i])


def _shoe_rack(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "wood", (0, 0, 0))
    for x in (-0.25, 0.0, 0.25):
        box(r, 0.1, 0.08, 0.25, "black", (x, h, 0))


def _radiator(p, w, h, d, pl, g, H):
    r = p.root
    for i in range(10):
        box(r, 0.05, h, d, "metal", (-w / 2 + 0.04 + i * (w - 0.08) / 9, -h / 2, 0), col=color.rgb(0.85, 0.85, 0.8))
    box(r, w, 0.03, 0.03, "metal", (0, -h / 2 + 0.05, 0))


def _clock(p, w, h, d, pl, g, H):
    part(p.root, quad_mesh(w, h, -h / 2), tex("clock_face"), (0, 0, d / 2), alpha_cut=0.5)


def _pipe_v(p, w, h, d, pl, g, H):
    p.root.y = 0
    box(p.root, w, H, d, "rust", (0, 0, 0))


def _plant_dead(p, w, h, d, pl, g, H):
    r = p.root
    box(r, 0.3, 0.3, 0.3, "enamel", (0, 0, 0), col=color.rgb(0.6, 0.35, 0.25))
    box(r, 0.02, 0.6, 0.02, "wood_dark", (0, 0.3, 0))
    box(r, 0.25, 0.02, 0.02, "wood_dark", (0, 0.65, 0), rot=(0, 0, 30))


def _phone_stand(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.04, d, "wood_dark", (0, h - 0.04, 0))
    box(r, w * 0.9, 0.04, d * 0.9, "wood_dark", (0, 0.25, 0))
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(r, 0.03, h, 0.03, "wood_dark", (sx * (w / 2 - 0.04), 0, sz * (d / 2 - 0.04)))


def _wall_unit(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "wood_dark", (0, 0, 0))
    for x in (-w / 3, 0, w / 3):
        box(r, w / 3 - 0.06, 0.5, 0.01, "glass", (x, 1.2, d / 2 + 0.004), col=color.rgb(0.3, 0.35, 0.38))
        box(r, w / 3 - 0.06, 0.65, 0.01, "wood", (x, 0.1, d / 2 + 0.004))
    for x in (-0.7, -0.5, 0.4, 0.55, 0.7):
        box(r, 0.12, 0.18, 0.08, "enamel", (x, 1.25, d / 2 - 0.1), col=color.rgb(0.8, 0.75, 0.6))  # kryształy
    box(r, w, 0.02, 0.02, "wood", (0, 0.85, d / 2 + 0.005))


def _icon(p, w, h, d, pl, g, H):
    part(p.root, quad_mesh(w, h, -h / 2), tex("icon"), (0, 0, d / 2))


def _toilet(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w * 0.7, 0.4, d * 0.6, "enamel", (0, 0, 0.05))
    box(r, w, 0.06, d * 0.7, "enamel", (0, 0.4, 0.08))
    box(r, w, 0.35, 0.18, "enamel", (0, 0.45, -d / 2 + 0.09))
    box(r, 0.03, 1.2, 0.03, "metal", (0.1, 0.8, -d / 2 + 0.05))


def _towel(p, w, h, d, pl, g, H):
    part(p.root, quad_mesh(w, h, -h / 2), tex("sheet"), (0, 0, d / 2), col=color.rgb(0.55, 0.65, 0.75))


def _sink_big(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, 0.3, d, "enamel", (0, h - 0.3, 0))
    for sx in (-1, 1):
        box(r, 0.05, h - 0.3, 0.05, "metal", (sx * (w / 2 - 0.08), 0, 0))
    box(r, 0.04, 0.3, 0.04, "metal", (0, h, -d / 2 + 0.05))


def _bucket(p, w, h, d, pl, g, H):
    box(p.root, w, h, d, "metal", (0, 0, 0), col=color.rgb(0.7, 0.72, 0.75))


def _crates(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h * 0.5, d, "wood", (0, 0, 0), 0.3)
    box(r, w * 0.7, h * 0.4, d * 0.8, "wood", (0.08, h * 0.5, 0.0), 0.3, rot=(0, 12, 0))
    box(r, 0.25, 0.3, 0.25, "enamel", (-w / 2 + 0.2, h * 0.5, 0.1), col=color.rgb(0.5, 0.55, 0.4))


def _jars_shelf(p, w, h, d, pl, g, H):
    r = p.root
    for y in (0.0, 0.6, 1.2, 1.75):
        box(r, w, 0.04, d, "wood", (0, y, 0))
    for sx in (-1, 1):
        box(r, 0.04, h, d, "wood_dark", (sx * (w / 2 - 0.02), 0, 0))
    for row, y in enumerate((0.04, 0.64, 1.24)):
        for i in range(5):
            box(r, 0.12, 0.18, 0.12, "glass", (-w / 2 + 0.15 + i * 0.22, y, 0.0),
                col=color.rgb(0.7, 0.6 - row * 0.1, 0.25))


def _bike(p, w, h, d, pl, g, H):
    r = p.root
    for x in (-w / 2 + 0.33, w / 2 - 0.33):
        box(r, 0.6, 0.6, 0.03, "black", (x, 0.05, 0))
    box(r, w * 0.6, 0.04, 0.04, "rust", (0, 0.55, 0), rot=(0, 0, 10))
    box(r, 0.04, 0.4, 0.04, "rust", (0.3, 0.5, 0))


def _toys(p, w, h, d, pl, g, H):
    r = p.root
    box(r, 0.25, 0.3, 0.18, "fabric", (0, 0, 0), col=color.rgb(0.6, 0.45, 0.3))  # miś
    box(r, 0.16, 0.14, 0.14, "fabric", (0, 0.3, 0), col=color.rgb(0.6, 0.45, 0.3))
    for i, c in enumerate((color.rgb(0.7, 0.2, 0.2), color.rgb(0.2, 0.4, 0.7), color.rgb(0.8, 0.7, 0.2))):
        box(r, 0.08, 0.08, 0.08, "wood", (0.25 + i * 0.1, 0, 0.15 - i * 0.05), col=c)


def _chalk_circle(p, w, h, d, pl, g, H):
    e = part(p.root, quad_mesh(w, d, -d / 2), tex("chalk_ring"), (0, 0.003, 0), (90, 0, 0), alpha_cut=0.1)
    p.extra["decal"] = e


def _sheet(p, w, h, d, pl, g, H):
    r = p.root
    f = part(r, quad_mesh(w, h, 2.35 - h), tex("sheet"), (0, 0, 0), double=True)
    p.extra["cloth"] = f


def _candle(p, w, h, d, pl, g, H):
    r = p.root
    box(r, w, h, d, "enamel", (0, 0, 0), col=color.rgb(0.9, 0.86, 0.75))
    flame = part(r, quad_mesh(0.05, 0.08, -0.04), tex("glow"), (0, h + 0.05, 0), shader=unlit_shader, alpha_cut=0.01)
    flame.color = color.rgba(1, 0.75, 0.35, 1)
    flame.billboard = True
    blend(flame, True)
    p.extra["flame"] = flame


BUILDERS = {
    "wardrobe": _wardrobe, "closet": _closet, "dresser": _dresser, "sink_cabinet": _sink_cabinet,
    "mirror": _mirror, "radio": _radio, "basket": _basket, "chest": _chest, "fusebox": _fusebox,
    "mailboxes": _mailboxes, "curtain": _curtain, "shower": _shower, "washer_stack": _washer_stack,
    "washer": _washer, "frania": _frania, "cage_gate": _cage_gate, "bed": _bed,
    "photo": _wall_sprite("obj_zdjecie"), "notice": _wall_sprite("obj_ogloszenie"),
    "calendar": _wall_sprite("prop_calendar"), "meter": _meter, "notches": _wall_sprite("obj_naciecia"),
    "drawings": _wall_sprite("obj_rysunki"), "window": _window, "window_high": _window, "graffiti": _graffiti,
    "note_flat": _note_flat, "note_wall": _note_wall, "notebook": _notebook, "mug": _mug, "phone": _phone,
    "drain": _drain, "table": _table, "kitchen_table": _kitchen_table, "chair": _chair, "stool": _stool,
    "tv_stand": _tv_stand, "sofa": _sofa, "armchair": _armchair, "rug_floor": _rug_floor, "wall_rug": _wall_rug,
    "fridge": _fridge, "counter": _counter, "stove": _stove, "coat_rack": _coat_rack, "shoe_rack": _shoe_rack,
    "radiator": _radiator, "clock": _clock, "pipe_v": _pipe_v, "plant_dead": _plant_dead,
    "phone_stand": _phone_stand, "wall_unit": _wall_unit, "icon": _icon, "toilet": _toilet, "towel": _towel,
    "sink_big": _sink_big, "bucket": _bucket, "crates": _crates, "jars_shelf": _jars_shelf, "bike": _bike,
    "toys": _toys, "chalk_circle": _chalk_circle, "sheet": _sheet, "candle": _candle,
}


def build_special(raw: dict, room_h: float) -> Entity:
    """Poręcz, sznur na pranie, rury poziome (od punktu do punktu)."""
    root = Entity()
    m = raw["model"]
    (x0, z0), (x1, z1) = raw["from"], raw["to"]
    if m == "railing":
        side = raw.get("wall", "N")
        zz = z0 + (0.0 if side == "N" else 1.0)
        ln = x1 - x0
        n = max(2, int(ln / 0.15))
        for i in range(n + 1):
            box(root, 0.025, 0.9, 0.025, "metal", (x0 + ln * i / n, 0, zz), col=color.rgb(0.25, 0.25, 0.22))
        box(root, ln + 0.05, 0.05, 0.07, "wood_dark", (x0 + ln / 2, 0.9, zz))
        return root
    length = math.hypot(x1 - x0, z1 - z0)
    ang = math.degrees(math.atan2(x1 - x0, z1 - z0))
    mid = ((x0 + x1) / 2, (z0 + z1) / 2)
    if m == "clothesline":
        e = box(root, 0.012, 0.012, length, "white", (mid[0], 2.35, mid[1]), col=color.rgb(0.6, 0.6, 0.55))
        e.rotation_y = ang
    elif m == "pipe_h":
        e = box(root, 0.09, 0.09, length, "rust", (mid[0], raw.get("h", 2.3), mid[1]))
        e.rotation_y = ang
    return root
