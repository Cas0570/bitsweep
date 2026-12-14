"""The chaser: targets the player's tile and speeds up as Elroy when few pellets remain."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

from bitsweep.config.constants import CHASER_SCATTER_TARGET, HOUSE_SLOT_CENTER
from bitsweep.domain.actors.ghosts.ghost import ElroyStage, Ghost

if TYPE_CHECKING:
    from bitsweep.core.direction import Direction
    from bitsweep.core.geometry import PixelPos, TilePos
    from bitsweep.domain.actors.ghosts.states import GhostState
    from bitsweep.domain.context import TickContext


class ChaserGhost(Ghost):
    """The ghost that heads straight for the player and upgrades to Elroy."""

    def __init__(
        self,
        start: PixelPos,
        facing: Direction,
        state: GhostState | None = None,
        house_slot: PixelPos = HOUSE_SLOT_CENTER,
    ) -> None:
        """Place the chaser at its start pose with Elroy not suspended.

        Args:
            start: The start position.
            facing: The start direction.
            state: The start state; ``Roaming`` when omitted.
            house_slot: The slot where its eyes revive.
        """
        super().__init__(start, facing, state, house_slot)
        self.__elroy_suspended = False

    @property
    @override
    def scatter_target(self) -> TilePos:
        """Return the top-right scatter corner."""
        return CHASER_SCATTER_TARGET

    @property
    @override
    def elroy_suspended(self) -> bool:
        """Return whether Elroy is suspended after a life was lost."""
        return self.__elroy_suspended

    @override
    def chase_target(self, ctx: TickContext) -> TilePos:
        """Return the player's tile."""
        return ctx.player_tile

    @override
    def elroy_level(self, ctx: TickContext) -> ElroyStage:
        # Elroy stage from the level's pellets-remaining thresholds, unless suspended after a
        # lost life (until the shy ghost starts leaving the house).
        if self.__elroy_suspended:
            return ElroyStage.NONE
        if ctx.pellets_remaining <= ctx.level.elroy2_dots:
            return ElroyStage.TWO
        if ctx.pellets_remaining <= ctx.level.elroy1_dots:
            return ElroyStage.ONE
        return ElroyStage.NONE

    @override
    def suspend_elroy(self) -> None:
        self.__elroy_suspended = True

    @override
    def resume_elroy(self) -> None:
        self.__elroy_suspended = False
