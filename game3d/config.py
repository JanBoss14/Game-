"""Stałe wersji 3D. Jednostka: 1 metr = 1 kratka mapy."""
WINDOW_SIZE = (1600, 900)
RENDER_PIXELS = (480, 270)  # rozdzielczość „pikseli” w postprocesie (klimat retro)
FOV = 74

EYE_HEIGHT = 1.62
PLAYER_RADIUS = 0.24
WALK_SPEED = 1.75  # m/s
RUN_SPEED = 3.05
MOUSE_SENS = 0.11  # stopnie na piksel
PITCH_LIMIT = 82
REACH = 1.9  # zasięg interakcji (od oczu do środka obiektu)

# Widmo (prędkości jak w wersji 2D przeliczone 40 px = 1 m)
CATCH_DIST = 0.55
STALK_BASE, STALK_RAMP, STALK_MAX = 0.6, 0.18, 1.55
CHASE_BASE, CHASE_RAMP, CHASE_MAX = 1.15, 0.35, 2.25
RUN_BONUS = 0.2
SPAWN_DIST = (4.5, 7.5)
CHASE_DIST = 6.75

POWER_SECONDS = 7.5
START_ROOM = "mieszkanie"
START_SPAWN = "start"
