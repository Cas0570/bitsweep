"""The game flow: READY, PLAYING, freezes, deaths, levels and game over."""

from __future__ import annotations

from pacman.core.intent import Intent
from pacman.core.rng import GameRng
from pacman.domain.events import DomainEvent
from pacman.domain.game_phases import GamePhase, Ready
from pacman.domain.maze import Maze
from pacman.domain.scoring import ScoreKeeper
from pacman.domain.world import World


class GameFlow:
    """Own the ``World`` and the current ``GamePhase`` and advance whichever phase is active.

    The phases are State objects: each runs one tick and returns the phase for
    the next tick, and applies the new-life and new-level resets through the
    world.
    """

    def __init__(
        self,
        maze: Maze,
        rng: GameRng | None = None,
        scores: ScoreKeeper | None = None,
        *,
        starting_lives: int | None = None,
    ) -> None:
        """Start a new game on level 1 with the new-game READY.

        Args:
            maze: The maze layout to play in.
            rng: The game RNG; a ``GameRng(RNG_SEED)`` when omitted.
            scores: The session's score keeper (keeps the high score); a new one when omitted.
            starting_lives: Lives for this and later games; the score keeper's
                own value (``STARTING_LIVES`` by default) when omitted.
        """
        if scores is None:
            scores = (
                ScoreKeeper()
                if starting_lives is None
                else ScoreKeeper(starting_lives=starting_lives)
            )
        elif starting_lives is not None:
            scores.new_game(starting_lives)
        self.__world = World(maze, 1, rng, scores)
        self.__phase: GamePhase = Ready.new_game()

    @property
    def world(self) -> World:
        """Return the simulated world."""
        return self.__world

    @property
    def phase(self) -> GamePhase:
        """Return the active phase."""
        return self.__phase

    @property
    def is_over(self) -> bool:
        """Return whether GAME_OVER has run its course."""
        return self.__phase.is_finished

    def tick(self, intent: Intent) -> list[DomainEvent]:
        """Advance the active phase by one tick and return the tick's events.

        Args:
            intent: The player's input for this tick; only PLAYING reads it.

        Returns:
            The world's events on a PLAYING tick plus the flow's own
            (``LevelCleared``, ``GameOver``).
        """
        events: list[DomainEvent] = []
        self.__phase = self.__phase.tick(self.__world, intent, events)
        return events

    def new_game(self) -> None:
        """Start a new game on level 1, keeping the session high score."""
        self.__world.scores.new_game()
        self.__world.invincible = False
        self.__world.start_level(1)
        self.__phase = Ready.new_game()
