"""Zasłużone jumpscare'y: tylko po działaniu gracza i w ciemności. Uruchom: python -m pytest tests"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from bot import Bot  # noqa: E402
from bot3d import Bot3D  # noqa: E402

from game.engine import assets  # noqa: E402
from game.mechanics.jumpscare import Jumpscare, load_jumpscares  # noqa: E402


def test_jumpscare_data_and_assets():
    data = load_jumpscares()
    assert assets.exists(data["image"])
    for kind in ("caught", "mirror", "fuse"):
        cfg = data[kind]
        assert (ROOT / "assets" / "audio" / f"{cfg['sound']}.ogg").exists()
        assert 0 < cfg["lunge"] < cfg["dur"] <= 1.5


def test_once_flag_and_timing():
    flags = set()
    s = Jumpscare()
    assert s.trigger("mirror", flags) and s.active and "scare:mirror" in flags
    for _ in range(120):
        s.update(1 / 60)
    assert not s.active
    assert not s.trigger("mirror", flags), "lustro straszy tylko raz na grę"
    assert s.trigger("caught", flags) and s.trigger("caught", flags), "złapanie straszy zawsze"
    assert not s.trigger("nie_ma_takiego")


def _go_to_mirror_2d(b):
    sc = b.sc
    sc._enter(next(d for r in sc.rooms.values() for d in r.doors if d.to == "lazienka"))
    b.tick(120)
    b.clear_ui()
    return next(o for o in sc.room.objects if o.type == "mirror")


def test_mirror_scare_only_in_darkness_2d():
    b = Bot()
    b.wait(0.5)
    b.clear_ui()
    mirror = _go_to_mirror_2d(b)
    b.st.flashlight_on = True
    b.sc._use_object(mirror)
    assert not b.sc.scare.active, "przy zapalonej latarce lustro nie straszy"
    b.clear_ui()
    b.st.flashlight_on = False
    b.tick(2)
    b.sc._use_object(mirror)
    assert b.sc.scare.active and b.sc.scare.kind == "mirror"
    x = b.sc.player.x
    b.app.input.hold("right", True)
    b.tick(20)
    b.app.input.hold("right", False)
    assert b.sc.player.x == x, "w trakcie jumpscare'a gra stoi"
    b.tick(60)
    assert not b.sc.scare.active


def test_caught_shows_face_before_gameover_3d():
    b = Bot3D()
    b.wait(0.5)
    s = b.s
    s._caught()
    assert s.scare.active and s.scare.kind == "caught" and s.gameover["t"] < 0
    b.wait(1.2)
    assert not s.scare.active and s.gameover["t"] > 0
