"""Tests for the scatter/chase mode controller and the mode changes it reports."""

import pytest

from bitsweep.domain.enums import GhostMode
from bitsweep.domain.events import ModeChanged
from bitsweep.domain.mode_controller import ModeController

SCATTER, CHASE = GhostMode.SCATTER, GhostMode.CHASE


def switches(controller: ModeController, ticks: int) -> list[tuple[int, GhostMode]]:
    """Run ``ticks`` ticks and return (1-based tick number, new mode) per switch."""
    result = []
    for tick in range(1, ticks + 1):
        event = controller.tick()
        if event is not None:
            result.append((tick, event.mode))
    return result


def test_starts_in_scatter_unpaused() -> None:
    controller = ModeController(1)
    assert (controller.mode, controller.is_paused) == (SCATTER, False)


# Level 1: scatter 7 s, chase 20 s, scatter 7 s, chase 20 s, scatter 5 s, chase 20 s,
# scatter 5 s, then chase forever.
def test_level_1_switch_points() -> None:
    controller = ModeController(1)
    assert switches(controller, 20_000) == [
        (420, CHASE),
        (1620, SCATTER),
        (2040, CHASE),
        (3240, SCATTER),
        (3540, CHASE),
        (4740, SCATTER),
        (5040, CHASE),
    ]
    assert controller.mode is CHASE


# Level 5: 5 s scatters, 1037 s third chase, 1-tick final scatter.
def test_level_5_schedule() -> None:
    third_chase_end = 300 + 1200 + 300 + 1200 + 300 + 62220
    assert switches(ModeController(5), third_chase_end + 10) == [
        (300, CHASE),
        (1500, SCATTER),
        (1800, CHASE),
        (3000, SCATTER),
        (3300, CHASE),
        (third_chase_end, SCATTER),
        (third_chase_end + 1, CHASE),
    ]


# The 1-tick scatter on levels 2+ still reports both changes (each forces a reversal).
@pytest.mark.parametrize("level", [2, 4])
def test_one_tick_scatter_on_levels_2_to_4(level: int) -> None:
    third_chase_end = 420 + 1200 + 420 + 1200 + 300 + 61980
    events = switches(ModeController(level), third_chase_end + 10)
    assert events[-2:] == [(third_chase_end, SCATTER), (third_chase_end + 1, CHASE)]


def test_tick_returns_mode_changed_event() -> None:
    controller = ModeController(1)
    for _ in range(419):
        assert controller.tick() is None
    assert controller.tick() == ModeChanged(mode=CHASE)


# The timer is paused while a fright is active.
def test_pausing_shifts_switch_points() -> None:
    controller = ModeController(1)
    for _ in range(100):
        controller.tick()
    controller.pause()
    assert controller.is_paused
    for _ in range(360):
        assert controller.tick() is None
    assert controller.mode is SCATTER
    controller.resume()
    assert switches(controller, 1600) == [(320, CHASE), (1520, SCATTER)]


def test_pause_and_resume_are_idempotent() -> None:
    controller = ModeController(1)
    controller.pause()
    controller.pause()
    controller.resume()
    controller.resume()
    assert not controller.is_paused
    assert switches(controller, 420) == [(420, CHASE)]


# The schedule restarts at every new level and every life lost.
def test_restart_resets_schedule_and_pause() -> None:
    controller = ModeController(1)
    switches(controller, 500)
    controller.pause()
    controller.restart(5)
    assert (controller.mode, controller.is_paused) == (SCATTER, False)
    assert switches(controller, 300) == [(300, CHASE)]


def test_restart_same_level_after_life_lost() -> None:
    controller = ModeController(1)
    switches(controller, 2000)
    controller.restart(1)
    assert switches(controller, 1620) == [(420, CHASE), (1620, SCATTER)]


def test_final_chase_lasts_forever() -> None:
    controller = ModeController(1)
    switches(controller, 5040)
    assert switches(controller, 100_000) == []
    assert controller.mode is CHASE


def test_invalid_level_rejected() -> None:
    with pytest.raises(ValueError):
        ModeController(0)
