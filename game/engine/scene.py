class Scene:
    """Bazowa scena. `app` daje dostęp do app.state, app.bus, app.input; app.switch(Klasa) zmienia scenę."""

    def __init__(self, app, **kwargs):
        self.app = app

    def update(self, dt: float) -> None:
        pass

    def draw(self, surface) -> None:
        pass

    def on_escape(self) -> bool:
        """Esc: zwróć True, żeby zamknąć grę; False, jeśli scena sama obsłużyła klawisz (np. zamknęła menu)."""
        return True
