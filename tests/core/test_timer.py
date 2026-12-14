import pytest

from bitsweep.core.timer import seconds_to_ticks


# One second is 60 ticks; fractions round to the nearest tick.
@pytest.mark.parametrize(
    ("seconds", "ticks"),
    [(0.0, 0), (1 / 60, 1), (0.026, 2), (7.0, 420), (1033.0, 61980)],
)
def test_seconds_to_ticks(seconds: float, ticks: int) -> None:
    assert seconds_to_ticks(seconds) == ticks
