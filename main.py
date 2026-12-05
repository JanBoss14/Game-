import sys

from game.engine.app import App
from game.title_scene import TitleScene


if __name__ == "__main__":
    if "--film" in sys.argv:  # skrót do podglądu filmu końcowego bez przechodzenia gry
        from game.ending_film_scene import EndingFilmScene
        App().run(EndingFilmScene)
    else:
        App().run(TitleScene)
