"""The ambusher: targets four tiles ahead of the player."""

from typing import override

from bitsweep.config.constants import AMBUSHER_LOOKAHEAD_TILES, AMBUSHER_SCATTER_TARGET
from bitsweep.core.geometry import TilePos
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.context import TickContext


class AmbusherGhost(Ghost):
    """The ghost that aims ahead of the player."""

    @property
    @override
    def scatter_target(self) -> TilePos:
        """Return the top-left scatter corner."""
        return AMBUSHER_SCATTER_TARGET

    @override
    def chase_target(self, ctx: TickContext) -> TilePos:
        """Return the tile four tiles ahead of the player.

        Facing UP aims straight up. This deliberately fixes an arcade overflow bug
        that also shifted the target four tiles left.
        """
        return ctx.player_tile.step(ctx.player_direction, AMBUSHER_LOOKAHEAD_TILES)
