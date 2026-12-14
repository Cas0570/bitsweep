"""Player-ghost collisions after all movement of a tick."""

from __future__ import annotations

from typing import TYPE_CHECKING

from bitsweep.config.constants import GHOST_POINTS
from bitsweep.domain.events import DomainEvent, GhostEaten, PlayerDied

if TYPE_CHECKING:
    from collections.abc import Mapping

    from bitsweep.core.geometry import TilePos
    from bitsweep.domain.actors.ghosts.ghost import Ghost
    from bitsweep.domain.actors.player import Player
    from bitsweep.domain.enums import GhostId


def touches(
    player_before: TilePos, player_now: TilePos, ghost_before: TilePos, ghost_now: TilePos
) -> bool:
    """Return whether a player and a ghost collide this tick.

    They collide when they share a tile after all movement, or when they swapped
    tiles during the tick (the arcade's pass-through bug, fixed).

    Args:
        player_before: The player's tile at the start of the tick.
        player_now: The player's tile after all movement.
        ghost_before: The ghost's tile at the start of the tick.
        ghost_now: The ghost's tile after all movement.

    Returns:
        Whether the two collide.
    """
    swapped = player_before == ghost_now and ghost_before == player_now
    return player_now == ghost_now or swapped


class CollisionResolver:
    """Resolve the tick's collisions in personality order and count the ghost combo.

    The combo counts ghosts eaten since the last energizer and picks their
    points from ``GHOST_POINTS`` in order; past the last entry it stays there.
    """

    def __init__(self) -> None:
        """Start with no ghost eaten since an energizer."""
        self.__eaten_since_energizer = 0
        self.__last_eaten: tuple[GhostEaten, ...] = ()
        self.__caught_player = False

    @property
    def last_eaten(self) -> tuple[GhostEaten, ...]:
        """Return the ghosts eaten by the latest ``resolve``, in personality order."""
        return self.__last_eaten

    @property
    def caught_player(self) -> bool:
        """Return whether a ghost killed the player in the latest ``resolve``."""
        return self.__caught_player

    @property
    def eaten_since_energizer(self) -> int:
        """Return how many ghosts were eaten since the last energizer."""
        return self.__eaten_since_energizer

    def on_energizer(self) -> None:
        """Restart the ghost combo at its first value (200 points)."""
        self.__eaten_since_energizer = 0

    def resolve(
        self,
        player: Player,
        player_before: TilePos,
        ghosts: Mapping[GhostId, Ghost],
        ghosts_before: Mapping[GhostId, TilePos],
        *,
        invincible: bool = False,
    ) -> list[DomainEvent]:
        """Resolve every ghost touching the player, in personality order.

        A frightened ghost is eaten and turns into eyes; a scatter/chase ghost
        kills the player and stops the resolution; eyes, ghosts entering the
        house and waiting ghosts have no effect.

        Args:
            player: The player after this tick's movement.
            player_before: The player's tile at the start of the tick.
            ghosts: The ghosts by id, in personality order, after this tick's movement.
            ghosts_before: Each ghost's tile at the start of the tick.
            invincible: Debug flag; a lethal touch then does nothing.

        Returns:
            The ``GhostEaten`` events in order, then a ``PlayerDied`` if a ghost
            killed the player.
        """
        eaten: list[GhostEaten] = []
        died: list[DomainEvent] = []
        for ghost_id, ghost in ghosts.items():
            if ghost.is_waiting or not touches(
                player_before, player.tile, ghosts_before[ghost_id], ghost.tile
            ):
                continue
            if ghost.state.is_edible:
                eaten.append(GhostEaten(ghost_id, self.__next_points(), ghost.position))
                ghost.eat()
            elif ghost.state.is_lethal and not invincible:
                died.append(PlayerDied(player.position))
                break
        self.__last_eaten = tuple(eaten)
        self.__caught_player = bool(died)
        return [*eaten, *died]

    def __next_points(self) -> int:
        """Return the next ghost's points and advance the combo."""
        index = min(self.__eaten_since_energizer, len(GHOST_POINTS) - 1)
        self.__eaten_since_energizer += 1
        return GHOST_POINTS[index]
