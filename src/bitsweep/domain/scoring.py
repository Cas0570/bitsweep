"""Score, lives, the one-time extra life and the session high score."""

from __future__ import annotations

from typing import TYPE_CHECKING

from bitsweep.config.constants import EXTRA_LIFE_SCORE, STARTING_LIVES
from bitsweep.domain.events import DomainEvent, ExtraLifeAwarded

if TYPE_CHECKING:
    from collections.abc import Iterable


class ScoreKeeper:
    """Keep one game's score and lives, and the high score across games of a session.

    Points come from the events that award them (``event.awarded_points``): dots,
    energizers, ghosts (the combo is set by the collision resolver) and bonus
    items.
    """

    def __init__(self, high_score: int = 0, starting_lives: int = STARTING_LIVES) -> None:
        """Start a new game.

        Args:
            high_score: The session's high score so far.
            starting_lives: Lives at the start of each game, counting the one in play
                (``STARTING_LIVES`` by default; the settings screen may choose another).

        Raises:
            ValueError: If ``starting_lives`` is below 1.
        """
        self.__starting_lives = _checked_lives(starting_lives)
        self.__high_score = high_score
        self.__score = 0
        self.__lives = starting_lives
        self.__extra_life_awarded = False

    @property
    def starting_lives(self) -> int:
        """Return the lives each new game starts with."""
        return self.__starting_lives

    @property
    def score(self) -> int:
        """Return the current game's score."""
        return self.__score

    @property
    def high_score(self) -> int:
        """Return the highest score of the session, including the current game."""
        return self.__high_score

    @property
    def lives(self) -> int:
        """Return the lives left, counting the one in play."""
        return self.__lives

    @property
    def extra_life_awarded(self) -> bool:
        """Return whether this game's extra life was already awarded."""
        return self.__extra_life_awarded

    def award(self, events: Iterable[DomainEvent]) -> list[DomainEvent]:
        """Add the points of the given events to the score.

        Call it once per tick with all of the tick's events: the extra-life check
        then runs once, on the score after the whole tick.

        Args:
            events: The tick's events; events without points add nothing.

        Returns:
            An ``ExtraLifeAwarded`` the first time this game's score reaches
            ``EXTRA_LIFE_SCORE``, else nothing.
        """
        self.__score += sum(event.awarded_points for event in events)
        self.__high_score = max(self.__high_score, self.__score)
        if self.__extra_life_awarded or self.__score < EXTRA_LIFE_SCORE:
            return []
        self.__extra_life_awarded = True
        self.__lives += 1
        return [ExtraLifeAwarded(lives=self.__lives)]

    def lose_life(self) -> int:
        """Take one life and return the lives left; 0 means the game is over.

        Raises:
            ValueError: If no lives are left.
        """
        if self.__lives == 0:
            msg = "no lives left to lose"
            raise ValueError(msg)
        self.__lives -= 1
        return self.__lives

    def new_game(self, starting_lives: int | None = None) -> None:
        """Reset score, lives and the extra life; keep the session high score.

        Args:
            starting_lives: When given, the lives this and later games start with.

        Raises:
            ValueError: If ``starting_lives`` is below 1.
        """
        if starting_lives is not None:
            self.__starting_lives = _checked_lives(starting_lives)
        self.__score = 0
        self.__lives = self.__starting_lives
        self.__extra_life_awarded = False


def _checked_lives(starting_lives: int) -> int:
    if starting_lives < 1:
        msg = f"a game needs at least one life, got {starting_lives}"
        raise ValueError(msg)
    return starting_lives
