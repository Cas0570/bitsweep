"""FixedStepper turns real elapsed seconds into whole 1/60 s ticks, capped per frame."""

from bitsweep.core.fixed_step import FixedStepper


def test_accumulates_elapsed_time_across_frames() -> None:
    stepper = FixedStepper()

    assert stepper.advance(1 / 120) == 0
    assert stepper.advance(1 / 60) == 1
    assert stepper.advance(1 / 120) == 1
    assert stepper.advance(0.0) == 0


def test_roundoff_does_not_delay_a_tick_at_the_frame_boundary() -> None:
    stepper = FixedStepper()

    assert [stepper.advance(0.01) for _ in range(5)] == [0, 1, 0, 1, 1]


def test_cap_drops_excess_whole_steps_and_keeps_fractional_time() -> None:
    stepper = FixedStepper()
    assert stepper.advance(0.125) == 5
    assert stepper.advance(0.0) == 0
    assert stepper.advance(1 / 120) == 1


def test_configurable_rate_and_step_cap() -> None:
    stepper = FixedStepper(tick_rate=10, max_steps=2)
    assert stepper.advance(0.35) == 2
    assert stepper.advance(0.05) == 1
