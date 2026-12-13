"""The phases of the game flow (READY, PLAYING, freezes, DYING, LEVEL_CLEAR, GAME_OVER).

Each phase is one State object.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import override

from pacman.config.constants import (
    DEATH_ANIMATION_TICKS,
    DEATH_FREEZE_TICKS,
    GAME_OVER_TICKS,
    GHOST_EATEN_FREEZE_TICKS,
    LEVEL_CLEAR_FREEZE_TICKS,
    MAZE_FLASH_TICKS,
    READY_NEW_GAME_TICKS,
    READY_TICKS,
)
from pacman.core.intent import Intent
from pacman.domain.enums import GamePhaseKind
from pacman.domain.events import DomainEvent, GhostEaten, LevelCleared
from pacman.domain.events import GameOver as GameOverEvent
from pacman.domain.world import World


class GamePhase(ABC):
    """One phase of the game flow; ``tick`` runs it and returns the phase for the next tick.

    Timed phases count their ticks and call ``_finish`` on their last one.
    The visibility flags tell views what to draw; by default everything shows.
    """

    def __init__(self, duration_ticks: int | None) -> None:
        """Start the phase.

        Args:
            duration_ticks: How many ticks the phase lasts; ``None`` until an event ends it.
        """
        self._duration_ticks = duration_ticks
        self._elapsed_ticks = 0

    @property
    @abstractmethod
    def kind(self) -> GamePhaseKind:
        """Return which game-flow phase this is."""

    @property
    def elapsed_ticks(self) -> int:
        """Return how many ticks of this phase have run."""
        return self._elapsed_ticks

    @property
    def duration_ticks(self) -> int | None:
        """Return the phase's length in ticks, or ``None`` if an event ends it."""
        return self._duration_ticks

    @property
    def player_visible(self) -> bool:
        """Return whether the player is drawn."""
        return True

    @property
    def ghosts_visible(self) -> bool:
        """Return whether the ghosts are drawn."""
        return True

    @property
    def moves_actors(self) -> bool:
        """Return whether the actors move and animate this phase (only PLAYING)."""
        return False

    @property
    def is_player_dying(self) -> bool:
        """Return whether the player's death animation plays."""
        return False

    @property
    def is_maze_flashing(self) -> bool:
        """Return whether the maze flashes."""
        return False

    @property
    def eaten_ghosts(self) -> tuple[GhostEaten, ...]:
        """Return the ghosts shown as their points instead of themselves."""
        return ()

    @property
    def is_finished(self) -> bool:
        """Return whether the game is over and the flow has nothing left to run."""
        return False

    def tick(self, world: World, intent: Intent, events: list[DomainEvent]) -> GamePhase:
        """Run one tick of this phase.

        Args:
            world: The simulated world.
            intent: The player's input for this tick.
            events: The tick's events so far; the phase appends its own.

        Returns:
            The phase that runs the next tick (this one or the next phase).
        """
        next_phase = self._run(world, intent, events)
        if next_phase is not None:
            return next_phase
        self._elapsed_ticks += 1
        # A timed phase finishes on the tick its elapsed count reaches its duration. A ``None``
        # duration never matches, so PLAYING ends only through an event. A phase whose
        # ``_finish`` returns itself (GAME_OVER) keeps counting past its duration.
        if self._elapsed_ticks == self._duration_ticks:
            return self._finish(world, events)
        return self

    def _run(  # ruff: ignore[no-self-use]
        self,
        world: World,  # noqa: ARG002
        intent: Intent,  # noqa: ARG002
        events: list[DomainEvent],  # noqa: ARG002
    ) -> GamePhase | None:
        """Run the world for this tick; return the next phase if an event ends this one."""
        return None

    def _finish(self, world: World, events: list[DomainEvent]) -> GamePhase:  # noqa: ARG002
        """Return the phase after the last tick of a timed phase; by default stay."""
        return self


class Ready(GamePhase):
    """READY!: actors at their start positions, nothing moves."""

    def __init__(self, duration_ticks: int, actors_hidden_first_half: bool) -> None:
        """Start a READY phase.

        Args:
            duration_ticks: The phase's length.
            actors_hidden_first_half: Whether the actors appear only for the second half.
        """
        super().__init__(duration_ticks)
        # On a new game the actors appear only for the second half of READY.
        self.__actors_appear_at = duration_ticks // 2 if actors_hidden_first_half else 0

    @classmethod
    def new_game(cls) -> Ready:
        """Return the READY of a new game: the actors appear for its second half."""
        return cls(READY_NEW_GAME_TICKS, actors_hidden_first_half=True)

    @classmethod
    def new_round(cls) -> Ready:
        """Return the READY of a new life or level: the actors show from the start."""
        return cls(READY_TICKS, actors_hidden_first_half=False)

    @property
    @override
    def kind(self) -> GamePhaseKind:
        return GamePhaseKind.READY

    @property
    @override
    def player_visible(self) -> bool:
        return self.__actors_shown

    @property
    @override
    def ghosts_visible(self) -> bool:
        return self.__actors_shown

    @property
    def __actors_shown(self) -> bool:
        return self.elapsed_ticks >= self.__actors_appear_at

    @override
    def _finish(self, world: World, events: list[DomainEvent]) -> GamePhase:
        return Playing()


class Playing(GamePhase):
    """PLAYING: one world tick per game tick until a death, an eaten ghost or a cleared maze."""

    def __init__(self) -> None:
        """Start playing; only an event ends this phase."""
        super().__init__(None)

    @property
    @override
    def kind(self) -> GamePhaseKind:
        return GamePhaseKind.PLAYING

    @property
    @override
    def moves_actors(self) -> bool:
        return True

    @override
    def _run(self, world: World, intent: Intent, events: list[DomainEvent]) -> GamePhase | None:
        events.extend(world.step(intent))
        if world.pellets.is_cleared:
            world.bonus.remove()  # The bonus item is removed at level end.
            events.append(LevelCleared(world.level_number))
            return LevelClear()
        if world.is_player_caught:
            world.bonus.remove()  # The bonus item disappears when the player dies.
            return Dying()
        if world.eaten_ghosts:
            return GhostEatenFreeze(world.eaten_ghosts)
        return None


class GhostEatenFreeze(GamePhase):
    """GHOST_EATEN: everything freezes, eaten ghosts show their points, the player hides."""

    def __init__(self, eaten: tuple[GhostEaten, ...]) -> None:
        """Freeze for ``GHOST_EATEN_FREEZE_TICKS``.

        Args:
            eaten: The ghosts eaten on the tick that started the freeze.
        """
        super().__init__(GHOST_EATEN_FREEZE_TICKS)
        self.__eaten = eaten

    @property
    @override
    def kind(self) -> GamePhaseKind:
        return GamePhaseKind.GHOST_EATEN

    @property
    @override
    def player_visible(self) -> bool:
        return False

    @property
    @override
    def eaten_ghosts(self) -> tuple[GhostEaten, ...]:
        return self.__eaten

    @override
    def _finish(self, world: World, events: list[DomainEvent]) -> GamePhase:
        return Playing()


class Dying(GamePhase):
    """DYING: a freeze with the ghosts visible, then the ghosts hide and the player dies."""

    def __init__(self) -> None:
        """Run the freeze and the death animation."""
        super().__init__(DEATH_FREEZE_TICKS + DEATH_ANIMATION_TICKS)

    @property
    @override
    def kind(self) -> GamePhaseKind:
        return GamePhaseKind.DYING

    @property
    @override
    def ghosts_visible(self) -> bool:
        return self.elapsed_ticks < DEATH_FREEZE_TICKS

    @property
    @override
    def is_player_dying(self) -> bool:
        return self.elapsed_ticks >= DEATH_FREEZE_TICKS

    @override
    def _finish(self, world: World, events: list[DomainEvent]) -> GamePhase:
        if world.scores.lose_life() == 0:
            events.append(GameOverEvent(world.scores.score))
            return GameOver()
        world.restart_life()
        return Ready.new_round()


class LevelClear(GamePhase):
    """LEVEL_CLEAR: a freeze, then the maze flashes; the next level follows."""

    def __init__(self) -> None:
        """Run the freeze and the maze flash."""
        super().__init__(LEVEL_CLEAR_FREEZE_TICKS + MAZE_FLASH_TICKS)

    @property
    @override
    def kind(self) -> GamePhaseKind:
        return GamePhaseKind.LEVEL_CLEAR

    @property
    @override
    def ghosts_visible(self) -> bool:
        return not self.is_maze_flashing

    @property
    @override
    def is_maze_flashing(self) -> bool:
        return self.elapsed_ticks >= LEVEL_CLEAR_FREEZE_TICKS

    @override
    def _finish(self, world: World, events: list[DomainEvent]) -> GamePhase:
        world.start_level(world.level_number + 1)  # Unbounded: no level-256 overflow.
        return Ready.new_round()


class GameOver(GamePhase):
    """GAME_OVER: the text shows, then the game is finished."""

    def __init__(self) -> None:
        """Show GAME OVER for ``GAME_OVER_TICKS``."""
        super().__init__(GAME_OVER_TICKS)

    @property
    @override
    def kind(self) -> GamePhaseKind:
        return GamePhaseKind.GAME_OVER

    @property
    @override
    def player_visible(self) -> bool:
        return False

    @property
    @override
    def ghosts_visible(self) -> bool:
        return False

    @property
    @override
    def is_finished(self) -> bool:
        return self.elapsed_ticks >= GAME_OVER_TICKS
