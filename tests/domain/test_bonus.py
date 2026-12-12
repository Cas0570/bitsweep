from random import Random

import pytest

from pacman.config.constants import (
    BONUS_LIFETIME_RANDOM_TICKS,
    BONUS_MIN_LIFETIME_TICKS,
    BONUS_POINTS_DISPLAY_TICKS,
    BONUS_POSITION,
    BONUS_TILE,
    RNG_SEED,
)
from pacman.core.geometry import TilePos
from pacman.core.rng import GameRng
from pacman.domain.bonus import BonusItem
from pacman.domain.enums import BonusKind
from pacman.domain.events import BonusEaten, BonusExpired, BonusSpawned, DomainEvent
from pacman.domain.levels import level_spec

_ELSEWHERE = TilePos(1, 1)
_FIRST_SPAWN = 70  # pellets eaten this level
_SECOND_SPAWN = 170


def _lifetime(seed: int) -> int:
    """Return the bonus lifetime in ticks drawn from a fresh RNG with ``seed``."""
    return BONUS_MIN_LIFETIME_TICKS + Random(seed).randrange(BONUS_LIFETIME_RANDOM_TICKS)


def _spawned(level: int = 1, seed: int = RNG_SEED) -> BonusItem:
    bonus = BonusItem(level)
    bonus.on_pellets_eaten(_FIRST_SPAWN, GameRng(seed))
    return bonus


def _run(bonus: BonusItem, ticks: int, tile: TilePos = _ELSEWHERE) -> dict[int, DomainEvent]:
    """Tick ``ticks`` times and return the events by 1-based tick number."""
    events: dict[int, DomainEvent] = {}
    for tick in range(1, ticks + 1):
        event = bonus.tick(tile)
        if event is not None:
            events[tick] = event
    return events


def test_a_new_level_has_no_bonus() -> None:
    bonus = BonusItem(1)

    assert (bonus.is_active, bonus.shown_points) == (False, None)
    assert bonus.tick(BONUS_TILE) is None


@pytest.mark.parametrize("eaten", [_FIRST_SPAWN, _SECOND_SPAWN])
def test_spawns_at_70_and_170_pellets_eaten(eaten: int) -> None:
    # At pixel (111, 164) when the pellets eaten this level reach 70 and 170.
    bonus = BonusItem(1)

    event = bonus.on_pellets_eaten(eaten, GameRng(RNG_SEED))

    assert event == BonusSpawned(BonusKind.CHERRY, BONUS_POSITION)
    assert (bonus.is_active, bonus.position, bonus.kind) == (True, BONUS_POSITION, BonusKind.CHERRY)


@pytest.mark.parametrize("eaten", [0, 1, 69, 71, 169, 171, 244])
def test_other_counts_spawn_nothing(eaten: int) -> None:
    bonus = BonusItem(1)

    assert bonus.on_pellets_eaten(eaten, GameRng(RNG_SEED)) is None
    assert not bonus.is_active


def test_each_threshold_spawns_once_per_level() -> None:
    bonus = _spawned()
    bonus.remove()

    assert bonus.on_pellets_eaten(_FIRST_SPAWN, GameRng(RNG_SEED)) is None


@pytest.mark.parametrize("seed", [RNG_SEED, 1, 2, 3])
def test_lifetime_is_540_plus_randrange_60(seed: int) -> None:
    # Stays 540 + rng.randrange(60) ticks: a random 9 to 10 s.
    lifetime = _lifetime(seed)
    bonus = _spawned(seed=seed)

    events = _run(bonus, lifetime + 5)

    assert bonus.remaining_ticks == 0
    assert events == {lifetime: BonusExpired(BonusKind.CHERRY, BONUS_POSITION)}
    assert not bonus.is_active


def test_lifetime_draws_from_the_shared_rng() -> None:
    # Determinism: the same seed gives the same lifetime.
    first = _spawned(seed=7)
    second = _spawned(seed=7)

    assert first.remaining_ticks == second.remaining_ticks == _lifetime(7)


def test_eaten_when_the_player_is_on_tile_13_20() -> None:
    # Level 3 has the peach for 500.
    bonus = _spawned(level=3)
    spec = level_spec(3)

    event = bonus.tick(BONUS_TILE)

    assert event == BonusEaten(spec.bonus_kind, spec.bonus_points, BONUS_POSITION)
    assert event.awarded_points == 500
    assert not bonus.is_active
    assert _run(bonus, _lifetime(RNG_SEED)) == {}


def test_eaten_points_are_shown_for_120_ticks() -> None:
    # The points are shown there for 120 ticks (estimated; not in the original arcade data).
    bonus = _spawned()
    bonus.tick(BONUS_TILE)
    shown = []
    for _ in range(BONUS_POINTS_DISPLAY_TICKS + 1):
        shown.append(bonus.shown_points)
        bonus.tick(_ELSEWHERE)

    assert shown == [100] * BONUS_POINTS_DISPLAY_TICKS + [None]


def test_no_pickup_without_a_bonus() -> None:
    bonus = BonusItem(1)

    assert _run(bonus, 3, BONUS_TILE) == {}
    assert bonus.shown_points is None


def test_remove_clears_the_bonus_without_an_event() -> None:
    # Removed when the player dies or the level ends.
    bonus = _spawned()

    bonus.remove()

    assert (bonus.is_active, bonus.remaining_ticks, bonus.shown_points) == (False, 0, None)
    assert _run(bonus, _lifetime(RNG_SEED) + 1, BONUS_TILE) == {}


def test_remove_clears_the_points_display() -> None:
    bonus = _spawned()
    bonus.tick(BONUS_TILE)

    bonus.remove()

    assert bonus.shown_points is None


def test_second_spawn_still_comes_after_a_removal() -> None:
    # A death keeps the level's pellet count, so the 170 spawn still happens.
    bonus = _spawned()
    bonus.remove()

    event = bonus.on_pellets_eaten(_SECOND_SPAWN, GameRng(RNG_SEED))

    assert event == BonusSpawned(BonusKind.CHERRY, BONUS_POSITION)


def test_reset_starts_a_new_level_with_its_item() -> None:
    # Level 13 shows the key; both spawns are available again.
    bonus = _spawned()

    bonus.reset(13)
    event = bonus.on_pellets_eaten(_FIRST_SPAWN, GameRng(RNG_SEED))

    assert event == BonusSpawned(BonusKind.KEY, BONUS_POSITION)
    assert bonus.points == 5000


def test_invalid_level_is_rejected() -> None:
    with pytest.raises(ValueError):
        BonusItem(0)
