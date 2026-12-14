"""The player: buffered input, cornering and eating pauses."""

from typing import override

from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos
from bitsweep.domain.actors.actor import Actor, neighbor
from bitsweep.domain.context import TickContext


class Player(Actor):
    """A player-controlled actor with buffered turns and eating pauses."""

    def __init__(self, start: PixelPos, facing: Direction) -> None:
        super().__init__(start, facing)
        self.__desired = facing
        self.__pause_ticks = 0

    @property
    def desired_direction(self) -> Direction:
        """Return the buffered direction, taken as soon as the maze allows it."""
        return self.__desired

    @property
    def eating_pause_ticks(self) -> int:
        """Return how many more ticks the player skips moving after eating."""
        return self.__pause_ticks

    def set_desired(self, direction: Direction) -> None:
        """Buffer the latest direction until it can be taken."""
        self.__desired = direction

    def start_eating_pause(self, ticks: int) -> None:
        """Skip movement for the next given number of ticks."""
        self.__pause_ticks = ticks

    @override
    def reset(self, start: PixelPos, facing: Direction) -> None:
        """Restore the spawn pose and clear pending input and pauses."""
        super().reset(start, facing)
        self.__desired = facing
        self.__pause_ticks = 0

    @override
    def tick(self, ctx: TickContext) -> None:
        """Handle eating pauses and reverse before accumulating movement."""
        if self.__pause_ticks > 0:
            self.__pause_ticks -= 1
            return
        if self.__desired is self.direction.opposite:
            self._set_direction(self.__desired)
        super().tick(ctx)

    @override
    def speed_pct(self, ctx: TickContext) -> int:
        """Return the level's player speed for the current fright state."""
        if ctx.fright_active:
            return ctx.level.fright_player_speed_pct
        return ctx.level.player_speed_pct

    @override
    def _step_pixel(self, ctx: TickContext) -> None:
        # Pre-turn and post-turn: a perpendicular turn is allowed anywhere in the tile, as long as
        # the tile on that side is open; the corner step below then aligns the player.
        if self.__desired.is_horizontal != self.direction.is_horizontal and self._can_enter(
            ctx, self.__desired
        ):
            self._set_direction(self.__desired)

        direction = self.direction
        center = self.tile.center
        # A corner spends the same pixel step on both axes until aligned. at_center_on_axis is
        # measured before the cross-axis correction, so a corner step moves on both axes.
        if direction.is_horizontal:
            at_center_on_axis = self.position.x == center.x
            if self.position.y != center.y:
                self._move_px(Direction.DOWN if self.position.y < center.y else Direction.UP)
        else:
            at_center_on_axis = self.position.y == center.y
            if self.position.x != center.x:
                self._move_px(Direction.RIGHT if self.position.x < center.x else Direction.LEFT)

        if not at_center_on_axis or self._can_enter(ctx, direction):
            self._move_px(direction)

    def _can_enter(self, ctx: TickContext, direction: Direction) -> bool:
        """Check the adjacent tile, including the tunnel's wrapped neighbor."""
        return ctx.maze.is_passable_for_player(neighbor(self.tile, direction))
