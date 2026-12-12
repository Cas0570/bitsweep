"""Ghost behaviour states (State pattern).

A ``Ghost`` delegates its speed, its per-pixel movement, its turn planning,
its target and its reactions to a scatter/chase change, an energizer and the
end of a fright to the current state; states decide their own transitions
through ``ghost.change_state``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Final, override

from pacman.config.constants import (
    EYES_SPEED_PCT,
    EYES_TARGET_TILE,
    HOUSE_BOUNCE_PX,
    HOUSE_ENTRY_X,
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SPEED_PCT,
)
from pacman.core.direction import Direction
from pacman.domain.actors.ghosts.navigation import choose_direction, choose_random_direction

if TYPE_CHECKING:
    from pacman.core.geometry import PixelPos, TilePos
    from pacman.domain.actors.ghosts.ghost import Ghost
    from pacman.domain.context import TickContext

# Waiting ghosts bounce up and down around the slot row (pixel y bounds).
_BOUNCE_TOP_Y: Final = HOUSE_SLOT_CENTER.y - HOUSE_BOUNCE_PX
_BOUNCE_BOTTOM_Y: Final = HOUSE_SLOT_CENTER.y + HOUSE_BOUNCE_PX


def _at_house_entry(position: PixelPos) -> bool:
    """Return whether eyes at ``position`` turn down into the house."""
    # x = 111 is the seam between the two door tiles, not a tile centre; only eyes moving
    # horizontally along the row above the door can be there.
    return position.x == HOUSE_ENTRY_X and position.tile.row == EYES_TARGET_TILE.row


class GhostState(ABC):
    """One behaviour of a ghost; the ghost forwards its per-tick work here."""

    @abstractmethod
    def speed_pct(self, ghost: Ghost, ctx: TickContext) -> float:
        """Return the ghost's speed for this tick, as a percentage of the base speed."""

    def step_pixel(self, ghost: Ghost, ctx: TickContext) -> None:
        """Move the ghost one pixel; navigating states use the maze navigation."""
        ghost.navigate_pixel(ctx)

    def plan(self, ghost: Ghost, tile: TilePos, current: Direction, ctx: TickContext) -> Direction:
        """Choose the direction to take at the center of ``tile``, toward the target tile.

        Args:
            ghost: The ghost that plans.
            tile: The tile the decision is for.
            current: The direction the ghost enters ``tile`` with.
            ctx: The tick's read-only game state.

        Returns:
            The direction to take at the center of ``tile``.
        """
        return choose_direction(
            ctx.maze,
            tile,
            current,
            self.target_tile(ghost, ctx),
            block_up=self._obeys_no_up_tiles and ctx.maze.is_no_up(tile),
        )

    def target_tile(self, ghost: Ghost, ctx: TickContext) -> TilePos:
        """Return the tile the ghost steers toward; the scatter/chase target by default."""
        return ghost.mode_target(ctx)

    def release(self, ghost: Ghost) -> None:  # noqa: ARG002 - Only a waiting ghost uses it.
        """Start leaving the house; only a waiting ghost reacts."""
        return  # A ghost that is not waiting is already out or on its way.

    def on_mode_change(self, ghost: Ghost) -> None:
        """React to a scatter/chase change: a ghost outside the house reverses."""
        ghost.request_reversal()

    def on_energizer(self, ghost: Ghost, frightens: bool) -> None:  # noqa: ARG002 - Roaming and house states use it.
        """React to an energizer; by default nothing changes (eyes and frightened ghosts)."""
        return  # Eyes and already frightened ghosts are unaffected.

    def on_fright_end(self, ghost: Ghost) -> None:  # noqa: ARG002 - Frightened and house states use it.
        """React to the end of a fright; by default nothing changes."""
        return  # Only frightened ghosts return to scatter/chase.

    @property
    def is_waiting(self) -> bool:
        """Return whether the ghost waits in the house for its release."""
        return False

    @property
    def is_frightened(self) -> bool:
        """Return whether the ghost is frightened (blue)."""
        return False

    @property
    def is_eyes(self) -> bool:
        """Return whether only the ghost's eyes remain (eaten)."""
        return False

    @property
    def is_lethal(self) -> bool:
        """Return whether touching the ghost kills the player."""
        return True

    @property
    def is_edible(self) -> bool:
        """Return whether the player can eat the ghost."""
        return False

    @property
    def can_use_door(self) -> bool:
        """Return whether the ghost may pass the house door."""
        return False

    @property
    def _obeys_no_up_tiles(self) -> bool:
        """Return whether the no-up tiles (where UP may not be chosen) restrict this state."""
        return True


class _InsideHouse(GhostState, ABC):
    """A state inside the house: house speed, and a scatter/chase change is only remembered.

    The remembered change decides the exit facing. An energizer frightens the
    ghost, but it stays inside until released.
    """

    def __init__(self, mode_changed: bool = False, frightened: bool = False) -> None:
        self._mode_changed = mode_changed
        self._frightened = frightened

    @property
    def mode_changed(self) -> bool:
        """Return whether the scatter/chase mode changed while the ghost was inside."""
        return self._mode_changed

    @override
    def speed_pct(self, ghost: Ghost, ctx: TickContext) -> float:
        # Ghosts in the house or leaving it move at house speed.
        return HOUSE_SPEED_PCT

    @override
    def on_mode_change(self, ghost: Ghost) -> None:
        # No reversal inside the house; remember the change so the ghost exits facing right.
        self._mode_changed = True

    @override
    def on_energizer(self, ghost: Ghost, frightens: bool) -> None:
        # Frightened too, but it neither reverses nor leaves the house.
        if frightens:
            self._frightened = True

    @override
    def on_fright_end(self, ghost: Ghost) -> None:
        self._frightened = False

    @property
    @override
    def is_frightened(self) -> bool:
        return self._frightened

    @property
    @override
    def is_lethal(self) -> bool:
        return not self._frightened

    @property
    @override
    def is_edible(self) -> bool:
        return self._frightened


class WaitingInHouse(_InsideHouse):
    """Bounce up and down in the house slot until released."""

    @override
    def step_pixel(self, ghost: Ghost, ctx: TickContext) -> None:
        y = ghost.position.y
        # A revived ghost may face LEFT or RIGHT; any facing other than UP bounces as DOWN.
        direction = Direction.UP if ghost.direction is Direction.UP else Direction.DOWN
        if direction is Direction.UP and y <= _BOUNCE_TOP_Y:
            direction = Direction.DOWN
        elif direction is Direction.DOWN and y >= _BOUNCE_BOTTOM_Y:
            direction = Direction.UP
        ghost.walk_pixel(direction)

    @override
    def release(self, ghost: Ghost) -> None:
        ghost.change_state(LeavingHouse(self._mode_changed, self._frightened))

    @property
    @override
    def is_waiting(self) -> bool:
        return True


class LeavingHouse(_InsideHouse):
    """Follow the fixed exit path: sideways to x = 111, then up to the exit point."""

    @override
    def step_pixel(self, ghost: Ghost, ctx: TickContext) -> None:
        position = ghost.position
        if position.x != HOUSE_EXIT.x:
            ghost.walk_pixel(Direction.RIGHT if position.x < HOUSE_EXIT.x else Direction.LEFT)
        elif position.y != HOUSE_EXIT.y:
            ghost.walk_pixel(Direction.UP if position.y > HOUSE_EXIT.y else Direction.DOWN)
        if ghost.position == HOUSE_EXIT:
            # Leave facing LEFT, or RIGHT if the scatter/chase mode changed while inside.
            ghost.restart_navigation(Direction.RIGHT if self._mode_changed else Direction.LEFT)
            # A ghost released during a fright leaves frightened.
            ghost.change_state(Frightened() if self._frightened else Roaming())

    @property
    @override
    def can_use_door(self) -> bool:
        return True


class Roaming(GhostState):
    """Navigate toward the target of the current scatter/chase mode."""

    @override
    def speed_pct(self, ghost: Ghost, ctx: TickContext) -> float:
        # Tunnel speed beats Elroy speed, which beats the normal ghost speed.
        if ctx.maze.is_tunnel(ghost.tile):
            return ctx.level.ghost_tunnel_speed_pct
        return ghost.roaming_speed_pct(ctx)

    @override
    def on_energizer(self, ghost: Ghost, frightens: bool) -> None:
        # Reverse; on levels with a fright also turn frightened.
        ghost.request_reversal()
        if frightens:
            ghost.change_state(Frightened())


class Frightened(GhostState):
    """Wander at random, slowly and edible."""

    @override
    def speed_pct(self, ghost: Ghost, ctx: TickContext) -> float:
        # Tunnel speed beats fright speed.
        if ctx.maze.is_tunnel(ghost.tile):
            return ctx.level.ghost_tunnel_speed_pct
        return ctx.level.fright_ghost_speed_pct

    @override
    def plan(self, ghost: Ghost, tile: TilePos, current: Direction, ctx: TickContext) -> Direction:
        # Random clockwise choice; the no-up tiles do not apply.
        return choose_random_direction(ctx.maze, tile, current, ctx.rng)

    @override
    def on_fright_end(self, ghost: Ghost) -> None:
        # Back to the current scatter/chase mode without reversing.
        ghost.change_state(Roaming())

    @property
    @override
    def is_frightened(self) -> bool:
        return True

    @property
    @override
    def is_lethal(self) -> bool:
        return False

    @property
    @override
    def is_edible(self) -> bool:
        return True


class Eyes(GhostState):
    """Return to the house after being eaten.

    The eyes navigate toward (13, 14) at eyes speed, ignoring the no-up
    tiles, and enter the house when they are on row 14 at x = 111.
    """

    @override
    def speed_pct(self, ghost: Ghost, ctx: TickContext) -> float:
        # Eyes speed beats every other speed rule.
        return EYES_SPEED_PCT

    @override
    def step_pixel(self, ghost: Ghost, ctx: TickContext) -> None:
        # Eaten right at the entry: the eyes go straight down.
        if _at_house_entry(ghost.position):
            entering = EnteringHouse()
            ghost.change_state(entering)
            entering.step_pixel(ghost, ctx)
            return
        ghost.navigate_pixel(ctx)
        if _at_house_entry(ghost.position):
            ghost.change_state(EnteringHouse())

    @override
    def target_tile(self, ghost: Ghost, ctx: TickContext) -> TilePos:
        return EYES_TARGET_TILE

    @property
    @override
    def is_eyes(self) -> bool:
        return True

    @property
    @override
    def is_lethal(self) -> bool:
        return False

    @property
    @override
    def can_use_door(self) -> bool:
        return True

    @property
    @override
    def _obeys_no_up_tiles(self) -> bool:
        return False


class EnteringHouse(_InsideHouse):
    """Eyes going down into the house to their slot, where they revive.

    Straight down to y = 140, then sideways to the ghost's own slot. The ghost
    is still eyes on the way, so it keeps eyes speed (eyes speed beats house
    speed). A scatter/chase change meanwhile counts as one while inside.
    """

    @override
    def speed_pct(self, ghost: Ghost, ctx: TickContext) -> float:
        # Still eyes: eyes speed beats house speed.
        return EYES_SPEED_PCT

    @override
    def step_pixel(self, ghost: Ghost, ctx: TickContext) -> None:
        slot = ghost.house_slot
        position = ghost.position
        if position.y != slot.y:
            ghost.walk_pixel(Direction.DOWN if position.y < slot.y else Direction.UP)
        elif position.x != slot.x:
            ghost.walk_pixel(Direction.RIGHT if position.x < slot.x else Direction.LEFT)
        if ghost.position == slot:
            # Revive, no longer frightened.
            ghost.revive(self._mode_changed)

    @override
    def on_energizer(self, ghost: Ghost, frightens: bool) -> None:
        return  # Eyes ignore energizers.

    @property
    @override
    def is_eyes(self) -> bool:
        return True

    @property
    @override
    def is_lethal(self) -> bool:
        return False

    @property
    @override
    def can_use_door(self) -> bool:
        return True
