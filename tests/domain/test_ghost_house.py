"""Tests for the ghost-house release rules: personal dot counters, the global counter after a
lost life, and the idle timer."""

import pytest

from bitsweep.domain.enums import GhostId
from bitsweep.domain.ghost_house import GhostHouse

AMBUSHER, FLANKER, SHY = GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY
_IDLE_EARLY = 240  # idle-timer ticks (4 s) on levels 1-4
_IDLE_LATE = 180  # idle-timer ticks (3 s) on levels 5 and up


def eat(house: GhostHouse, pellets: int) -> list[tuple[int, GhostId]]:
    """Eat ``pellets`` pellets and return (1-based pellet number, ghost) per release."""
    return [(n, ghost) for n in range(1, pellets + 1) for ghost in house.on_pellet_eaten()]


def idle(house: GhostHouse, ticks: int) -> list[tuple[int, GhostId]]:
    """Run ``ticks`` pellet-free ticks and return (1-based tick, ghost) per release."""
    return [(n, ghost) for n in range(1, ticks + 1) for ghost in house.tick()]


def house_after_start(level: int) -> GhostHouse:
    """Return a house for ``level`` with its level-start releases already taken."""
    house = GhostHouse(level)
    house.restart_level(level)
    return house


# Personal dot counters: the house releases in preference order ambusher, flanker, shy; only
# the most-preferred waiting ghost counts pellets, and it leaves when it reaches its limit.
def test_fresh_house_releases_ghosts_at_limit_zero_on_the_first_tick() -> None:
    house = GhostHouse(1)
    before = house.waiting

    released = house.tick()

    assert (before, released, house.waiting) == (
        (AMBUSHER, FLANKER, SHY),
        (AMBUSHER,),
        (FLANKER, SHY),
    )


@pytest.mark.parametrize(
    ("level", "released", "waiting"),
    [
        (1, (AMBUSHER,), (FLANKER, SHY)),
        (2, (AMBUSHER, FLANKER), (SHY,)),
        (3, (AMBUSHER, FLANKER, SHY), ()),
        (21, (AMBUSHER, FLANKER, SHY), ()),
    ],
)
def test_restart_level_releases_ghosts_whose_limit_is_zero(
    level: int, released: tuple[GhostId, ...], waiting: tuple[GhostId, ...]
) -> None:
    # Limits on levels 1/2/3+: ambusher 0/0/0; flanker 30/0/0; shy 60/50/0.
    house = GhostHouse(level)

    assert house.restart_level(level) == released
    assert house.waiting == waiting


def test_level_1_releases_flanker_at_30_then_shy_60_pellets_later() -> None:
    # Only the most-preferred waiting ghost's counter is active.
    house = house_after_start(1)

    assert eat(house, 30 + 60) == [(30, FLANKER), (90, SHY)]
    assert dict(house.personal_counters) == {AMBUSHER: 0, FLANKER: 30, SHY: 60}


def test_only_the_preferred_ghost_counts_pellets() -> None:
    house = house_after_start(1)
    eat(house, 10)

    assert dict(house.personal_counters) == {AMBUSHER: 0, FLANKER: 10, SHY: 0}


def test_level_2_releases_shy_at_50() -> None:
    house = house_after_start(2)

    assert eat(house, 50) == [(50, SHY)]


def test_pellets_with_nobody_waiting_release_nothing() -> None:
    house = house_after_start(3)

    assert eat(house, 100) == []


def test_restart_level_resets_counters_and_switches_global_counter_off() -> None:
    # Counters reset at the start of each level.
    house = house_after_start(1)
    eat(house, 10)
    house.on_life_lost()
    eat(house, 3)

    assert house.restart_level(1) == (AMBUSHER,)
    assert (house.waiting, dict(house.personal_counters), house.global_counter) == (
        (FLANKER, SHY),
        {AMBUSHER: 0, FLANKER: 0, SHY: 0},
        None,
    )


# After a life is lost a global pellet counter releases the ambusher at 7, the flanker at 17
# and the shy ghost at 32, then switches off and hands back to the personal counters.
def test_life_lost_returns_ghosts_and_starts_global_counter() -> None:
    house = house_after_start(1)
    eat(house, 30)

    assert house.on_life_lost() == ()
    assert (house.waiting, house.global_counter) == ((AMBUSHER, FLANKER, SHY), 0)


def test_global_counter_releases_at_7_17_32_then_switches_off() -> None:
    house = house_after_start(1)
    house.on_life_lost()

    assert eat(house, 32) == [(7, AMBUSHER), (17, FLANKER), (32, SHY)]
    assert house.global_counter is None


def test_personal_counters_are_paused_and_kept_on_life_lost() -> None:
    # Personal counters are not reset when a life is lost; while the global counter runs they
    # pause and keep their values.
    house = house_after_start(1)
    eat(house, 12)
    house.on_life_lost()
    eat(house, 20)

    assert dict(house.personal_counters) == {AMBUSHER: 0, FLANKER: 12, SHY: 0}


def test_personal_counters_resume_after_the_global_counter_switches_off() -> None:
    # At 32 the personal counters resume.
    house = house_after_start(1)
    eat(house, 30)  # flanker out; shy's counter active at 0
    house.on_life_lost()
    eat(house, 32)
    eat(house, 5)

    assert dict(house.personal_counters) == {AMBUSHER: 0, FLANKER: 30, SHY: 0}
    assert house.global_counter is None


def test_global_counter_skips_ghosts_that_already_left() -> None:
    # Each release only if the ghost is still waiting.
    house = house_after_start(1)
    house.on_life_lost()
    assert idle(house, _IDLE_EARLY) == [(_IDLE_EARLY, AMBUSHER)]

    assert eat(house, 17) == [(17, FLANKER)]


# Deliberate fix of an arcade bug: the global counter switches off at 32 even when the shy
# ghost has already left, so no ghost is trapped in the house.
def test_global_counter_switches_off_at_32_even_if_shy_left_before() -> None:
    house = house_after_start(1)
    house.on_life_lost()
    assert eat(house, 17) == [(7, AMBUSHER), (17, FLANKER)]
    assert idle(house, _IDLE_EARLY) == [(_IDLE_EARLY, SHY)]  # shy leaves before 32

    assert eat(house, 15) == []
    assert house.global_counter is None


def test_bug_fix_keeps_a_revived_ghost_from_being_trapped() -> None:
    # Same fix: with the global counter off, a revived ghost whose
    # personal counter reached its limit leaves at once.
    house = house_after_start(1)
    eat(house, 30 + 60)  # all out; personal counters at their limits
    house.on_life_lost()
    eat(house, 17)
    idle(house, _IDLE_EARLY)  # shy leaves before 32
    eat(house, 15)

    assert house.admit(FLANKER) == (FLANKER,)


def test_revived_ghost_waits_for_the_global_counter_while_it_runs() -> None:
    # A ghost revived while the global counter runs waits for that counter.
    house = house_after_start(3)
    house.on_life_lost()
    eat(house, 7)

    assert house.admit(AMBUSHER) == ()
    assert house.waiting == (AMBUSHER, FLANKER, SHY)


@pytest.mark.parametrize("life_lost", [False, True])
def test_revived_chaser_is_released_at_once(life_lost: bool) -> None:
    # The chaser never waits; it leaves again at once, even
    # while the global counter runs.
    house = house_after_start(1)
    if life_lost:
        house.on_life_lost()
    waiting = house.waiting

    assert house.admit(GhostId.CHASER) == (GhostId.CHASER,)
    assert house.waiting == waiting


# Idle timer: after 4 s (levels 1-4) or 3 s (levels 5+) without a pellet eaten, the
# most-preferred waiting ghost is released and the timer restarts.
@pytest.mark.parametrize(("level", "limit"), [(1, _IDLE_EARLY), (4, _IDLE_EARLY), (5, _IDLE_LATE)])
def test_idle_timer_releases_preferred_ghost_and_restarts(level: int, limit: int) -> None:
    house = GhostHouse(level)
    house.on_life_lost()  # all three wait at every level

    assert idle(house, 3 * limit) == [(limit, AMBUSHER), (2 * limit, FLANKER), (3 * limit, SHY)]


def test_every_pellet_resets_the_idle_timer() -> None:
    house = house_after_start(1)
    idle(house, _IDLE_EARLY - 1)
    house.on_pellet_eaten()

    assert idle(house, _IDLE_EARLY - 1) == []
    assert house.idle_ticks == _IDLE_EARLY - 1
    assert idle(house, 1) == [(1, FLANKER)]


def test_idle_release_passes_the_active_counter_to_the_next_ghost() -> None:
    # The shy ghost's counter becomes active.
    house = house_after_start(1)
    eat(house, 5)
    idle(house, _IDLE_EARLY)
    eat(house, 4)

    assert dict(house.personal_counters) == {AMBUSHER: 0, FLANKER: 5, SHY: 4}


def test_ghost_at_its_limit_leaves_when_the_global_counter_switches_off() -> None:
    # A ghost whose counter already reached its limit is released immediately once the
    # personal counters resume at 32.
    house = house_after_start(1)
    house.on_life_lost()
    eat(house, 7)  # ambusher out
    house.admit(AMBUSHER)  # revived; waits while the global counter runs

    assert eat(house, 32 - 7) == [(10, FLANKER), (25, SHY), (25, AMBUSHER)]


def test_life_lost_keeps_the_idle_timer_running() -> None:
    # Only an eaten pellet resets the timer.
    house = house_after_start(1)
    idle(house, 100)
    house.on_life_lost()

    assert house.idle_ticks == 100


def test_level_below_one_is_rejected() -> None:
    with pytest.raises(ValueError, match="level"):
        GhostHouse(0)


def test_admitting_a_ghost_that_is_already_waiting_adds_no_duplicate() -> None:
    # Admitting a ghost twice keeps one entry; the admit still releases the waiting ghosts
    # whose personal limit is reached (the ambusher's level-1 limit is 0).
    house = GhostHouse(1)

    released = house.admit(SHY)

    assert (released, house.waiting) == ((AMBUSHER,), (FLANKER, SHY))
