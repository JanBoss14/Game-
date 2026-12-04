"""Testy wersji 3D (logika, bez okna). Uruchom: python -m pytest tests"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from bot3d import Bot3D, playthrough  # noqa: E402

from game3d import config as C  # noqa: E402
from game3d.models import MODELS, DOOR_MODELS  # noqa: E402
from game3d.session import Session  # noqa: E402
from game3d.world import load_world, room_ids  # noqa: E402


def test_rooms3d_match_2d_rooms():
    s = Session()
    assert set(room_ids()) == set(s.rooms)
    for rid, room in s.rooms.items():
        w = load_world(rid)
        for obj in room.objects:
            assert obj.id in w.objects, f"{rid}: brak rozmieszczenia obiektu {obj.id}"
            assert w.objects[obj.id].model in MODELS, f"{rid}: nieznany model {w.objects[obj.id].model}"
        for door in room.doors:
            assert door.to in w.doors, f"{rid}: brak drzwi do {door.to}"
        for d in w.doors.values():
            assert getattr(d, "model", None) is None or d.model in DOOR_MODELS or d.model.startswith("stairs")


def test_spawns_are_on_free_floor():
    for rid in room_ids():
        w = load_world(rid)
        assert w.spawns, rid
        for name, (x, z, _yaw) in ((n, sp) for n, sp in w.spawns.items()):
            assert not w._blocked(x, z, C.PLAYER_RADIUS), f"{rid}/{name} w ścianie lub meblu"


def test_good_ending_3d():
    bot, kind = playthrough(good=True)
    assert kind == "good"
    assert len(bot.st.notes) >= 9


def test_bad_ending_3d():
    bot, kind = playthrough(good=False)
    assert kind == "bad"


def test_caught_and_retry():
    random.seed(7)
    b = Bot3D()
    b.wait(1.0)
    s = b.s
    s.entity.chase(s.world, s.player, dist=1.5)
    s.state.flashlight_on = False
    for _ in range(60 * 10):
        b.tick()
        if s.gameover:
            break
    assert s.gameover, "Widmo nie złapało gracza w ciemności"
    deaths = b.st.deaths
    b.wait(4.0)  # najpierw jumpscare (1 s), potem ekran złapania z menu
    assert s.gameover["menu"] is not None
    b.retry()
    assert b.st.deaths == deaths and b.s.gameover is None
    b.wait(1.0)
    assert b.s.room.id == s.room.id
