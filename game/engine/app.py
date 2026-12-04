import pygame

from . import assets, audio
from .config import FPS, HEIGHT, TITLE, WIDTH
from .events import EventBus
from .input import Input
from .state import GameState


class App:
    def __init__(self):
        pygame.init()
        audio.init()
        pygame.display.set_caption(TITLE)
        # SCALED: logiczne 480x270, okno skalowane całkowitoliczbowo (nearest) do największego pasującego rozmiaru
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.RESIZABLE)
        pygame.mouse.set_visible(False)
        self.clock = pygame.time.Clock()
        self.state = GameState()
        self.bus = EventBus()
        self.input = Input()
        self.scene = None
        self._next = None
        self.running = False
        self.time = 0.0

    def new_game(self) -> None:
        self.state = GameState()
        self.bus = EventBus()

    def switch(self, scene_class, **kwargs) -> None:
        """Zmiana sceny na początku następnej klatki."""
        self._next = (scene_class, kwargs)

    def _apply_switch(self) -> None:
        if self._next:
            scene_class, kwargs = self._next
            self._next = None
            self.scene = scene_class(self, **kwargs)

    def run(self, scene_class, **kwargs) -> None:
        self.scene = scene_class(self, **kwargs)
        self.running = True
        while self.running:
            self.tick(self.clock.tick(FPS) / 1000.0)
        pygame.quit()

    def tick(self, dt: float, events=None) -> None:
        if events is None:
            events = pygame.event.get()
        if any(e.type == pygame.QUIT for e in events):
            self.running = False
        self.input.update(events)
        if self.input.pressed("fullscreen"):
            pygame.display.toggle_fullscreen()
        if self.input.pressed("quit") and self.scene.on_escape():
            self.running = False
        if self.input.pressed("reload_assets"):
            assets.reload()
        dt = min(dt, 0.05)
        self.time += dt
        self.scene.update(dt)
        audio.update(dt)
        self.scene.draw(self.screen)
        pygame.display.flip()
        self._apply_switch()
