import pygame

from pacman.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH
from pacman.config.settings import MAX_SCALE


class VirtualScreen:
    """Draw at native resolution and present whole pixels centered in a window."""

    def __init__(self) -> None:
        self._surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

    @property
    def surface(self) -> pygame.Surface:
        """Return the native-resolution drawing surface."""
        return self._surface

    @staticmethod
    def viewport(window_size: tuple[int, int]) -> pygame.Rect:
        """Return the centered destination rectangle at the largest fitting integer scale."""
        width, height = window_size
        # Scale is 0 when the window is smaller than one native screen; ``present`` then shows
        # only the letterbox.
        scale = min(MAX_SCALE, width // SCREEN_WIDTH, height // SCREEN_HEIGHT)
        scaled_width = SCREEN_WIDTH * scale
        scaled_height = SCREEN_HEIGHT * scale
        return pygame.Rect(
            (width - scaled_width) // 2,
            (height - scaled_height) // 2,
            scaled_width,
            scaled_height,
        )

    def present(self, window: pygame.Surface) -> None:
        """Clear the letterbox and blit the scaled canvas when a whole scale fits."""
        window.fill("black")
        viewport = self.viewport(window.get_size())
        if viewport.width:
            window.blit(pygame.transform.scale(self._surface, viewport.size), viewport)
