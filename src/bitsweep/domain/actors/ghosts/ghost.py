"""The abstract ghost: tile-ahead navigation driven by a behaviour state."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import IntEnum
from typing import override

from bitsweep.config.constants import HOUSE_SLOT_CENTER
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos, TilePos
from bitsweep.domain.actors.actor import Actor, neighbor
from bitsweep.domain.actors.ghosts.states import Eyes, GhostState, Roaming
from bitsweep.domain.context import TickContext
from bitsweep.domain.enums import GhostMode


class ElroyStage(IntEnum):
    """How far the chaser has sped up ("Elroy") as the pellets run out."""

    NONE = 0
    ONE = 1
    TWO = 2


class Ghost(Actor, ABC):
    """A target-seeking ghost that delegates its behaviour to a ``GhostState``.

    While navigating, the ghost keeps two directions: ``turn``, taken at the
    center of the tile it occupies, and ``planned``, taken at the center of the
    following tile. Both are decided when the ghost enters a tile, one tile
    ahead; the current state chooses them.
    """

    def __init__(
        self,
        start: PixelPos,
        facing: Direction,
        state: GhostState | None = None,
        house_slot: PixelPos = HOUSE_SLOT_CENTER,
    ) -> None:
        """Place the ghost at its start pose.

        Args:
            start: The start position.
            facing: The start direction.
            state: The start state; ``Roaming`` when omitted.
            house_slot: The slot where the ghost's eyes revive.
        """
        super().__init__(start, facing)
        self.__state: GhostState = state or Roaming()
        self.__house_slot = house_slot
        self.__turn = facing
        self.__planned = facing
        self.__needs_plan = True
        self.__reversal_pending = False

    @property
    def state(self) -> GhostState:
        """Return the ghost's current behaviour state."""
        return self.__state

    @property
    def house_slot(self) -> PixelPos:
        """Return the house slot where this ghost's eyes revive."""
        return self.__house_slot

    @property
    def is_waiting(self) -> bool:
        """Return whether the ghost waits in the house for its release."""
        return self.__state.is_waiting

    @property
    def is_frightened(self) -> bool:
        """Return whether the ghost is frightened, inside or outside the house."""
        return self.__state.is_frightened

    @property
    def is_eyes(self) -> bool:
        """Return whether only the eaten ghost's eyes remain, until it revives."""
        return self.__state.is_eyes

    @property
    def turn_direction(self) -> Direction:
        """Return the direction taken at the center of the tile the ghost occupies."""
        return self.__turn

    @property
    def planned_direction(self) -> Direction:
        """Return the direction planned for the center of the next tile."""
        return self.__planned

    @property
    def needs_plan(self) -> bool:
        """Return whether the ghost plans afresh from its current tile on its next pixel."""
        return self.__needs_plan

    @property
    def reversal_pending(self) -> bool:
        """Return whether a forced reversal waits for the next tile."""
        return self.__reversal_pending

    @property
    @abstractmethod
    def scatter_target(self) -> TilePos:
        """Return the fixed target tile used in scatter mode."""

    @abstractmethod
    def chase_target(self, ctx: TickContext) -> TilePos:
        """Return this personality's target tile in chase mode."""

    def mode_target(self, ctx: TickContext) -> TilePos:
        """Return the scatter or chase target for the current global mode.

        A chaser in Elroy keeps its chase target during scatter.
        """
        if ctx.global_mode is GhostMode.SCATTER and self.elroy_level(ctx) is ElroyStage.NONE:
            return self.scatter_target
        return self.chase_target(ctx)

    def elroy_level(self, ctx: TickContext) -> ElroyStage:  # noqa: ARG002 - The chaser uses it.
        """Return the Elroy stage; only the chaser upgrades."""
        return ElroyStage.NONE

    @property
    def elroy_suspended(self) -> bool:
        """Return whether Elroy is suspended after a life was lost; only the chaser has Elroy."""
        return False

    def suspend_elroy(self) -> None:
        """Suspend Elroy after a life is lost; only the chaser has it."""
        return  # Ghosts without Elroy have nothing to suspend.

    def resume_elroy(self) -> None:
        """End an Elroy suspension; called when the shy ghost starts leaving the house."""
        return  # Ghosts without Elroy have nothing to resume.

    def roaming_speed_pct(self, ctx: TickContext) -> float:
        """Return the Elroy or normal ghost speed; tunnels and fright take precedence elsewhere."""
        match self.elroy_level(ctx):
            case ElroyStage.TWO:
                return ctx.level.elroy2_speed_pct
            case ElroyStage.ONE:
                return ctx.level.elroy1_speed_pct
            case _:  # ElroyStage.NONE
                return ctx.level.ghost_speed_pct

    def target_tile(self, ctx: TickContext) -> TilePos:
        """Return the tile the ghost steers toward in its current state."""
        return self.__state.target_tile(self, ctx)

    @override
    def speed_pct(self, ctx: TickContext) -> float:
        """Return this tick's speed, chosen by the current state."""
        return self.__state.speed_pct(self, ctx)

    def change_state(self, state: GhostState) -> None:
        """Switch to another behaviour state; states call this for their transitions."""
        self.__state = state

    def release(self) -> None:
        """Let a waiting ghost leave the house; others ignore it."""
        self.__state.release(self)

    def on_mode_change(self) -> None:
        """React to a scatter/chase change: reverse outside the house, remember it inside."""
        self.__state.on_mode_change(self)

    def on_energizer(self, frightens: bool) -> None:
        """React to an energizer.

        A ghost in scatter/chase reverses and, if ``frightens``, turns frightened.
        A ghost in the house only turns frightened (if ``frightens``) and neither
        reverses nor leaves. Frightened ghosts and eyes are unaffected.

        Args:
            frightens: Whether the energizer starts a fright on this level.
        """
        self.__state.on_energizer(self, frightens)

    def on_fright_end(self) -> None:
        """Return a frightened ghost to scatter/chase without reversing."""
        self.__state.on_fright_end(self)

    def eat(self) -> None:
        """Turn an edible ghost into eyes that return to the house.

        The turn already chosen for the current tile stays; the eyes plan the
        tile after it toward their own target on the next pixel.

        Raises:
            ValueError: if the ghost is not edible (not frightened).
        """
        if not self.__state.is_edible:
            msg = "only a frightened ghost can be eaten"
            raise ValueError(msg)
        self.change_state(Eyes())
        self.__needs_plan = True

    def request_reversal(self) -> None:
        """Order a reversal that takes effect on entering the next tile."""
        self.__reversal_pending = True

    def restart_navigation(self, facing: Direction) -> None:
        """Face ``facing`` and plan afresh from the current tile on the next pixel."""
        # The house exit point x = 111 lies between the centres of tiles 13 and 14 on row 14:
        # facing LEFT the ghost passes tile 13's centre and plans from there; facing RIGHT it
        # enters tile 14 one pixel later and plans on entry.
        self._set_direction(facing)
        self.__turn = facing
        self.__planned = facing
        self.__needs_plan = True
        self.__reversal_pending = False

    def walk_pixel(self, direction: Direction) -> None:
        """Face ``direction`` and move one pixel along a fixed path (house states)."""
        self._set_direction(direction)
        self._move_px(direction)

    def navigate_pixel(self, ctx: TickContext) -> None:
        """Move one pixel through the maze, turning at tile centres and planning one tile ahead."""
        # After eat() or restart_navigation() the plan for the next tile is stale; plan from the
        # current tile first.
        if self.__needs_plan:
            self.__needs_plan = False
            self.__plan_after(self.tile, self.__turn, ctx)
        if self._is_at_tile_center() and self.__turn is not self.direction:
            self._set_direction(self.__turn)

        before = self.tile
        self._move_px(self.direction)
        if self.tile != before:
            self.__enter_tile(ctx)

    @override
    def reset(self, start: PixelPos, facing: Direction, state: GhostState | None = None) -> None:
        """Restore a spawn pose and state and clear plans and pending reversals."""
        super().reset(start, facing)
        self.change_state(state or Roaming())
        self.restart_navigation(facing)

    @override
    def _step_pixel(self, ctx: TickContext) -> None:
        self.__state.step_pixel(self, ctx)

    def __enter_tile(self, ctx: TickContext) -> None:
        # A pending reversal turns the ghost back right after it crosses into the new tile; it
        # re-plans for the tile it just left.
        if self.__reversal_pending:
            self.__reversal_pending = False
            reverse = self.direction.opposite
            self._set_direction(reverse)
            self.__turn = reverse
            self.__planned = self.__decide(neighbor(self.tile, reverse), reverse, ctx)
            return
        # Take the planned turn at this tile's centre and plan the tile after it.
        self.__plan_after(self.tile, self.__planned, ctx)

    def __plan_after(self, tile: TilePos, turn: Direction, ctx: TickContext) -> None:
        """Take ``turn`` at the center of ``tile`` and plan for the tile after it."""
        self.__turn = turn
        self.__planned = self.__decide(neighbor(tile, turn), turn, ctx)

    def __decide(self, tile: TilePos, current: Direction, ctx: TickContext) -> Direction:
        return self.__state.plan(self, tile, current, ctx)
