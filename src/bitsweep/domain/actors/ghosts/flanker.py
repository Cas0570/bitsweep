"""The flanker: targets the point opposite the chaser around a pivot ahead of the player."""

from typing import override

from bitsweep.config.constants import FLANKER_PIVOT_TILES, FLANKER_SCATTER_TARGET
from bitsweep.core.geometry import TilePos
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.context import TickContext


class FlankerGhost(Ghost):
    """The ghost that cuts off the player opposite the chaser."""

    @property
    @override
    def scatter_target(self) -> TilePos:
        """Return the bottom-right scatter corner."""
        return FLANKER_SCATTER_TARGET

    @override
    def chase_target(self, ctx: TickContext) -> TilePos:
        """Return the pivot mirrored away from the chaser.

        The pivot lies two tiles ahead of the player (straight up when facing UP,
        deliberately fixing the arcade's extra leftward shift). The target is
        ``pivot + (pivot - chaser tile)``.
        """
        pivot = ctx.player_tile.step(ctx.player_direction, FLANKER_PIVOT_TILES)
        chaser = ctx.chaser_tile
        return TilePos(2 * pivot.col - chaser.col, 2 * pivot.row - chaser.row)
