"""Base class for actors that move in whole-pixel steps on fixed ticks."""

from abc import ABC, abstractmethod

from bitsweep.config.constants import BASE_SPEED_PX_PER_TICK, TUNNEL_ROW
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos, TilePos
from bitsweep.domain.context import TickContext
from bitsweep.domain.maze import Maze


def neighbor(tile: TilePos, direction: Direction) -> TilePos:
    """Return the adjacent tile, wrapping horizontally through the tunnel.

    Args:
        tile: The tile to step from.
        direction: The direction of the step.

    Returns:
        The neighbouring tile, with the column wrapped on the tunnel row.
    """
    target = tile.step(direction)
    # The tunnel row is a 32-tile virtual ring (cols -2..29); wrap through the pixel centre so
    # the column lands back in that range.
    if direction.is_horizontal and target.row == TUNNEL_ROW:
        center = target.center
        target = PixelPos(Maze.wrap_x(center.x), center.y).tile
    return target


class Actor(ABC):
    """An actor that advances through whole-pixel steps on fixed ticks."""

    def __init__(self, start: PixelPos, facing: Direction) -> None:
        self.__position = start
        self.__direction = facing
        self.__subpixel = 0.0

    @property
    def position(self) -> PixelPos:
        """Return the actor's current pixel position."""
        return self.__position

    @property
    def tile(self) -> TilePos:
        """Return the tile that contains the actor."""
        return self.__position.tile

    @property
    def direction(self) -> Direction:
        """Return the actor's current facing direction."""
        return self.__direction

    @property
    def subpixel(self) -> float:
        """Return the part of a pixel of movement carried over to the next tick (below 1)."""
        return self.__subpixel

    def tick(self, ctx: TickContext) -> None:
        """Accumulate the tick's movement and dispatch each whole pixel."""
        # speed_pct is a percentage of the base speed; the accumulator is in pixels. Each whole
        # pixel runs the turn logic separately, so a tile centre is never skipped.
        self.__subpixel += self.speed_pct(ctx) / 100 * BASE_SPEED_PX_PER_TICK
        while self.__subpixel >= 1:
            self.__subpixel -= 1
            self._step_pixel(ctx)

    @abstractmethod
    def speed_pct(self, ctx: TickContext) -> float:
        """Return this tick's speed as a percentage of the base speed."""

    @abstractmethod
    def _step_pixel(self, ctx: TickContext) -> None:
        """Handle movement and turning for one pixel of travel."""

    def _move_px(self, direction: Direction) -> None:
        """Move one pixel in the supplied direction, wrapping in the tunnel."""
        x = self.__position.x + direction.dx
        y = self.__position.y + direction.dy
        if direction.is_horizontal and self.tile.row == TUNNEL_ROW:
            x = Maze.wrap_x(x)
        self.__position = PixelPos(x, y)

    def _is_at_tile_center(self) -> bool:
        """Return whether the actor is exactly at its current tile center."""
        return self.__position == self.tile.center

    def _set_direction(self, direction: Direction) -> None:
        """Set the actor's facing direction."""
        self.__direction = direction

    def reset(self, start: PixelPos, facing: Direction) -> None:
        """Restore the given position and direction and clear fractional movement."""
        self.__position = start
        self.__direction = facing
        self.__subpixel = 0.0
