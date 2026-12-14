"""Score, lives, extra life, the ghost-eating combo and the session high score."""

import pytest

from bitsweep.config.constants import (
    DOT_POINTS,
    ENERGIZER_POINTS,
    EXTRA_LIFE_SCORE,
    GHOST_POINTS,
    STARTING_LIVES,
)
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos, TilePos
from bitsweep.domain.actors.ghosts.ambusher import AmbusherGhost
from bitsweep.domain.actors.ghosts.chaser import ChaserGhost
from bitsweep.domain.actors.ghosts.flanker import FlankerGhost
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.actors.ghosts.shy import ShyGhost
from bitsweep.domain.actors.ghosts.states import Frightened
from bitsweep.domain.actors.player import Player
from bitsweep.domain.collision import CollisionResolver
from bitsweep.domain.enums import BonusKind, GhostId, PelletKind
from bitsweep.domain.events import (
    BonusEaten,
    DomainEvent,
    ExtraLifeAwarded,
    FrightStarted,
    GhostEaten,
    PelletEaten,
)
from bitsweep.domain.levels import level_spec
from bitsweep.domain.scoring import ScoreKeeper

_HERE = TilePos(10, 20)
_POSITION = PixelPos(0, 0)


def _dot() -> PelletEaten:
    return PelletEaten(PelletKind.DOT, DOT_POINTS, _POSITION)


def _frightened_ghosts() -> dict[GhostId, Ghost]:
    kinds: tuple[type[ChaserGhost | AmbusherGhost | FlankerGhost | ShyGhost], ...] = (
        ChaserGhost,
        AmbusherGhost,
        FlankerGhost,
        ShyGhost,
    )
    return {
        ghost_id: kind(_HERE.center, Direction.LEFT, Frightened())
        for ghost_id, kind in zip(GhostId, kinds, strict=True)
    }


def _eat_ghosts(resolver: CollisionResolver, count: int) -> list[DomainEvent]:
    """Let the player meet ``count`` frightened ghosts on his tile."""
    ghosts = dict(list(_frightened_ghosts().items())[:count])
    tiles = {ghost_id: ghost.tile for ghost_id, ghost in ghosts.items()}
    return resolver.resolve(Player(_HERE.center, Direction.LEFT), _HERE, ghosts, tiles)


def test_a_new_game_starts_with_three_lives_and_no_score() -> None:
    # 3 lives (1 in play, 2 in reserve).
    scores = ScoreKeeper()

    assert (scores.score, scores.lives, scores.high_score) == (0, STARTING_LIVES, 0)


def test_points_for_dots_energizers_ghosts_and_bonus_items() -> None:
    # Dot 10, energizer 50, ghosts 200/400/800/1600, bonus item per the level table.
    scores = ScoreKeeper()
    cherry_points = level_spec(1).bonus_points
    events: list[DomainEvent] = [
        _dot(),
        PelletEaten(PelletKind.ENERGIZER, ENERGIZER_POINTS, _POSITION),
        FrightStarted(duration_ticks=1),
        GhostEaten(GhostId.CHASER, GHOST_POINTS[0], _POSITION),
        BonusEaten(BonusKind.CHERRY, cherry_points, _POSITION),
    ]

    assert scores.award(events) == []
    assert scores.score == DOT_POINTS + ENERGIZER_POINTS + GHOST_POINTS[0] + cherry_points


def test_ghost_combo_across_two_energizers() -> None:
    # 200/400/800/1600 per energizer; the next energizer restarts at 200.
    scores = ScoreKeeper()
    resolver = CollisionResolver()

    resolver.on_energizer()
    first = scores.award(_eat_ghosts(resolver, 4))
    after_first = scores.score
    resolver.on_energizer()
    scores.award(_eat_ghosts(resolver, 2))

    assert first == []
    assert after_first == sum(GHOST_POINTS)
    assert scores.score == sum(GHOST_POINTS) + GHOST_POINTS[0] + GHOST_POINTS[1]


def test_the_extra_life_is_awarded_once_when_the_score_reaches_10000() -> None:
    # One extra life, the first time the score reaches 10,000.
    scores = ScoreKeeper()
    scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE - DOT_POINTS, _POSITION)])

    reached = scores.award([_dot()])
    later = scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE, _POSITION)])

    assert scores.score == 2 * EXTRA_LIFE_SCORE
    assert reached == [ExtraLifeAwarded(lives=STARTING_LIVES + 1)]
    assert later == []
    assert scores.lives == STARTING_LIVES + 1


def test_the_extra_life_is_not_awarded_again_after_losing_lives() -> None:
    # Only the first time; losing lives does not re-arm it.
    scores = ScoreKeeper()
    scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE, _POSITION)])

    scores.lose_life()
    scores.lose_life()

    assert scores.award([_dot()]) == []
    assert scores.lives == STARTING_LIVES - 1


def test_losing_lives_counts_down_to_zero() -> None:
    scores = ScoreKeeper()

    remaining = [scores.lose_life() for _ in range(STARTING_LIVES)]

    assert remaining == [2, 1, 0]
    with pytest.raises(ValueError, match="no lives"):
        scores.lose_life()


def test_the_high_score_follows_the_score_and_survives_a_new_game() -> None:
    # The high score is kept for the session.
    scores = ScoreKeeper()
    scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE, _POSITION)])
    high_after_first = scores.high_score
    scores.lose_life()

    scores.new_game()
    scores.award([_dot()])

    assert high_after_first == EXTRA_LIFE_SCORE
    assert (scores.score, scores.lives, scores.high_score) == (
        DOT_POINTS,
        STARTING_LIVES,
        EXTRA_LIFE_SCORE,
    )


def test_a_new_game_awards_the_extra_life_again() -> None:
    # "The first time" counts per game.
    scores = ScoreKeeper()
    scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE, _POSITION)])

    scores.new_game()
    events = scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE, _POSITION)])

    assert events == [ExtraLifeAwarded(lives=STARTING_LIVES + 1)]


def test_a_session_can_start_with_a_known_high_score() -> None:
    scores = ScoreKeeper(high_score=5_000)
    scores.award([_dot()])

    assert scores.high_score == 5_000


def test_events_without_points_award_nothing() -> None:
    assert FrightStarted(duration_ticks=1).awarded_points == 0
    assert GhostEaten(GhostId.SHY, GHOST_POINTS[3], _POSITION).awarded_points == GHOST_POINTS[3]


def test_starting_lives_is_injected_and_kept_for_new_games() -> None:
    """The settings screen can choose the starting lives; the arcade's 3 stays the default."""
    assert ScoreKeeper().starting_lives == STARTING_LIVES
    scores = ScoreKeeper(starting_lives=5)
    assert (scores.lives, scores.starting_lives) == (5, 5)
    scores.lose_life()
    scores.new_game()
    assert scores.lives == 5
    scores.new_game(1)
    assert (scores.lives, scores.starting_lives) == (1, 1)


@pytest.mark.parametrize("lives", [0, -1])
def test_starting_lives_below_one_is_refused(lives: int) -> None:
    with pytest.raises(ValueError, match="at least one life"):
        ScoreKeeper(starting_lives=lives)
    with pytest.raises(ValueError, match="at least one life"):
        ScoreKeeper().new_game(lives)
