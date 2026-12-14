"""The bonus item: spawn, lifetime, pickup and points display."""

from __future__ import annotations

from typing import TYPE_CHECKING

from bitsweep.config.constants import (
    BONUS_LIFETIME_RANDOM_TICKS,
    BONUS_MIN_LIFETIME_TICKS,
    BONUS_POINTS_DISPLAY_TICKS,
    BONUS_POSITION,
    BONUS_SPAWN_PELLETS,
    BONUS_TILE,
)
from bitsweep.domain.events import BonusEaten, BonusExpired, BonusSpawned
from bitsweep.domain.levels import LevelSpec, level_spec

if TYPE_CHECKING:
    from bitsweep.core.geometry import PixelPos, TilePos
    from bitsweep.core.rng import GameRng
    from bitsweep.domain.enums import BonusKind


class BonusItem:
    """Show the level's bonus item twice per level and report when it is eaten or expires.

    ``on_pellets_eaten`` spawns the item when the level's eaten-pellet count
    reaches each value of ``BONUS_SPAWN_PELLETS``, with a lifetime of
    ``BONUS_MIN_LIFETIME_TICKS`` plus a random ``0 .. BONUS_LIFETIME_RANDOM_TICKS - 1``
    ticks. Each ``tick`` either lets the player on ``BONUS_TILE`` eat it or counts
    its lifetime down. After a pickup the points stay visible for
    ``BONUS_POINTS_DISPLAY_TICKS``. ``remove`` clears it silently (player death,
    level end).
    """

    def __init__(self, level: int) -> None:
        """Use the bonus item of ``level``, with both spawns still to come.

        Args:
            level: The 1-based level number.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self.__spec: LevelSpec = level_spec(level)
        self.__spawned: set[int] = set()
        self.__remaining = 0
        self.__display_remaining = 0

    @property
    def kind(self) -> BonusKind:
        """Return the level's item kind."""
        return self.__spec.bonus_kind

    @property
    def points(self) -> int:
        """Return the points the level's item awards."""
        return self.__spec.bonus_points

    @property
    def position(self) -> PixelPos:
        """Return the item's center point in pixels, for drawing.

        Pickup does not use this point: the player eats the item by standing on
        ``BONUS_TILE``.
        """
        return BONUS_POSITION

    @property
    def is_active(self) -> bool:
        """Return whether the item is in the maze."""
        return self.__remaining > 0

    @property
    def remaining_ticks(self) -> int:
        """Return the ticks until the item expires, 0 when it is not in the maze."""
        return self.__remaining

    @property
    def shown_points(self) -> int | None:
        """Return the points to show after a pickup, or ``None`` when none are shown."""
        return self.points if self.__display_remaining > 0 else None

    @property
    def points_display_ticks(self) -> int:
        """Return the ticks the points of a picked-up item stay shown, 0 when none are shown."""
        return self.__display_remaining

    @property
    def spawned_at(self) -> tuple[int, ...]:
        """Return the eaten-pellet counts at which the item appeared this level, ascending."""
        return tuple(sorted(self.__spawned))

    def on_pellets_eaten(self, eaten: int, rng: GameRng) -> BonusSpawned | None:
        """Spawn the item when the level's eaten pellets reach a spawn count.

        Args:
            eaten: Pellets (dots and energizers) eaten this level so far.
            rng: The game RNG that draws the lifetime.

        Returns:
            ``BonusSpawned`` the first time ``eaten`` reaches a value of
            ``BONUS_SPAWN_PELLETS`` this level, otherwise ``None``.
        """
        if eaten not in BONUS_SPAWN_PELLETS or eaten in self.__spawned:
            return None
        self.__spawned.add(eaten)
        self.__remaining = BONUS_MIN_LIFETIME_TICKS + rng.randrange(BONUS_LIFETIME_RANDOM_TICKS)
        self.__display_remaining = 0
        return BonusSpawned(self.kind, self.position)

    def tick(self, player_tile: TilePos) -> BonusEaten | BonusExpired | None:
        """Run one tick of the pickup check and the lifetime.

        Args:
            player_tile: The player's tile this tick.

        Returns:
            ``BonusEaten`` when the player is on the item's tile, ``BonusExpired``
            on the tick its lifetime runs out, otherwise ``None``.
        """
        if self.__display_remaining > 0:
            self.__display_remaining -= 1
        if not self.is_active:
            return None
        # Pickup is by tile, not by pixel overlap with ``position``.
        if player_tile == BONUS_TILE:
            self.__remaining = 0
            self.__display_remaining = BONUS_POINTS_DISPLAY_TICKS
            return BonusEaten(self.kind, self.points, self.position)
        self.__remaining -= 1
        if self.__remaining == 0:
            return BonusExpired(self.kind, self.position)
        return None

    def remove(self) -> None:
        """Take the item and any shown points away without an event (death, level end)."""
        self.__remaining = 0
        self.__display_remaining = 0

    def reset(self, level: int) -> None:
        """Start ``level`` with no item and both spawns still to come.

        Args:
            level: The 1-based level number.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self.__spec = level_spec(level)
        self.__spawned.clear()
        self.remove()
