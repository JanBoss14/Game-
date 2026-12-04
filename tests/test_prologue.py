"""Testy prologu filmowego. Uruchom: python -m pytest tests"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from bot import Bot  # noqa: E402

from game.engine import assets  # noqa: E402
from game.intro_scene import IntroScene  # noqa: E402
from game.prologue_scene import Film, PrologueScene, load_prologue  # noqa: E402


def test_prologue_data_is_consistent():
    data = load_prologue()
    film = Film(data)
    kinds = {"city", "blocks", "bus", "image", "title"}
    for shot in data["shots"]:
        assert shot["kind"] in kinds, shot["id"]
        for sub in shot.get("subs", []):
            assert 0 <= sub[0] < sub[1] <= shot["dur"], (shot["id"], sub)
        for cue in shot.get("sounds", []):
            assert 0 <= cue[0] <= shot["dur"], (shot["id"], cue)
            assert (ROOT / "assets" / "audio" / f"{cue[1]}.ogg").exists(), cue[1]
        if shot["kind"] == "image":
            assert assets.exists(shot["image"]), shot["image"]
            g = shot.get("ghost")
            if g:  # Widmo widać tylko w ciemności
                dark = [(a, b) for a, b in shot.get("dark", [])]
                if "lamp_off" in shot:
                    dark.append((shot["lamp_off"], shot["dur"]))
                assert any(a <= g["when"][0] and g["when"][1] <= b for a, b in dark), shot["id"]
    assert 60 < film.duration < 150


def test_prologue_frames_render_without_errors():
    b = Bot()
    film = Film()
    t = 0.0
    while t < film.duration:
        film.draw(b.app.screen, t)
        t += 0.7


def test_prologue_plays_through_to_intro():
    b = Bot()
    b.app.scene = PrologueScene(b.app)
    for _ in range(80):  # E przewija ujęcia
        b.press("confirm", 3)
        if isinstance(b.app.scene, IntroScene):
            break
    b.tick(120)
    assert isinstance(b.app.scene, IntroScene)


def test_prologue_escape_skips_to_intro():
    b = Bot()
    b.app.scene = PrologueScene(b.app)
    b.tick(30)
    b.app.scene.on_escape()
    b.tick(90)
    assert isinstance(b.app.scene, IntroScene)
