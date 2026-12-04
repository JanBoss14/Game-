"""Zapisuje prolog filmowy (game/prologue_scene.py) do pliku MP4 z dźwiękiem. Wymaga ffmpeg.

    python tools/render_prologue.py                    # prolog.mp4, 1920x1080, 30 kl./s
    python tools/render_prologue.py film.mp4 --scale 2 # 960x540

Obraz to te same klatki co w grze (480x270 powiększone bez wygładzania), dźwięk składany z assets/audio
według data/prologue.json: efekty w swoich chwilach, pętle z płynnym wyciszaniem jak w grze.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

RATE = 44100
MASTER = 0.9  # jak audio.master w grze


def decode(name: str):
    for ext in (".ogg", ".wav"):
        path = ROOT / "assets" / "audio" / f"{name}{ext}"
        if path.exists():
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2",
                                  "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
            return np.frombuffer(raw, np.float32).reshape(-1, 2)
    return None


def soundtrack(cues, duration: float) -> np.ndarray:
    n = int(duration * RATE) + RATE
    mix = np.zeros((n, 2), np.float32)
    loops: dict[str, list] = {}
    for t, name, vol, is_loop, fade in cues:
        if is_loop:
            loops.setdefault(name, []).append((t, vol, fade))
            continue
        snd = decode(name)
        if snd is None:
            continue
        i = int(t * RATE)
        part = snd[: n - i]
        mix[i:i + len(part)] += part * vol * MASTER
    for name, events in loops.items():
        snd = decode(name)
        if snd is None:
            continue
        gain = np.zeros(n, np.float32)
        level, pos = 0.0, 0
        for t, target, fade in sorted(events) + [(n / RATE, None, 1.0)]:
            i = min(n, int(t * RATE))
            gain[pos:i] = level
            if target is None:
                break
            ramp = max(1, int(fade * RATE))  # jak audio.update(): liniowo do celu w czasie `fade`
            end = min(n, i + ramp)
            gain[i:end] = np.linspace(level, target, ramp, dtype=np.float32)[: end - i]
            level, pos = target, end
        reps = n // len(snd) + 1
        mix += np.tile(snd, (reps, 1))[:n] * gain[:, None] * MASTER
    peak = float(np.abs(mix).max()) or 1.0
    if peak > 0.98:
        mix *= 0.98 / peak
    return mix[: int(duration * RATE)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", nargs="?", default="prolog.mp4")
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--fps", type=int, default=30)
    args = ap.parse_args()

    pygame.init()
    from game.engine.config import HEIGHT, WIDTH
    pygame.display.set_mode((WIDTH, HEIGHT))
    from game.prologue_scene import Film

    film = Film()
    size = (WIDTH * args.scale, HEIGHT * args.scale)
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "audio.wav"
        pcm = (soundtrack(film.cues(), film.duration) * 32767).astype("<i2")
        with wave.open(str(wav_path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
               "-r", str(args.fps), "-i", "-", "-i", str(wav_path), "-c:v", "libx264", "-preset", "medium",
               "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
               "-movflags", "+faststart", args.out]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        frame = pygame.Surface((WIDTH, HEIGHT))
        total = int(film.duration * args.fps)
        for i in range(total):
            film.draw(frame, i / args.fps)
            big = pygame.transform.scale(frame, size)
            proc.stdin.write(pygame.image.tobytes(big, "RGB"))
            if i % (args.fps * 10) == 0:
                print(f"{i / args.fps:5.0f} / {film.duration:.0f} s", flush=True)
        proc.stdin.close()
        if proc.wait() != 0:
            sys.exit("ffmpeg zakończył się błędem")
    print(f"zapisano {args.out} ({film.duration:.0f} s)")


if __name__ == "__main__":
    main()
