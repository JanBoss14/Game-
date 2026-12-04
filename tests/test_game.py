"""Testy gry. Uruchom: python -m pytest tests  (albo: python tests/test_game.py)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from bot import Bot, playthrough  # noqa: E402

from game.engine import assets  # noqa: E402
from game.world.loader import load_content, load_rooms  # noqa: E402


def test_data_is_consistent():
    content = load_content()
    rooms = load_rooms(content)
    assert len(rooms) == 7
    assert len(content.notes) == 10
    assert content.endings["threshold"] <= len(content.notes)


def test_all_text_glyphs_exist_in_font():
    from fontTools.ttLib import TTFont

    cmap = TTFont(str(ROOT / "assets" / "fonts" / "main.ttf")).getBestCmap()
    strings = []

    def walk(v):
        if isinstance(v, str):
            strings.append(v)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    for path in (ROOT / "data").rglob("*.json"):
        walk(json.loads(path.read_text(encoding="utf-8")))
    for path in (ROOT / "game").rglob("*.py"):
        strings += re.findall(r'"([^"\n]*)"', path.read_text(encoding="utf-8"))
    missing = {c for s in strings for c in s if c not in "\n\t" and ord(c) not in cmap}
    assert not missing, f"brak glifów w foncie: {sorted(missing)}"


def test_referenced_sounds_exist_and_are_not_silent():
    import numpy as np
    import pygame

    names = set()
    for path in (ROOT / "game").rglob("*.py"):
        src = path.read_text(encoding="utf-8")
        names |= set(re.findall(r'audio\.(?:play|play_at|loop)\("([a-z0-9_]+)"', src))
        names |= set(re.findall(r'"(ambient_[a-z0-9]+)"', src))
    for path in (ROOT / "data").rglob("*.json"):
        src = path.read_text(encoding="utf-8")
        names |= set(re.findall(r'"(?:sound|name)": "([a-z0-9_]+)"', src))
    rooms = load_rooms()
    names |= {d.sound for r in rooms.values() for d in r.doors} | {r.sound for r in rooms.values()}
    audio_dir = ROOT / "assets" / "audio"
    missing = [n for n in sorted(names) if not any((audio_dir / f"{n}{e}").exists() for e in (".ogg", ".wav"))]
    assert not missing, f"brak plików dźwięku: {missing}"
    pygame.mixer.init(44100, -16, 2, 512)
    for n in sorted(names):
        path = next(p for p in (audio_dir / f"{n}.ogg", audio_dir / f"{n}.wav") if p.exists())
        arr = pygame.sndarray.array(pygame.mixer.Sound(str(path))).astype(np.float32)
        assert np.isfinite(arr).all()
        peak = np.abs(arr).max() / 32768
        assert 0.05 < peak <= 1.0, f"{n}: szczyt {peak:.3f}"


def test_referenced_sprites_exist():
    rooms = load_rooms()
    content = load_content()
    names = {r.bg for r in rooms.values()}
    names |= {d.sprite for r in rooms.values() for d in r.doors}
    names |= {o.sprite for r in rooms.values() for o in r.objects if o.sprite}
    names |= {i.get("icon", f"item_{k}") for k, i in content.items.items()}
    names |= {"player", "entity", "hud_battery", "note_paper", "dialogue_box", "prompt_e", "prop_codelock",
              "title_bg", "ending_good", "ending_bad", "sky_night"}
    missing = sorted(n for n in names if not assets.exists(n))
    assert not missing, f"brak grafik: {missing}"


def test_title_after_gameplay_is_not_black():
    """Regresja: winieta z częściową alfą zaczerniała ekran po powrocie do menu."""
    from game.title_scene import TitleScene

    b = Bot()
    b.wait(1.0)
    b.app.scene = TitleScene(b.app)
    b.tick(120)
    b.app.scene.draw(b.app.screen)
    assert sum(b.app.screen.get_at((240, 200))[:3]) > 20


def test_good_and_bad_endings():
    _, kind = playthrough(good=True)
    assert kind == "good"
    _, kind = playthrough(good=False)
    assert kind == "bad"


def test_darkness_catch_and_checkpoint_retry():
    b = Bot()
    b.st.flags |= {"visited:klatka"}
    b.wait(0.5)
    b.clear_ui()
    b.use("szafa_mieszkanie")
    b.clear_ui()
    b.press("flashlight")
    assert not b.st.flashlight_on
    for _ in range(60 * 40):
        b.tick()
        b.clear_ui()
        if b.sc.gameover:
            break
    assert b.sc.gameover, "Widmo nie złapało gracza w ciemności"
    assert b.st.deaths == 1
    b.wait(4.0)  # najpierw jumpscare (1 s), potem ekran złapania z menu
    b.press("confirm", 3)
    sc = b.app.scene
    assert sc.__class__.__name__ == "PlayScene" and not sc.gameover
    assert b.st.room == "mieszkanie" and b.st.deaths == 1
    assert "battery" in b.st.inventory, "checkpoint powinien pamiętać baterię z szafy"


def test_light_dispels_entity():
    b = Bot()
    b.st.flags |= {"visited:klatka"}
    b.wait(0.3)
    b.clear_ui()
    b.press("flashlight")
    for _ in range(60 * 30):
        b.tick()
        b.clear_ui()
        if b.sc.entity.mode == "stalk" and b.sc.entity.t > 1.5:
            break
    assert b.sc.entity.mode == "stalk"
    before = b.st.battery
    b.press("flashlight", 30)
    assert b.sc.entity.mode == "none"
    assert b.st.battery < before


def test_hiding_saves_player():
    b = Bot()
    b.st.flags |= {"visited:klatka"}
    b.wait(0.3)
    b.clear_ui()
    b.use("szafa_przedpokoj")  # ukryj się
    assert b.sc.hiding.active and not b.st.flashlight_on
    b.sc.entity.chase(b.sc.player, 200)
    seen = set()
    for _ in range(60 * 20):
        b.tick()
        seen.add(b.sc.entity.mode)
        assert not b.sc.gameover, "ukryty gracz nie powinien zostać złapany"
        if b.sc.entity.mode == "none" and "leave" in seen:
            break
    assert "linger" in seen and "leave" in seen
    b.press("hide")
    assert not b.sc.hiding.active and b.st.flashlight_on


def test_wrong_fuse_order_punishes_but_keeps_fuses():
    b = Bot()
    st = b.st
    st.room = "piwnica"
    st.inventory += ["fuse_a", "fuse_b", "fuse_c", "key_7"]
    from game.play_scene import PlayScene
    b.app.scene = PlayScene(b.app)
    b.wait(0.6)
    b.clear_ui()
    b.use("skrzynka")
    for _ in range(3):
        b.press("puzzle_digit_1")
    b.press("interact", 150)
    assert "power_on" not in st.flags
    assert all(f in st.inventory for f in ("fuse_a", "fuse_b", "fuse_c"))
    assert b.sc.entity.mode in ("chase", "fade", "none")


def test_runs_without_any_asset_files(tmp_path, monkeypatch=None):
    """Brak plików w assets/ = prostokąty i cisza, nigdy wyjątek (zasada z CLAUDE.md)."""
    import game.engine.assets as A
    old = A.ASSETS_DIR
    A.ASSETS_DIR = tmp_path
    A.reload()
    try:
        _, kind = playthrough(good=False)
        assert kind == "bad"
    finally:
        A.ASSETS_DIR = old
        A.reload()


if __name__ == "__main__":
    import tempfile

    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            if "tmp_path" in fn.__code__.co_varnames[: fn.__code__.co_argcount]:
                fn(Path(tempfile.mkdtemp()))
            else:
                fn()
            print("OK ", name)
