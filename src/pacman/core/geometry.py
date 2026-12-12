from __future__ import annotations

from dataclasses import dataclass

from pacman.core.direction import Direction

_TILE_SIZE = 8  # pixels per tile side
# Actors are positioned by this point inside their 8 x 8 tile, not the geometric middle (4, 4).
# With (3, 4), "turn anywhere inside the current tile" reproduces the arcade's cornering
# distances.
_CENTER_OFFSET_X = 3
_CENTER_OFFSET_Y = 4


@dataclass(frozen=True, slots=True)
class TilePos:
    """A column and row in the 28 x 36 screen tile grid.

    ``(0, 0)`` is the top-left tile. Rows 0-2 hold the top HUD and the maze starts at row 3.
    Columns outside 0-27 occur in the side tunnel.
    """

    col: int
    row: int

    def step(self, direction: Direction, n: int = 1) -> TilePos:
        """Return the position after moving n tiles in the given direction."""
        return TilePos(self.col + direction.dx * n, self.row + direction.dy * n)

    def distance_sq(self, other: TilePos) -> int:
        """Return the squared Euclidean distance in tile coordinates.

        Squared, as the arcade compares target distances without a square root; the order of
        distances, and so every comparison and tie, is the same.
        """
        return (self.col - other.col) ** 2 + (self.row - other.row) ** 2

    @property
    def center(self) -> PixelPos:
        """Return the actor center point for this tile."""
        return PixelPos(
            self.col * _TILE_SIZE + _CENTER_OFFSET_X,
            self.row * _TILE_SIZE + _CENTER_OFFSET_Y,
        )


@dataclass(frozen=True, slots=True)
class PixelPos:
    """An integer position in screen pixels."""

    x: int
    y: int

    @property
    def tile(self) -> TilePos:
        """Return the containing tile, including for negative coordinates."""
        return TilePos(self.x // _TILE_SIZE, self.y // _TILE_SIZE)
