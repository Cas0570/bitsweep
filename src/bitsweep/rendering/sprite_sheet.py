import pygame

from bitsweep.config.constants import SPRITE_ANCHOR_X, SPRITE_ANCHOR_Y


class SpriteSheet:
    """Expose a surface as a grid of fixed-size frames."""

    def __init__(self, surface: pygame.Surface, frame_size: tuple[int, int]) -> None:
        self._surface = surface
        self._frame_size = frame_size
        self._frames: dict[tuple[int, int], pygame.Surface] = {}

    def frame(self, col: int, row: int) -> pygame.Surface:
        """Return the cached subsurface for a zero-based grid cell."""
        key = (col, row)
        if key not in self._frames:
            width, height = self._frame_size
            self._frames[key] = self._surface.subsurface((col * width, row * height, width, height))
        return self._frames[key]


def blit_anchored(surface: pygame.Surface, frame: pygame.Surface, x: int, y: int) -> None:
    """Blit a sprite frame so that it sits on an actor's centre point.

    The 16 px frame's top-left corner goes SPRITE_ANCHOR_X px left of and SPRITE_ANCHOR_Y px
    above the centre point, which is how the arcade places every actor and bonus sprite.

    Args:
        surface: The surface to draw on.
        frame: The sprite frame.
        x: The centre point's x in pixels.
        y: The centre point's y in pixels.
    """
    surface.blit(frame, (x - SPRITE_ANCHOR_X, y - SPRITE_ANCHOR_Y))
