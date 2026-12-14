"""Draw a view onto a fresh transparent screen-sized surface for pixel checks."""

from typing import Protocol

import pygame

from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH


class _Drawable(Protocol):
    def draw(self, surface: pygame.Surface) -> None: ...


def drawn(view: _Drawable) -> pygame.Surface:
    """Return a transparent screen-sized surface with ``view`` drawn on it."""
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    view.draw(surface)
    return surface
