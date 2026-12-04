"""Nagrywa trzy jumpscare'y z prawdziwej gry 2D do jednego pliku MP4 z dźwiękiem. Wymaga ffmpeg.

    python tools/render_jumpscares.py                     # jumpscare.mp4, 1920x1080, 30 kl./s
    python tools/render_jumpscares.py film.mp4 --scale 2  # 960x540

Każda scena to zwykła rozgrywka (PlayScene) sterowana skryptem: złapanie przez Widmo na klatce,
lustro po ciemku w łazience, przepięcie przy złej kolejności bezpieczników w piwnicy. Dźwięki są
podsłuchiwane z gry (audio.play / audio.loop) i składane tak jak w tools/render_prologue.py.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from render_prologue import RATE, soundtrack  # noqa: E402

FPS = 30
DT = 1 / FPS


class Recorder:
    """Zbiera klatki i dźwięki; czas biegnie razem z klatkami."""

    def __init__(self, app):
        from game.engine import audio
        self.app = app
        self.frames: list[bytes] = []
        self.cues: list[tuple] = []
        self.t = 0.0
        audio.play = lambda name, volume=1.0, pan=0.0, maxtime=0: self.cues.append((self.t, name, volume, False, 1.0))
        audio.play_at = lambda name, wx, cx, volume=1.0: self.cues.append((self.t, name, volume, False, 1.0))
        audio.loop = lambda name, target, fade=1.0: self.cues.append((self.t, name, target, True, fade))

    def run(self, seconds: float, until=None) -> None:
        for _ in range(int(seconds * FPS)):
            if until and until():
                return
            self.app.tick(DT, [])
            self.frames.append(pygame.image.tobytes(self.app.screen, "RGB"))
            self.t += DT

    def card(self, title: str, sub: str, seconds: float = 1.6) -> None:
        from game.engine import assets
        from game.engine.config import HEIGHT, WIDTH
        surf = pygame.Surface((WIDTH, HEIGHT))
        for i in range(int(seconds * FPS)):
            a = min(1.0, i / 8, (seconds * FPS - i) / 8)
            surf.fill((0, 0, 0))
            for img, y in ((assets.text(title, (226, 220, 206), 20), 112), (assets.text(sub, (140, 136, 128), 10), 142)):
                img = img.copy()
                img.set_alpha(int(255 * a))
                surf.blit(img, (WIDTH // 2 - img.get_width() // 2, y))
            self.frames.append(pygame.image.tobytes(surf, "RGB"))
            self.t += DT
        for name in {c[1] for c in self.cues if c[3]}:  # cisza między scenami
            self.cues.append((self.t - seconds, name, 0.0, True, 0.4))


def new_scene(app, room: str):
    from game.play_scene import PlayScene
    app.new_game()
    app.state.flags |= {"tip:dark", "tip:hide", "visited:mieszkanie"}
    sc = PlayScene(app)
    app.scene = sc
    if room != sc.room.id:
        sc._enter(next(d for r in sc.rooms.values() for d in r.doors if d.to == room))
    sc.transition = None
    sc.fade = 0.0
    sc.dialogue.close()
    sc.hud.room_card = None  # czysty obraz: bez planszy pokoju, podpowiedzi sterowania i zdarzeń niepokoju
    sc.hud.controls_t = 0.0
    sc.unease.update = lambda dt, ctx: []
    sc.captions.items.clear()
    sc.captions.add = lambda *a, **k: None
    return sc


def place_at(sc, obj_type: str, offset: int = 0) -> object:
    obj = next(o for o in sc.room.objects if o.type == obj_type)
    sc.player.x = obj.x + obj.size[0] // 2 + offset
    sc._snap_camera()
    return obj


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", nargs="?", default="jumpscare.mp4")
    ap.add_argument("--scale", type=int, default=4)
    args = ap.parse_args()

    from game.engine.app import App
    from game.engine.config import HEIGHT, WIDTH
    app = App()
    rec = Recorder(app)

    # 1. złapanie: zgaszona latarka na klatce, Widmo podchodzi i łapie
    rec.card("1. Złapanie", "Zgaszona latarka. Coś idzie korytarzem.")
    sc = new_scene(app, "klatka")
    sc.player.x = 470
    sc._snap_camera()
    app.state.flashlight_on = False
    rec.run(1.0)
    sc.entity.chase(sc.player, dist=150)
    rec.run(12.0, until=lambda: sc.gameover is not None and sc.gameover["t"] > 2.6)
    print(f"złapanie: koniec {rec.t:.1f} s")

    # 2. lustro po ciemku
    rec.card("2. Lustro", "Nie patrz w lustro po ciemku.")
    sc = new_scene(app, "lazienka")
    mirror = place_at(sc, "mirror")
    rec.run(1.4)
    app.input.press("flashlight")
    rec.run(1.2)
    print(f"lustro: {rec.t:.1f} s")
    sc._use_object(mirror)
    rec.run(3.2)

    # 3. przepięcie: zła kolejność bezpieczników
    rec.card("3. Przepięcie", "Zła kolejność bezpieczników.")
    sc = new_scene(app, "piwnica")
    place_at(sc, "fusebox")
    rec.run(1.6)
    print(f"przepięcie: {rec.t:.1f} s")
    sc._fuse_fail()
    rec.run(2.8)
    rec.card("", "", 0.8)

    duration = len(rec.frames) / FPS
    size = (WIDTH * args.scale, HEIGHT * args.scale)
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "audio.wav"
        pcm = (soundtrack(sorted(rec.cues, key=lambda c: c[0]), duration) * 32767).astype("<i2")
        with wave.open(str(wav_path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
               "-r", str(FPS), "-i", "-", "-i", str(wav_path), "-c:v", "libx264", "-preset", "medium",
               "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
               "-movflags", "+faststart", args.out]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for raw in rec.frames:
            small = pygame.image.frombytes(raw, (WIDTH, HEIGHT), "RGB")
            proc.stdin.write(pygame.image.tobytes(pygame.transform.scale(small, size), "RGB"))
        proc.stdin.close()
        if proc.wait() != 0:
            sys.exit("ffmpeg zakończył się błędem")
    print(f"zapisano {args.out} ({duration:.0f} s)")


if __name__ == "__main__":
    main()
