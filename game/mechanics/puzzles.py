"""Zagadki: zamek szyfrowy (4 cyfry) i skrzynka bezpieczników (kolejność). Dane: data/puzzles.json."""
import math
import random

import pygame

from ..engine import assets, audio
from ..engine.config import HEIGHT, WIDTH
from ..ui.textwrap import wrap_text

KEYPAD = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "<", "0", "OK"]
FUSE_COLORS = {"fuse_a": (196, 58, 52), "fuse_b": (60, 104, 196), "fuse_c": (214, 182, 58)}


def _panel(surface, rect, fill=(30, 32, 34), edge=(88, 90, 92)):
    pygame.draw.rect(surface, (0, 0, 0), rect.inflate(6, 6))
    pygame.draw.rect(surface, fill, rect)
    pygame.draw.rect(surface, edge, rect, 1)
    for sx, sy in ((rect.left + 4, rect.top + 4), (rect.right - 5, rect.top + 4),
                   (rect.left + 4, rect.bottom - 5), (rect.right - 5, rect.bottom - 5)):
        pygame.draw.circle(surface, (120, 120, 118), (sx, sy), 1)


class CodePuzzle:
    def __init__(self, pid: str, data: dict, state=None):
        self.id = pid
        self.data = data
        self.code = str(data["code"])
        self.success = data.get("success", "Kliknięcie. Otwarte.")
        self.entered = ""
        self.solved = False
        self.cursor = 0
        self.flash = 0.0
        self.wrong = 0.0
        self.attempts = 0
        self.t = 0.0
        self.closed = False
        self.result = None

    def _press(self, key: str) -> None:
        self.flash = 0.12
        if key == "<":
            self.entered = self.entered[:-1]
            audio.play("code_beep", 0.5)
        elif key == "OK":
            self._confirm()
        elif len(self.entered) < len(self.code):
            self.entered += key
            audio.play("code_beep", 0.6)

    def _confirm(self) -> None:
        if self.entered == self.code:
            self.solved = True
            self.result = "solved"
            audio.play("code_ok", 0.9)
        else:
            self.wrong = 0.6
            self.attempts += 1
            self.entered = ""
            audio.play("code_wrong", 0.8)

    def update(self, inp, dt: float = 1 / 60) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.wrong = max(0.0, self.wrong - dt)
        d = inp.digit()
        if d is not None:
            self._press(str(d))
            self.cursor = KEYPAD.index(str(d))
        if inp.pressed("puzzle_backspace"):
            self._press("<")
        if inp.pressed("puzzle_confirm"):
            self._confirm()
            return
        if inp.pressed("left"):
            self.cursor = (self.cursor - 1) % 12
        if inp.pressed("right"):
            self.cursor = (self.cursor + 1) % 12
        if inp.pressed("up"):
            self.cursor = (self.cursor - 3) % 12
        if inp.pressed("down"):
            self.cursor = (self.cursor + 3) % 12
        if inp.pressed("interact"):
            self._press(KEYPAD[self.cursor])

    def draw(self, surface: pygame.Surface) -> None:
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 170))
        surface.blit(dim, (0, 0))
        shake = int(math.sin(self.t * 80) * 3 * (self.wrong / 0.6)) if self.wrong else 0
        rect = pygame.Rect(0, 0, 120, 176)
        rect.center = (WIDTH // 2 + shake, HEIGHT // 2 - 6)
        _panel(surface, rect, (44, 46, 44), (110, 112, 106))
        title = assets.text(self.data.get("title", "Zamek szyfrowy"), (200, 200, 190), 10)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, rect.top - 18))
        # wyświetlacz
        disp = pygame.Rect(rect.left + 12, rect.top + 12, rect.width - 24, 22)
        pygame.draw.rect(surface, (10, 16, 10), disp)
        pygame.draw.rect(surface, (70, 74, 68), disp, 1)
        if self.wrong:
            shown, col = "----", (220, 60, 50)
        else:
            shown = self.entered + "_" * (len(self.code) - len(self.entered))
            col = (120, 230, 120)
        spaced = " ".join(shown)
        txt = assets.text(spaced, col, 20, None)
        surface.blit(txt, (disp.centerx - txt.get_width() // 2, disp.centery - txt.get_height() // 2))
        # dioda
        led = (220, 50, 40) if self.wrong or int(self.t * 2) % 2 else (90, 30, 26)
        pygame.draw.circle(surface, led, (rect.right - 9, rect.top + 6), 2)
        # klawiatura
        for i, key in enumerate(KEYPAD):
            cx = rect.left + 22 + (i % 3) * 38
            cy = rect.top + 50 + (i // 3) * 30
            btn = pygame.Rect(0, 0, 28, 22)
            btn.center = (cx, cy)
            sel = i == self.cursor
            pressed = sel and self.flash > 0
            base = (150, 150, 140) if not pressed else (110, 110, 100)
            pygame.draw.rect(surface, (20, 20, 20), btn.move(0, 2))
            pygame.draw.rect(surface, base, btn.move(0, 1 if pressed else 0))
            pygame.draw.rect(surface, (210, 205, 180) if sel else (90, 90, 84), btn.move(0, 1 if pressed else 0), 1)
            label = assets.text(key, (30, 30, 28), 10, None)
            surface.blit(label, (btn.centerx - label.get_width() // 2, btn.centery - label.get_height() // 2 - 1 + (1 if pressed else 0)))
        hint = self.data.get("hint")
        y = rect.bottom + 8
        if hint:
            for line in wrap_text(hint, 10, 300):
                t = assets.text(line, (190, 180, 150), 10)
                surface.blit(t, (WIDTH // 2 - t.get_width() // 2, y))
                y += 12
        help_txt = assets.text("0-9 cyfry  Enter zatwierdź  Backspace cofnij  Esc odejdź", (130, 130, 130), 10)
        surface.blit(help_txt, (WIDTH // 2 - help_txt.get_width() // 2, HEIGHT - 14))


class FusePuzzle:
    def __init__(self, pid: str, data: dict, state):
        self.id = pid
        self.data = data
        self.state = state
        self.order = data["order"]
        self.success = data.get("success", "")
        self.slots: list[str] = []
        self.cursor = 0
        self.solved = False
        self.result = None  # "solved" | "failed"
        self.t = 0.0
        self.eval_t = 0.0
        self.sparks: list[list[float]] = []

    @property
    def fuses(self) -> list[str]:
        return [f for f in self.order if f in self.state.inventory and f not in self.slots]

    def update(self, inp, dt: float = 1 / 60) -> None:
        self.t += dt
        for s in self.sparks:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[3] += 300 * dt
            s[4] -= dt
        self.sparks = [s for s in self.sparks if s[4] > 0]
        if self.eval_t > 0:
            self.eval_t -= dt
            if self.eval_t <= 0:
                self._evaluate()
            return
        if self.result:
            return
        avail = sorted(self.fuses)
        if avail:
            self.cursor %= len(avail)
        if inp.pressed("left") and avail:
            self.cursor = (self.cursor - 1) % len(avail)
            audio.play("ui_move", 0.4)
        if inp.pressed("right") and avail:
            self.cursor = (self.cursor + 1) % len(avail)
            audio.play("ui_move", 0.4)
        if inp.pressed("puzzle_backspace") and self.slots:
            self.slots.pop()
            audio.play("fuse_out", 0.7)
        d = inp.digit()
        if d and 1 <= d <= len(avail):
            self.cursor = d - 1
            self._insert(avail[self.cursor])
        elif inp.pressed("interact") or inp.pressed("puzzle_confirm"):
            if len(self.slots) == len(self.order):
                self.eval_t = 0.9
                audio.play("lever", 0.9)
            elif avail:
                self._insert(avail[self.cursor])

    def _insert(self, fuse: str) -> None:
        if len(self.slots) < len(self.order):
            self.slots.append(fuse)
            audio.play("fuse_in", 0.8)

    def _evaluate(self) -> None:
        if self.slots == self.order:
            self.solved = True
            self.result = "solved"
        else:
            self.result = "failed"
            audio.play("spark", 1.0)
            for _ in range(40):
                self.sparks.append([WIDTH / 2 + random.uniform(-50, 50), HEIGHT / 2 - 10,
                                    random.uniform(-160, 160), random.uniform(-220, -40), random.uniform(0.3, 0.8)])

    def draw(self, surface: pygame.Surface) -> None:
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 175))
        surface.blit(dim, (0, 0))
        rect = pygame.Rect(0, 0, 230, 150)
        rect.center = (WIDTH // 2, HEIGHT // 2 - 14)
        _panel(surface, rect, (38, 42, 40), (96, 100, 94))
        title = assets.text(self.data.get("title", "Skrzynka bezpieczników"), (200, 200, 190), 10)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, rect.top - 18))
        # ostrzeżenie
        warn = pygame.Rect(rect.left + 10, rect.top + 8, 64, 14)
        pygame.draw.rect(surface, (200, 170, 40), warn)
        w = assets.text("380 V", (20, 20, 20), 10, None)
        surface.blit(w, (warn.centerx - w.get_width() // 2, warn.y + 1))
        # sloty
        roman = ("I", "II", "III")
        for i in range(len(self.order)):
            sx = rect.left + 50 + i * 65
            sy = rect.top + 40
            base = pygame.Rect(sx - 14, sy, 28, 54)
            pygame.draw.rect(surface, (210, 205, 190), base)
            pygame.draw.rect(surface, (120, 115, 100), base, 1)
            pygame.draw.rect(surface, (60, 58, 52), (sx - 6, sy + 6, 12, 42))
            pygame.draw.line(surface, (150, 110, 60), (sx, rect.top + 26), (sx, sy), 2)  # przewód
            num = assets.text(roman[i], (210, 210, 200), 10)
            surface.blit(num, (sx - num.get_width() // 2, sy + 58))
            if i < len(self.slots):
                col = FUSE_COLORS.get(self.slots[i], (150, 150, 150))
                f = pygame.Rect(sx - 5, sy + 8, 10, 38)
                pygame.draw.rect(surface, col, f)
                pygame.draw.rect(surface, (230, 230, 220), (sx - 5, sy + 8, 10, 4))
                pygame.draw.rect(surface, (230, 230, 220), (sx - 5, sy + 42, 10, 4))
                if self.result == "solved":
                    glow = 160 + int(60 * math.sin(self.t * 12))
                    pygame.draw.rect(surface, (glow, glow, 120), f, 1)
        # dźwignia
        lever_on = self.eval_t > 0 or self.result
        lx, ly = rect.right - 16, rect.top + 50
        pygame.draw.rect(surface, (70, 70, 66), (lx - 4, ly, 8, 40))
        hy = ly + (32 if not lever_on else 2)
        pygame.draw.rect(surface, (180, 40, 36), (lx - 6, hy, 12, 7))
        # bezpieczniki w kieszeni
        avail = sorted(self.fuses)
        y = rect.bottom + 6
        if not self.result:
            for i, fuse in enumerate(avail):
                bx = WIDTH // 2 - len(avail) * 22 + i * 44 + 22
                box = pygame.Rect(bx - 16, y, 32, 26)
                sel = i == self.cursor
                pygame.draw.rect(surface, (40, 40, 40) if not sel else (80, 76, 60), box)
                pygame.draw.rect(surface, (220, 210, 170) if sel else (90, 90, 90), box, 1)
                col = FUSE_COLORS.get(fuse, (150, 150, 150))
                pygame.draw.rect(surface, col, (bx - 9, y + 9, 18, 8))
                pygame.draw.rect(surface, (230, 230, 220), (bx - 11, y + 9, 3, 8))
                pygame.draw.rect(surface, (230, 230, 220), (bx + 8, y + 9, 3, 8))
                k = assets.text(str(i + 1), (160, 160, 150), 10)
                surface.blit(k, (box.right - 7, box.top - 2))
        for s in self.sparks:
            c = (255, 230, 140) if s[4] > 0.3 else (255, 140, 60)
            pygame.draw.line(surface, c, (s[0], s[1]), (s[0] - s[2] * 0.02, s[1] - s[3] * 0.02))
        if self.result:
            return
        if len(self.slots) == len(self.order):
            msg = "[E] Przełącz dźwignię    Backspace: wyjmij ostatni"
        else:
            msg = "A/D wybierz  E włóż  Backspace wyjmij  Esc odejdź"
        t = assets.text(msg, (140, 140, 130), 10)
        surface.blit(t, (WIDTH // 2 - t.get_width() // 2, HEIGHT - 14))


def make_puzzle(pid: str, data: dict, state):
    return (FusePuzzle if data.get("type") == "fuses" else CodePuzzle)(pid, data, state)
