"""Developer overlay: tile grid, current mode and each ghost's target tile."""

from __future__ import annotations

from types import MappingProxyType

import pygame

from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_ROWS, SCREEN_WIDTH, TILE_SIZE
from bitsweep.domain.enums import GhostId
from bitsweep.domain.world import World
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme

# Debug-only colours chosen for this overlay; not taken from the arcade.
_GRID_COLOR = pygame.Color(255, 255, 255, 40)
_TARGET_COLORS = MappingProxyType(
    {
        GhostId.CHASER: pygame.Color(255, 70, 70),
        GhostId.AMBUSHER: pygame.Color(255, 150, 230),
        GhostId.FLANKER: pygame.Color(70, 230, 255),
        GhostId.SHY: pygame.Color(255, 170, 60),
    }
)
_MODE_COL = 2  # clear of the scatter crosses in columns 0 and 27
_MODE_ROW = SCREEN_ROWS - 1


class DebugOverlay:
    """Draw the tile grid, the scheduled mode and the ghosts' target tiles.

    The overlay starts hidden; ``toggle`` shows or hides it. It only reads the
    world through public properties.
    """

    def __init__(self, world: World, theme: Theme) -> None:
        """Prepare the cached grid and the font for the mode label.

        Args:
            world: The world whose state is shown.
            theme: The active theme, used for its font and text colour.
        """
        self._world = world
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._text_color = theme.colors["text"]
        self._grid = self._build_grid()
        self._visible = False

    @property
    def visible(self) -> bool:
        """Return whether the overlay is drawn."""
        return self._visible

    def toggle(self) -> None:
        """Show the overlay when hidden, hide it when shown."""
        self._visible = not self._visible

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the overlay on top of the scene when visible."""
        if not self._visible:
            return
        surface.blit(self._grid, (0, 0))
        for ghost_id, target in self._world.ghost_targets().items():
            left, top = target.col * TILE_SIZE, target.row * TILE_SIZE
            right, bottom = left + TILE_SIZE - 1, top + TILE_SIZE - 1
            color = _TARGET_COLORS[ghost_id]
            pygame.draw.line(surface, color, (left, top), (right, bottom))
            pygame.draw.line(surface, color, (left, bottom), (right, top))
        label = self._world.mode.name
        if self._world.invincible:
            label += " INVINCIBLE"
        self._font.draw(surface, label, _MODE_COL, _MODE_ROW, self._text_color)

    @staticmethod
    def _build_grid() -> pygame.Surface:
        grid = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        for x in range(0, SCREEN_WIDTH, TILE_SIZE):
            pygame.draw.line(grid, _GRID_COLOR, (x, 0), (x, SCREEN_HEIGHT - 1))
        for y in range(0, SCREEN_HEIGHT, TILE_SIZE):
            pygame.draw.line(grid, _GRID_COLOR, (0, y), (SCREEN_WIDTH - 1, y))
        return grid
