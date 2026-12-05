"""Testy filmu końcowego. Uruchom: python -m pytest tests"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from bot import Bot  # noqa: E402

from game.ending_film_scene import EndingFilmScene, load_ending_film  # noqa: E402
from game.title_scene import TitleScene  # noqa: E402

DT = 1 / 20
LINE_TYPES = {"thought", "say", "caption", "pause"}


def run(b, scene, sec, until=None):
    for _ in range(int(sec / DT)):
        b.app.tick(DT, [])
        if until and until(b.app.scene):
            return True
    return False


def test_film_data_is_consistent():
    film = load_ending_film()
    assert film["shots"] and film["credits"]
    for shot in film["shots"]:
        n = len(shot.get("lines", []))
        for line in shot.get("lines", []):
            assert line.get("type", "thought") in LINE_TYPES, (shot["id"], line)
            if line.get("type") == "say":
                assert line.get("who"), (shot["id"], line)
        actors = {a["id"] for a in shot.get("actors", [])}
        props = {p["id"] for p in shot.get("props", [])}
        for cue in shot.get("sfx", []) + shot.get("events", []):
            assert cue.get("at_line", 0) <= n, (shot["id"], cue)
        for ev in shot.get("events", []):
            if ev["id"] == "walk":
                assert ev["actor"] in actors, (shot["id"], ev)
            if ev["id"] == "frame":
                assert ev["prop"] in props, (shot["id"], ev)


def test_film_plays_alone_to_credits_and_title():
    b = Bot()
    b.app.scene = EndingFilmScene(b.app)
    seen = set()
    assert run(b, None, 300, until=lambda sc: seen.add(getattr(sc, "phase", None)) or isinstance(sc, TitleScene))
    assert {"film", "credits", "out"} <= seen


def test_enter_advances_lines():
    b = Bot()
    sc = EndingFilmScene(b.app)
    b.app.scene = sc
    for _ in range(1200):
        b.app.input.press("confirm")
        b.app.tick(DT, [])
        if sc.phase != "film":
            break
    assert sc.phase == "credits"


def test_holding_escape_skips_film_then_credits():
    b = Bot()
    sc = EndingFilmScene(b.app)
    b.app.scene = sc
    run(b, None, 2.0)
    b.app.input.hold("quit")
    run(b, None, 0.6)
    assert sc.phase == "film"  # krótkie wciśnięcie nie pomija
    run(b, None, 0.6)
    assert sc.phase == "credits"
    b.app.input.hold("quit", False)
    run(b, None, 0.2)
    b.app.input.hold("quit")
    assert run(b, None, 6.0, until=lambda s: isinstance(s, TitleScene))
    b.app.input.hold("quit", False)


def test_film_runs_without_any_asset_files(tmp_path):
    """Bez grafik i dźwięków: prostokąty zastępcze i cisza, film dochodzi do końca."""
    import game.engine.assets as A
    old = A.ASSETS_DIR
    A.ASSETS_DIR = tmp_path
    A.reload()
    try:
        b = Bot()
        b.app.scene = EndingFilmScene(b.app)
        assert run(b, None, 300, until=lambda sc: isinstance(sc, TitleScene))
    finally:
        A.ASSETS_DIR = old
        A.reload()
