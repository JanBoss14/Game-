from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ASSETS_DIR = ROOT / "assets"
SAVES_DIR = ROOT / "saves"

TITLE = "Czy na pewno jestem tu sam?"
WIDTH, HEIGHT = 480, 270  # rozdzielczość logiczna, okno skaluje się całkowitoliczbowo
FPS = 60
FLOOR_Y = 220  # linia podłogi w pikselach logicznych

START_ROOM = "mieszkanie"
START_SPAWN = "start"

# --- balans (etap 14) ---
BATTERY_START = 78.0        # % na starcie
BATTERY_DRAIN = 0.55        # % na sekundę przy włączonej latarce
BATTERY_LOW = 20.0          # poniżej: migotanie
WALK_SPEED = 72             # px/s
RUN_SPEED = 118             # px/s (Shift)
NOTES_FOR_TRUTH = 6         # domyślny próg dobrego zakończenia (nadpisywany przez endings.json)
