import math

import pygame

from ..engine import assets
from ..engine.config import BATTERY_LOW, HEIGHT, WIDTH
from ..engine.state import GameState
from ..world.loader import Content


class Hud:
    def __init__(self, content: Content):
        self.content = content
        self.room_card = None  # (nazwa, podpis, czas)
        self.controls_t = 45.0
        self.t = 0.0
        self.alpha = 1.0  # przygasa w kryjówce / w przerywnikach
        self.flash_items = 0.0

    def show_room(self, name: str, subtitle: str) -> None:
        self.room_card = [name, subtitle, 0.0]

    def update(self, dt: float) -> None:
        self.t += dt
        self.controls_t = max(0.0, self.controls_t - dt)
        self.flash_items = max(0.0, self.flash_items - dt)
        if self.room_card:
            self.room_card[2] += dt
            if self.room_card[2] > 4.2:
                self.room_card = None

    def draw(self, surface: pygame.Surface, state: GameState, flashlight) -> None:
        texts = self.content.texts
        # bateria
        pct = state.battery
        idx = 0 if pct <= 0 else min(4, 1 + int(pct / 25.01))
        frames = assets.frames("hud_battery", (24, 10), 5, (120, 200, 120), "")
        icon = frames[idx].copy()
        low = pct < BATTERY_LOW
        if not state.flashlight_on:
            icon.set_alpha(110)
        elif low and int(self.t * 3) % 2:
            icon.set_alpha(140)
        surface.blit(icon, (8, 8))
        spares = state.count("battery")
        pct_col = (210, 90, 70) if low else (190, 190, 180)
        surface.blit(assets.text(f"{int(math.ceil(pct))}%", pct_col, 10), (36, 5))
        if spares:
            bat = assets.image("item_battery", (16, 16), (200, 180, 60))
            x = 66
            surface.blit(bat, (x, 5))
            surface.blit(assets.text(f"x{spares}", (190, 190, 180), 10), (x + 16, 5))
            if low and state.flashlight_on:
                hint = assets.text("[R] wymień", (210, 190, 120), 10)
                surface.blit(hint, (x + 36, 5))
        # notatki
        note_icon = assets.image("item_note", (16, 16), (220, 220, 170))
        counter = assets.text(texts["notes_counter"].format(n=len(state.notes), total=len(self.content.notes)), (200, 196, 170), 10)
        surface.blit(counter, (WIDTH - counter.get_width() - 8, 5))
        surface.blit(note_icon, (WIDTH - counter.get_width() - 26, 5))
        # przedmioty (bez baterii)
        x = WIDTH - 8
        for item in sorted(set(i for i in state.inventory if i != "battery")):
            icon_name = self.content.items[item].get("icon", f"item_{item}")
            img = assets.image(icon_name, (16, 16), (200, 180, 60))
            x -= 18
            surface.blit(img, (x, 22))
        # karta pokoju
        if self.room_card:
            name, sub, t = self.room_card
            a = min(1.0, t / 0.6, max(0.0, (4.2 - t) / 1.0))
            title = assets.text(name.upper(), (225, 220, 205), 20)
            title = title.copy()
            title.set_alpha(int(255 * a))
            surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 30))
            if sub:
                st = assets.text(sub, (170, 168, 160), 10).copy()
                st.set_alpha(int(220 * a))
                surface.blit(st, (WIDTH // 2 - st.get_width() // 2, 56))
        # podpowiedź sterowania
        if self.controls_t > 0:
            ct = assets.text(texts["controls"], (150, 150, 140), 10).copy()
            ct.set_alpha(int(255 * min(1.0, self.controls_t / 3)))
            surface.blit(ct, (WIDTH // 2 - ct.get_width() // 2, HEIGHT - 14))
