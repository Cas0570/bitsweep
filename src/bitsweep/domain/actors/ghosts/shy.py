"""The shy ghost: chases the player from afar and retreats to its corner up close."""

from typing import override

from bitsweep.config.constants import SHY_CHASE_MIN_DISTANCE_SQ, SHY_SCATTER_TARGET
from bitsweep.core.geometry import TilePos
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.context import TickContext


class ShyGhost(Ghost):
    """The ghost that chases from afar and retreats up close."""

    @property
    @override
    def scatter_target(self) -> TilePos:
        """Return the bottom-left scatter corner."""
        return SHY_SCATTER_TARGET

    @override
    def chase_target(self, ctx: TickContext) -> TilePos:
        """Return the player's tile from 8 tiles away or more, else the scatter corner."""
        if self.tile.distance_sq(ctx.player_tile) >= SHY_CHASE_MIN_DISTANCE_SQ:
            return ctx.player_tile
        return self.scatter_target
