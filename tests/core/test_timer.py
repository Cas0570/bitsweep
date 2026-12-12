import pytest

from pacman.core.timer import TickTimer, seconds_to_ticks


# One second is 60 ticks; fractions round to the nearest tick.
@pytest.mark.parametrize(
    ("seconds", "ticks"),
    [(0.0, 0), (1 / 60, 1), (0.026, 2), (7.0, 420), (1033.0, 61980)],
)
def test_seconds_to_ticks(seconds: float, ticks: int) -> None:
    assert seconds_to_ticks(seconds) == ticks


def test_expires_on_final_tick_and_stays_at_zero() -> None:
    timer = TickTimer(2)

    assert (timer.remaining, timer.expired) == (2, False)
    timer.tick()
    assert (timer.remaining, timer.expired) == (1, False)
    timer.tick()
    assert (timer.remaining, timer.expired) == (0, True)
    timer.tick()
    assert timer.remaining == 0


def test_paused_ticks_do_not_reduce_remaining_time() -> None:
    timer = TickTimer(2)
    timer.tick()
    timer.pause()
    timer.tick()
    assert (timer.remaining, timer.expired) == (1, False)

    timer.resume()
    timer.tick()
    assert (timer.remaining, timer.expired) == (0, True)


def test_restart_resets_duration_and_pause_state() -> None:
    timer = TickTimer(0)
    assert (timer.remaining, timer.expired) == (0, True)
    timer.pause()
    timer.restart(1)
    assert (timer.remaining, timer.expired) == (1, False)
    timer.tick()
    assert timer.expired
