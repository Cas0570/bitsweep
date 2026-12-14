import pygame

from bitsweep.config.constants import SCREEN_COLS, SCREEN_ROWS, TILE_SIZE
from bitsweep.core.rng import GameRng
from bitsweep.scenes.scene import Scene

_TILE_COLORS = ("#152230", "#1b2c3b")
_GRID_COLOR = "#30495c"
_MARKER_COLOR = "#ffad70"


class TestPatternScene(Scene):
    """Show the pixel grid and advance a marker once per simulation tick."""

    def __init__(self, rng: GameRng) -> None:
        self._column = rng.randrange(SCREEN_COLS)
        self._row = SCREEN_ROWS // 2

    def handle_event(self, event: pygame.event.Event) -> None:
        """Ignore input in the test pattern."""

    def update(self) -> None:
        """Move the marker one tile and wrap at the edge."""
        self._column = (self._column + 1) % SCREEN_COLS

    def draw(self, surface: pygame.Surface) -> None:
        """Draw a checkerboard grid with an inset marker."""
        surface.fill(_GRID_COLOR)
        for row in range(SCREEN_ROWS):
            for column in range(SCREEN_COLS):
                tile = (column * TILE_SIZE + 1, row * TILE_SIZE + 1, TILE_SIZE - 1, TILE_SIZE - 1)
                surface.fill(_TILE_COLORS[(row + column) % len(_TILE_COLORS)], tile)

        marker = (self._column * TILE_SIZE + 1, self._row * TILE_SIZE + 1)
        surface.fill(_MARKER_COLOR, (*marker, TILE_SIZE - 1, TILE_SIZE - 1))
