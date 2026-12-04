import pygame

ACTIONS = {
    "left": (pygame.K_a, pygame.K_LEFT),
    "right": (pygame.K_d, pygame.K_RIGHT),
    "up": (pygame.K_w, pygame.K_UP),
    "down": (pygame.K_s, pygame.K_DOWN),
    "run": (pygame.K_LSHIFT, pygame.K_RSHIFT),
    "interact": (pygame.K_e,),
    "confirm": (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_e),
    "flashlight": (pygame.K_f,),
    "battery": (pygame.K_r,),
    "hide": (pygame.K_q,),
    "notebook": (pygame.K_TAB, pygame.K_n),
    "reload_assets": (pygame.K_F5,),
    "fullscreen": (pygame.K_F11,),
    "quit": (pygame.K_ESCAPE,),
}
for _digit in range(10):
    ACTIONS[f"puzzle_digit_{_digit}"] = (getattr(pygame, f"K_{_digit}"), getattr(pygame, f"K_KP{_digit}"))
ACTIONS["puzzle_backspace"] = (pygame.K_BACKSPACE,)
ACTIONS["puzzle_confirm"] = (pygame.K_RETURN, pygame.K_KP_ENTER)


class Input:
    def __init__(self):
        self._pressed: set[str] = set()
        self._queued: set[str] = set()  # symulowane wciśnięcia (testy, bot)
        self._held_override: set[str] = set()  # do testów automatycznych
        self.any_key = False

    def update(self, events) -> None:
        """Wywołuj raz na klatkę z listą zdarzeń pygame."""
        self._pressed = set(self._queued)
        self._queued.clear()
        self.any_key = bool(self._pressed)
        for e in events:
            if e.type == pygame.KEYDOWN:
                self.any_key = True
                for action, keys in ACTIONS.items():
                    if e.key in keys:
                        self._pressed.add(action)

    def press(self, action: str) -> None:
        """Symulacja wciśnięcia (testy, skrypty): zadziała w następnej klatce."""
        self._queued.add(action)

    def hold(self, action: str, on: bool = True) -> None:
        (self._held_override.add if on else self._held_override.discard)(action)

    def pressed(self, action: str) -> bool:
        """Wciśnięty w tej klatce."""
        return action in self._pressed

    def held(self, action: str) -> bool:
        if action in self._held_override:
            return True
        keys = pygame.key.get_pressed()
        return any(keys[k] for k in ACTIONS[action])

    def axis(self) -> int:
        return int(self.held("right")) - int(self.held("left"))

    def digit(self) -> int | None:
        for d in range(10):
            if self.pressed(f"puzzle_digit_{d}"):
                return d
        return None
