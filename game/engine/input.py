import pygame

ACTIONS = {
    "left": (pygame.K_a, pygame.K_LEFT),
    "right": (pygame.K_d, pygame.K_RIGHT),
    "interact": (pygame.K_e,),
    "flashlight": (pygame.K_f,),
    "hide": (pygame.K_q,),
    "notebook": (pygame.K_TAB,),
    "reload_assets": (pygame.K_F5,),
    "quit": (pygame.K_ESCAPE,),
}
for _digit in range(10):
    ACTIONS[f"puzzle_digit_{_digit}"] = (getattr(pygame, f"K_{_digit}"), getattr(pygame, f"K_KP{_digit}"))
ACTIONS["puzzle_backspace"] = (pygame.K_BACKSPACE,)
ACTIONS["puzzle_confirm"] = (pygame.K_RETURN, pygame.K_KP_ENTER)


class Input:
    def __init__(self):
        self._pressed: set[str] = set()

    def update(self, events) -> None:
        """Wywołuj raz na klatkę z listą zdarzeń pygame."""
        self._pressed.clear()
        for e in events:
            if e.type == pygame.KEYDOWN:
                for action, keys in ACTIONS.items():
                    if e.key in keys:
                        self._pressed.add(action)

    def pressed(self, action: str) -> bool:
        """Wciśnięty w tej klatce."""
        return action in self._pressed

    def held(self, action: str) -> bool:
        keys = pygame.key.get_pressed()
        return any(keys[k] for k in ACTIONS[action])

    def axis(self) -> int:
        return int(self.held("right")) - int(self.held("left"))
