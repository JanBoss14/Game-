"""Nakładka jumpscare'a w 2D: twarz Widma wyskakuje na ekran (assets/images/jumpscare_face.png, 2 klatki)."""
import math
import random

import pygame

from ..engine import assets, postfx
from ..engine.config import HEIGHT, WIDTH

FACE_CELL = (120, 136)


def draw_jumpscare(surface: pygame.Surface, scare) -> None:
    look = scare.look()
    if not look:
        return
    postfx.tint(surface, (0, 0, 0), int(255 * look["dark"]))
    faces = assets.frames(scare.data.get("image", "jumpscare_face"), FACE_CELL, scare.data.get("frames", 2),
                          (226, 228, 234), "Widmo")
    face = faces[look["frame"] % len(faces)]
    h = int(HEIGHT * look["scale"])
    w = int(h * FACE_CELL[0] / FACE_CELL[1])
    img = pygame.transform.scale(face, (w, h))
    img.set_alpha(int(255 * look["alpha"]))
    sh = look["shake"]
    ox = int(math.sin(look["t"] * 97) * sh + random.uniform(-sh, sh) * 0.4)
    oy = int(math.cos(look["t"] * 83) * sh * 0.6)
    surface.blit(img, (WIDTH // 2 - w // 2 + ox, HEIGHT // 2 - int(h * 0.48) + oy))
    postfx.tint(surface, (120, 0, 0), int(70 * look["red"] * look["alpha"]))
    postfx.glitch(surface, 0.6 * look["alpha"])
    if look["flash"] > 0:
        postfx.tint(surface, (255, 250, 235), int(255 * look["flash"]))
