"""Widok pokoju 3D: buduje geometrię z World i co klatkę przenosi stan sesji na scenę
(kamera, światła, widoczność obiektów, klatki mebli, Widmo, lustro)."""
import math
import random

from panda3d.core import (BitMask32, Camera, LVecBase4f, OrthographicLens, PerspectiveLens, PTA_LVecBase4f,
                          Texture as PTexture)
from ursina import Entity, Texture, Vec3, Vec4, application, camera, color, destroy, scene

from .. import config as C
from ..world import World, forward
from . import props as P
from . import textures as T
from .meshes import MeshBuilder, level_meshes, quad_mesh
from .shaders import MAX_LIGHTS, entity_shader, glow_shader, unlit_shader, world_shader

MAIN_MASK = BitMask32.bit(0)
MIRROR_MASK = BitMask32.bit(1)
LAMP_COLOR = (1.0, 0.8, 0.55)
MOON = (0.10, 0.13, 0.22)


class RoomView:
    def __init__(self):
        self.root = None
        self.version = -1
        self.props: dict[str, P.Prop] = {}
        self.doors: dict[str, P.Prop] = {}
        self.bulbs: list = []
        self.lights_static: list = []  # (x, y, z, r, rgb, kind)
        self.phosphor: list = []
        self.power_only: list = []
        self.t = 0.0
        self.dark_t = 0.0
        self.flash_dir = Vec3(0, 0, 1)
        self.mirror = None
        self.lp = PTA_LVecBase4f()
        self.lc = PTA_LVecBase4f()
        for _ in range(MAX_LIGHTS):
            self.lp.push_back(LVecBase4f(0, 0, 0, 1))
            self.lc.push_back(LVecBase4f(0, 0, 0, 0))
        scene.set_shader_input("u_lights", self.lp)
        scene.set_shader_input("u_lcolor", self.lc)
        scene.set_shader_input("u_nlights", 0)
        scene.set_shader_input("u_time", 0.0)
        scene.set_shader_input("u_emit", Vec3(0, 0, 0))
        scene.set_shader_input("u_highlight", 0.0)
        scene.set_shader_input("u_alpha_cut", 0.5)
        camera.fov = C.FOV
        camera.clip_plane_near = 0.05
        self._build_entity()

    # --- budowa ---------------------------------------------------------------------------------

    def _build_entity(self):
        atlas = T.SPRITES / "entity.png"
        if atlas.exists():
            from PIL import Image
            tex = Texture(Image.open(atlas).convert("RGBA"))
        else:
            tex = P.tex("white")
        tex.filtering = None
        self.ghost = Entity(model=quad_mesh(0.97, 1.55), texture=tex, shader=entity_shader, double_sided=True)
        self.ghost_glow = Entity(model=quad_mesh(1.6, 2.0, -0.2), texture=P.tex("glow"), shader=glow_shader,
                                 double_sided=True)
        P.blend(self.ghost_glow, True)
        self.ghost.enabled = self.ghost_glow.enabled = False
        # sylwetka gracza (widoczna tylko w lustrze)
        self.body = Entity()
        P.box(self.body, 0.42, 0.75, 0.26, "fabric", (0, 0.8, 0), col=color.rgb(0.2, 0.26, 0.2))
        P.box(self.body, 0.36, 0.8, 0.22, "black", (0, 0.0, 0))
        P.box(self.body, 0.22, 0.24, 0.22, "fabric", (0, 1.55, 0), col=color.rgb(0.7, 0.55, 0.45))
        P.box(self.body, 0.25, 0.1, 0.25, "fabric", (0, 1.76, 0), col=color.rgb(0.45, 0.15, 0.14))
        P.box(self.body, 0.3, 0.12, 0.27, "fabric", (0, 1.38, 0.01), col=color.rgb(0.6, 0.14, 0.12))
        for part in self.body.children:  # odbicie świeci własnym światłem latarki odbitym od lustra
            part.set_shader_input("u_emit", Vec3(0.22, 0.21, 0.19))
        self.body.hide(MAIN_MASK)
        self.ghost_m = Entity(model=quad_mesh(0.97, 1.55), texture=tex, shader=entity_shader, double_sided=True)
        self.ghost_m.hide(MAIN_MASK)
        self.ghost_m.enabled = False
        camera.ui.parent  # noqa: B018 (upewnij się, że UI istnieje)
        application.base.cam.node().setCameraMask(MAIN_MASK)

    def build(self, session) -> None:
        if self.root:
            destroy(self.root)
        self._mirror_teardown()
        w: World = session.world
        self.world = w
        self.root = Entity()
        self.props.clear()
        self.doors.clear()
        self.bulbs.clear()
        self.lights_static.clear()
        self.phosphor.clear()
        self.power_only.clear()
        for name, b in level_meshes(w).items():
            if b.empty:
                continue
            e = Entity(parent=self.root, model=b.mesh(), texture=P.tex(name), shader=world_shader)
            e.set_shader_input("u_alpha_cut", 0.5)
        self._build_cages(w)
        self._build_stair_pit(w)
        g_data = session.content.graffiti
        objs = {o.id: o for o in session.room.objects}
        for oid, pl in w.objects.items():
            obj = objs.get(oid)
            g = {"id": obj.graffiti, "data": g_data.get(obj.graffiti)} if obj and obj.type == "graffiti" else {}
            prop = P.build(pl, g, w.height)
            prop.root.parent = self.root
            self.props[oid] = prop
            if pl.model in ("window", "window_high"):
                self._moon(pl)
            if g and prop.extra.get("style") == "phosphor":
                self.phosphor.append(prop)
        for to, pl in w.doors.items():
            if pl.model.startswith("stairs"):
                continue
            prop = P.build_door(pl, codelock=pl.raw.get("codelock", False))
            prop.root.parent = self.root
            self.doors[to] = prop
        for pl in w.props:
            if pl.spec.mount == "special":
                P.build_special(pl.raw, w.height).parent = self.root
                continue
            prop = P.build(pl, None, w.height)
            prop.root.parent = self.root
            if pl.model == "window":
                self._moon(pl)
        for (lx, lz) in w.lamps:
            self._bulb(lx, lz, w.height)
        for (cx, cy, cz) in w.candles:
            from ..world import Placement
            from ..models import MODELS
            c = P.build(Placement("prop", "candle", "candle", (cx, cy, cz), 0.0, MODELS["candle"]), None)
            c.root.parent = self.root
            self.lights_static.append([cx, cy + 0.25, cz, 3.2, (0.9, 0.5, 0.22), "candle"])
        if "lustro" in w.objects:
            self._mirror_setup(w.objects["lustro"])
        self.version = session.version

    def _moon(self, pl):
        fx, fz = forward(pl.yaw)
        x, y, z = pl.center
        self.lights_static.append([x + fx * 0.9, y - 0.1, z + fz * 0.9, 3.6, MOON, "moon"])

    def _bulb(self, x, z, H):
        P.box(self.root, 0.01, 0.35, 0.01, "black", (x, H - 0.35, z))
        bulb = P.box(self.root, 0.07, 0.1, 0.07, "white", (x, H - 0.45, z), col=color.rgb(0.6, 0.58, 0.5))
        shade = P.box(self.root, 0.32, 0.12, 0.32, "lampshade", (x, H - 0.4, z))
        self.bulbs.append((bulb, shade, x, H - 0.5, z))

    def _build_cages(self, w: World):
        b = MeshBuilder()
        for r in range(w.rows):
            for c in range(w.cols):
                if w.cell(c, r) != "c":
                    continue
                for d, (dx, dz) in {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}.items():
                    nb = w.cell(c + dx, r + dz)
                    if nb == "c" or nb in "# ":
                        continue
                    h = 2.2
                    if d == "N":
                        b.quad((c + 1, 0, r), (c, 0, r), (c, h, r), (c + 1, h, r), (0, 0, -1))
                        b.quad((c, 0, r), (c + 1, 0, r), (c + 1, h, r), (c, h, r), (0, 0, 1))
                    elif d == "S":
                        b.quad((c, 0, r + 1), (c + 1, 0, r + 1), (c + 1, h, r + 1), (c, h, r + 1), (0, 0, 1))
                        b.quad((c + 1, 0, r + 1), (c, 0, r + 1), (c, h, r + 1), (c + 1, h, r + 1), (0, 0, -1))
                    elif d == "W":
                        b.quad((c, 0, r), (c, 0, r + 1), (c, h, r + 1), (c, h, r), (-1, 0, 0))
                        b.quad((c, 0, r + 1), (c, 0, r), (c, h, r), (c, h, r + 1), (1, 0, 0))
                    else:
                        b.quad((c + 1, 0, r + 1), (c + 1, 0, r), (c + 1, h, r), (c + 1, h, r + 1), (1, 0, 0))
                        b.quad((c + 1, 0, r), (c + 1, 0, r + 1), (c + 1, h, r + 1), (c + 1, h, r), (-1, 0, 0))
        if not b.empty:
            uv_fix = []
            for i in range(0, len(b.uv), 4):
                uv_fix += [(0, 0), (1, 0), (1, 1), (0, 1)]
            b.uv = uv_fix
            e = Entity(parent=self.root, model=b.mesh(), texture=P.tex("slats"), shader=world_shader)
            e.set_shader_input("u_alpha_cut", 0.5)

    def _build_stair_pit(self, w: World):
        if not w.stairs or w.stairs.get("dir") != "down":
            return
        for r in range(w.rows):
            for c in range(w.cols):
                if w.cell(c, r) == "S":
                    e = Entity(parent=self.root, model=quad_mesh(1, 1, -0.5), texture=P.tex("black"),
                               position=(c + 0.5, -2.3, r + 0.5), rotation_x=90, shader=unlit_shader)
                    e.color = color.black

    # --- lustro ---------------------------------------------------------------------------------

    def _mirror_setup(self, pl):
        base = application.base
        buf = base.win.makeTextureBuffer("mirror", 256, 352)
        if buf is None:
            return
        buf.setClearColor(Vec4(0, 0, 0, 1))
        cam_np = base.makeCamera(buf)
        cam_np.node().setCameraMask(MIRROR_MASK)
        lens = PerspectiveLens()
        cam_np.node().setLens(lens)
        cam_np.reparentTo(scene)
        tex = buf.getTexture()
        tex.setMinfilter(PTexture.FT_nearest)
        tex.setMagfilter(PTexture.FT_nearest)
        glass = self.props["lustro"].extra.get("glass")
        if glass:
            glass.texture = Texture(tex)
            glass.color = color.rgb(0.85, 0.9, 0.95)
        self.mirror = {"buf": buf, "cam": cam_np, "lens": lens, "pl": pl}

    def _mirror_teardown(self):
        if self.mirror:
            base = application.base
            self.mirror["cam"].removeNode()
            base.graphicsEngine.removeWindow(self.mirror["buf"])
            self.mirror = None

    def _mirror_update(self, session, eye):
        m = self.mirror
        if not m:
            return
        pl = m["pl"]
        nx, nz = forward(pl.yaw)  # normalna lustra (do pokoju)
        mx, my, mz = pl.pos
        mz_front = (mx + nx * pl.spec.d / 2, my, mz + nz * pl.spec.d / 2)
        ex, ey, ez = eye
        dist = (ex - mz_front[0]) * nx + (ez - mz_front[2]) * nz
        if dist <= 0.05:
            m["buf"].setActive(False)
            return
        m["buf"].setActive(True)
        rx, rz = ex - 2 * dist * nx, ez - 2 * dist * nz
        cam = m["cam"]
        cam.setPos(scene, Vec3(rx, ey, rz))
        cam.lookAt(scene, Vec3(rx + nx, ey, rz + nz), Vec3(0, 1, 0))
        # obiektyw poza osią: dokładnie ramka lustra
        tx, tz = nz, -nx  # w prawo patrząc z kamery lustrzanej w stronę pokoju
        ox = (mz_front[0] - rx) * tx + (mz_front[2] - rz) * tz
        oy = mz_front[1] - ey
        w, h = pl.spec.w, pl.spec.h
        lens = m["lens"]
        lens.setNearFar(dist + 0.02, 30)
        lens.setFilmSize(w, h)
        lens.setFocalLength(dist)
        lens.setFilmOffset(ox, oy)

    # --- co klatkę ------------------------------------------------------------------------------

    def update(self, session, dt: float) -> None:
        if session.version != self.version:
            self.build(session)
        self.t += dt
        p = session.player
        st = session.state
        fl = session.flashlight
        power = session.power
        lit = fl.lit

        # kamera
        shake = session.shake * 0.08 + session.entity.proximity * 0.01
        sx = (random.random() - 0.5) * shake
        sy = (random.random() - 0.5) * shake
        eye_y = (1.45 if p.hidden else C.EYE_HEIGHT) + p.bob
        camera.position = Vec3(p.x + sx, eye_y + sy, p.z)
        camera.rotation = Vec3(p.pitch, p.yaw, p.sway * 25)
        if session.gameover:
            camera.rotation = Vec3(p.pitch + min(8, session.gameover["t"] * 10), p.yaw, 4 * math.sin(self.t * 3))
        eye = (p.x, eye_y, p.z)

        # latarka (lekko opóźniona za wzrokiem, z ręki po prawej)
        fwd = camera.forward
        self.flash_dir = self.flash_dir + (fwd - self.flash_dir) * min(1.0, dt * 14)
        hand = camera.position + camera.right * 0.18 - camera.up * 0.22
        inten = fl.intensity if (st.flashlight_on and not fl.dead and fl.forced_off <= 0 and not p.hidden) else 0.0
        scene.set_shader_input("u_flash_pos", Vec3(*hand))
        scene.set_shader_input("u_flash_dir", self.flash_dir.normalized())
        scene.set_shader_input("u_flash", Vec4(inten, math.cos(math.radians(26)), math.cos(math.radians(9)), 10.0))
        # odbite światło latarki: bliska ściana rozjaśnia pokój
        ray = session.world.ray_length(p.x, p.z, p.yaw, 12.0)
        bounce = inten * min(1.0, 1.4 / max(0.4, ray)) * (0.035 + 0.03 * max(0.0, math.cos(math.radians(p.pitch))))

        # światła punktowe
        lights = []
        flick = 1.0
        if session.power_t > 0 and session.power_t < 1.6:
            flick = 0.4 + 0.6 * (random.random() > 0.3)
        if power:
            for bulb, shade, x, y, z in self.bulbs:
                lights.append((x, y, z, 6.0, tuple(c * 1.15 * flick for c in LAMP_COLOR)))
        for x, y, z, r, rgb, kind in self.lights_static:
            k = 1.0
            if kind == "candle":
                k = 0.75 + 0.25 * math.sin(self.t * 11) * math.sin(self.t * 7.3) + random.uniform(-0.05, 0.05)
            if kind == "moon" and power:
                k = 0.4
            lights.append((x, y, z, r, tuple(c * k for c in rgb)))
        dark = not lit and not power
        for prop in self.phosphor:
            if dark:
                x, y, z = prop.root.world_position
                lights.append((x, y, z + 0.0, 1.6, (0.05, 0.16, 0.08)))
        ent = session.entity
        if ent.mode in ("stalk", "chase", "linger", "leave", "glimpse", "caught") and ent.alpha > 0.1:
            lights.append((ent.x, 1.2, ent.z, 2.4, tuple(c * ent.alpha for c in (0.10, 0.13, 0.17))))
        lights.sort(key=lambda l: (l[0] - p.x) ** 2 + (l[2] - p.z) ** 2)
        lights = lights[:MAX_LIGHTS]
        for i in range(MAX_LIGHTS):
            if i < len(lights):
                x, y, z, r, (cr, cg, cb) = lights[i]
                self.lp.setElement(i, LVecBase4f(x, y, z, r))
                self.lc.setElement(i, LVecBase4f(cr, cg, cb, 0))
        scene.set_shader_input("u_lights", self.lp)
        scene.set_shader_input("u_lcolor", self.lc)
        scene.set_shader_input("u_nlights", len(lights))
        for bulb, shade, *_ in self.bulbs:
            bulb.set_shader_input("u_emit", Vec3(6, 5, 3.2) * flick if power else Vec3(0, 0, 0))

        # otoczenie: oczy przyzwyczajają się do ciemności
        if dark:
            self.dark_t = min(8.0, self.dark_t + dt)
        else:
            self.dark_t = max(0.0, self.dark_t - dt * 4)
        adapt = self.dark_t / 8.0
        if power:
            amb = Vec3(0.30, 0.27, 0.22) * flick
            fog = Vec4(0.02, 0.02, 0.02, 0.03)
        else:
            amb = Vec3(0.020, 0.022, 0.032) + Vec3(0.022, 0.026, 0.036) * adapt
            fog = Vec4(0.0, 0.0, 0.0, 0.07)
        amb = amb + Vec3(1.0, 0.92, 0.8) * bounce
        scene.set_shader_input("u_ambient", amb)
        scene.set_shader_input("u_fog", fog)
        scene.set_shader_input("u_time", self.t)

        # obiekty
        flags = st.flags
        target = session.target[1].id if session.target and session.target[0] == "object" else None
        target_door = session.target[1].to if session.target and session.target[0] == "door" else None
        hiding_in = session.hide["obj"].id if session.hide else None
        for obj in session.room.objects:
            prop = self.props.get(obj.id)
            if not prop:
                continue
            present = obj.present(flags)
            if obj.type == "graffiti" and obj.visibility:
                vis = session.visible(obj)
                prop.root.enabled = present
                decal = prop.extra.get("decal")
                if decal:
                    if obj.visibility == "dark":
                        decal.color = color.rgba(1, 1, 1, 1 if vis else 0)
                        decal.enabled = vis
                    else:
                        decal.enabled = vis
                continue
            if obj.type == "pickup" and "item" in prop.extra:
                prop.extra["item"].enabled = present
                prop.root.enabled = True
            else:
                prop.root.enabled = present
            prop.set_frame(obj.frame(flags, hiding_in))
            pulse = 0.5 + 0.5 * math.sin(self.t * 4)
            prop.set_highlight((0.6 + 0.4 * pulse) * min(1.0, session.target_t * 4) if obj.id == target else 0.0)
        for to, prop in self.doors.items():
            prop.set_highlight(0.8 if to == target_door else 0.0)
            prop.set_frame(1 if session.transition and session.transition.get("door")
                           and session.transition["door"].to == to else 0)

        # Widmo
        self._update_ghost(session, eye)
        # lustro
        if self.mirror:
            self._mirror_update(session, eye)
            self.body.enabled = True
            self.body.position = Vec3(p.x, 0, p.z)
            self.body.rotation_y = p.yaw
            haunted = "unease:lustro" in flags and dark
            if haunted:
                fx, fz = forward(p.yaw)
                self.ghost_m.enabled = True
                self.ghost_m.position = Vec3(p.x - fx * 0.75, 0.0, p.z - fz * 0.75)
                self.ghost_m.rotation_y = p.yaw + 180
                self.ghost_m.set_shader_input("u_frame", Vec4(10 / 13, 11 / 13, 0, 0))
                self.ghost_m.set_shader_input("u_alpha", 1.0)
                self.ghost_m.set_shader_input("u_time", self.t)
            else:
                self.ghost_m.enabled = False
        else:
            self.body.enabled = False
            self.ghost_m.enabled = False

    def _update_ghost(self, session, eye):
        ent = session.entity
        vis = ent.mode not in ("none",) and (ent.alpha > 0.01 or ent.mode == "fade")
        self.ghost.enabled = self.ghost_glow.enabled = vis
        if not vis:
            return
        x, z = ent.x, ent.z
        if ent.mode == "caught":
            p = session.player
            fx, fz = forward(p.yaw)
            k = min(1.0, (session.gameover or {"t": 1})["t"] / 0.35)
            x = p.x + fx * (0.95 - 0.35 * k)
            z = p.z + fz * (0.95 - 0.35 * k)
        yaw = math.degrees(math.atan2(eye[0] - x, eye[2] - z))
        self.ghost.position = Vec3(x, 0.0, z)
        self.ghost.rotation_y = yaw
        self.ghost_glow.position = Vec3(x, 0.0, z)
        self.ghost_glow.rotation_y = yaw
        f = ent.frame()
        self.ghost.set_shader_input("u_frame", Vec4(f / 13, (f + 1) / 13, 0, 0))
        alpha = ent.alpha if ent.mode != "fade" else 1.0
        self.ghost.set_shader_input("u_alpha", alpha)
        self.ghost.set_shader_input("u_dissolve", ent.dissolve if ent.mode == "fade" else 0.0)
        self.ghost.set_shader_input("u_dark", 1.0 if ent.mode == "peek" else 0.0)
        self.ghost.set_shader_input("u_time", self.t)
        g = 0.0 if ent.mode == "peek" else 0.22 * alpha
        self.ghost_glow.color = color.rgba(0.45, 0.6, 0.85, g)

    def destroy(self):
        if self.root:
            destroy(self.root)
            self.root = None
        self._mirror_teardown()
        for e in (self.ghost, self.ghost_glow, self.body, self.ghost_m):
            destroy(e)
