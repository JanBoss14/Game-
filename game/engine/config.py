from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ASSETS_DIR = ROOT / "assets"

TITLE = "Czy na pewno jestem tu sam?"
WIDTH, HEIGHT = 480, 270  # rozdzielczość logiczna, okno skaluje się całkowitoliczbowo
FPS = 60
FLOOR_Y = 220  # linia podłogi w pikselach logicznych

START_ROOM = "mieszkanie"
START_SPAWN = "start"
