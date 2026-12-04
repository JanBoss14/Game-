"""Ładowanie grafik z assets/. Brak pliku = prostokąt zastępczy, nigdy wyjątek.

Plik szukamy po nazwie (bez rozszerzenia) w assets/images, sprites, ui, np. "bg_klatka" -> assets/images/bg_klatka.png.
Jeśli rozmiar pliku różni się od oczekiwanego, obraz jest przeskalowany (można wkleić duży obraz bez obróbki).
F5 w grze czyści cache i wczytuje pliki od nowa.
"""
import pygame

from .config import ASSETS_DIR

SEARCH_DIRS = ("images", "sprites", "ui")
AUDIO_EXTS = (".ogg", ".wav")
_cache: dict = {}
_fonts: dict = {}
_sounds: dict = {}


def find(name: str):
    for d in SEARCH_DIRS:
        path = ASSETS_DIR / d / f"{name}.png"
        if path.exists():
            return path
    return None


def exists(name: str) -> bool:
    return find(name) is not None


def reload() -> None:
    _cache.clear()
    _fonts.clear()
    _sounds.clear()


def sound(name: str):
    """Dźwięk z assets/audio/<name>.ogg|.wav; brak pliku albo brak miksera = None (cisza)."""
    if name not in _sounds:
        _sounds[name] = None
        if pygame.mixer.get_init():
            for ext in AUDIO_EXTS:
                path = ASSETS_DIR / "audio" / f"{name}{ext}"
                if path.exists():
                    try:
                        _sounds[name] = pygame.mixer.Sound(str(path))
                    except pygame.error:
                        pass
                    break
    return _sounds[name]


def _font_path():
    """assets/fonts/main.ttf (docelowo pikselowy), a bez niego czcionka systemowa z polskimi znakami."""
    ttf = ASSETS_DIR / "fonts" / "main.ttf"
    if ttf.exists():
        return str(ttf), False
    return pygame.font.match_font("arial,helvetica,dejavusans,liberationsans,verdana"), True


def font(size: int = 10) -> pygame.font.Font:
    if size not in _fonts:
        path, _ = _font_path()
        _fonts[size] = pygame.font.Font(path, size)  # path=None -> domyślna czcionka pygame
    return _fonts[size]


def text(string: str, color=(230, 230, 230), size: int = 10, outline=(0, 0, 0)) -> pygame.Surface:
    key = ("text", string, color, size, outline)
    if key not in _cache:
        smooth = _font_path()[1]  # czcionka systemowa wygładzamy, pikselową (main.ttf) nie
        base = font(size).render(string, smooth, color)
        if outline:
            shadow = font(size).render(string, smooth, outline)
            surf = pygame.Surface((base.get_width() + 2, base.get_height() + 2), pygame.SRCALPHA)
            for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2)):
                surf.blit(shadow, (dx, dy))
            surf.blit(base, (1, 1))
            base = surf
        _cache[key] = base
        if len(_cache) > 4000:  # teksty z licznikami potrafią się mnożyć
            _cache.clear()
    return _cache[key]


def _placeholder(size, color, label) -> pygame.Surface:
    surf = pygame.Surface(size, pygame.SRCALPHA)
    surf.fill((*color, 255))
    pygame.draw.rect(surf, (255, 255, 255), surf.get_rect(), 1)
    if label:
        for label_size in range(min(14, size[1] - 4), 7, -1):
            txt = text(label, size=label_size)
            if txt.get_width() <= size[0] - 4 and txt.get_height() <= size[1] - 4:
                break
        else:
            return surf

        label_y = (size[1] - txt.get_height()) // 2
        plaque = pygame.Rect(1, label_y - 2, size[0] - 2, txt.get_height() + 4)
        pygame.draw.rect(surf, (24, 20, 24), plaque)
        surf.blit(txt, ((size[0] - txt.get_width()) // 2, label_y))
    return surf


def _fit(img: pygame.Surface, size) -> pygame.Surface:
    if img.get_size() == size:
        return img
    shrink = img.get_width() > size[0] or img.get_height() > size[1]
    return pygame.transform.smoothscale(img, size) if shrink else pygame.transform.scale(img, size)


def image(name: str, size, color=(90, 90, 90), label: str | None = None) -> pygame.Surface:
    """Obraz o rozmiarze `size`; z pliku, a jeśli go nie ma, prostokąt zastępczy."""
    key = ("img", name, tuple(size), tuple(color), label)
    if key not in _cache:
        path = find(name)
        if path:
            _cache[key] = _fit(pygame.image.load(path).convert_alpha(), tuple(size))
        else:
            _cache[key] = _placeholder(tuple(size), color, label)
    return _cache[key]


def frames(name: str, cell, count: int, color=(90, 90, 90), label: str | None = None) -> list[pygame.Surface]:
    """Klatki z arkusza w jednym wierszu (cell = (szer, wys)); bez pliku: `count` razy prostokąt."""
    key = ("frames", name, tuple(cell), count, tuple(color), label)
    if key not in _cache:
        path = find(name)
        if path:
            sheet = _fit(pygame.image.load(path).convert_alpha(), (cell[0] * count, cell[1]))
            _cache[key] = [sheet.subsurface((i * cell[0], 0, cell[0], cell[1])).copy() for i in range(count)]
        else:
            _cache[key] = [_placeholder(tuple(cell), color, label)] * count
    return _cache[key]
