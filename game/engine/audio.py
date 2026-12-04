"""Dźwięk: efekty z panoramą, pętle (ambient, bicie serca, szum radia). Brak pliku/miksera = cisza."""
import pygame

from . import assets
from .config import WIDTH

_ok = False
_loops: dict[str, dict] = {}  # nazwa pętli -> {"sound", "channel", "vol", "target"}
master = 0.9


def init() -> None:
    global _ok
    try:
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.mixer.init()
        pygame.mixer.set_num_channels(32)
        pygame.mixer.set_reserved(8)
        _ok = True
    except pygame.error:
        _ok = False


def enabled() -> bool:
    return _ok


def play(name: str, volume: float = 1.0, pan: float = 0.0, maxtime: int = 0):
    """pan: -1 lewo .. 1 prawo. Zwraca kanał albo None."""
    snd = assets.sound(name) if _ok else None
    if not snd:
        return None
    ch = pygame.mixer.find_channel(False)
    if not ch:
        return None
    ch.play(snd, maxtime=maxtime)
    v = max(0.0, min(1.0, volume * master))
    left = v * min(1.0, 1.0 - pan)
    right = v * min(1.0, 1.0 + pan)
    ch.set_volume(left, right)
    return ch


def play_at(name: str, world_x: float, cam_x: float, volume: float = 1.0):
    pan = ((world_x - cam_x) / WIDTH - 0.5) * 1.6
    return play(name, volume, max(-1.0, min(1.0, pan)))


_reserved_next = 0


def loop(name: str, target: float, fade: float = 1.0) -> None:
    """Ustaw docelową głośność pętli (0 = wycisz). Pętle płynnie się wyciszają w update()."""
    global _reserved_next
    if not _ok:
        return
    entry = _loops.get(name)
    if entry is None:
        snd = assets.sound(name)
        if not snd:
            _loops[name] = {"sound": None}
            return
        ch = pygame.mixer.Channel(_reserved_next % 8)
        _reserved_next += 1
        ch.play(snd, loops=-1)
        ch.set_volume(0)
        entry = _loops[name] = {"sound": snd, "channel": ch, "vol": 0.0, "target": target, "fade": fade}
    if entry.get("sound") is None:
        return
    entry["target"] = target
    entry["fade"] = fade


def update(dt: float) -> None:
    for entry in _loops.values():
        if entry.get("sound") is None:
            continue
        step = dt / max(0.01, entry["fade"])
        vol, target = entry["vol"], entry["target"]
        vol = min(target, vol + step) if vol < target else max(target, vol - step)
        entry["vol"] = vol
        entry["channel"].set_volume(vol * master)


def stop_all() -> None:
    if not _ok:
        return
    for entry in _loops.values():
        if entry.get("sound") is not None:
            entry["target"] = 0.0
    pygame.mixer.stop()
    for entry in _loops.values():
        if entry.get("sound") is not None:
            entry["channel"].play(entry["sound"], loops=-1)
            entry["channel"].set_volume(0)
            entry["vol"] = 0.0
