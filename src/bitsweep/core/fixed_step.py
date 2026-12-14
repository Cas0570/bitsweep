import math
from typing import Final

from bitsweep.core.timer import TICKS_PER_SECOND

# A fraction this close to 1 counts as a whole tick, so float error (e.g. 1/60 s * 60 =
# 0.9999999999) never delays a tick by a frame.
_TICK_ROUNDOFF_TOLERANCE: Final = 1e-12
# Default for the most simulation ticks run per rendered frame (see ``FixedStepper``).
_DEFAULT_MAX_STEPS: Final = 5


class FixedStepper:
    """Convert frame durations to a bounded number of fixed simulation ticks."""

    def __init__(
        self, tick_rate: int = TICKS_PER_SECOND, max_steps: int = _DEFAULT_MAX_STEPS
    ) -> None:
        """Create the stepper.

        Args:
            tick_rate: Simulation ticks per second.
            max_steps: Most ticks returned per call. After a stall (window drag, breakpoint)
                whole ticks beyond it are dropped, so the game slows down for a moment
                instead of fast-forwarding to catch up.

        Raises:
            ValueError: If ``tick_rate`` is not positive or ``max_steps`` is negative.
        """
        if tick_rate <= 0 or max_steps < 0:
            raise ValueError("Tick rate must be positive and step cap must be non-negative")
        self._tick_rate = tick_rate
        self._max_steps = max_steps
        self._fractional_ticks = 0.0

    def advance(self, elapsed_s: float) -> int:
        """Return due ticks, dropping excess whole ticks while keeping the fraction."""
        if not math.isfinite(elapsed_s) or elapsed_s < 0:
            raise ValueError("Elapsed time must be finite and non-negative")

        total_ticks = elapsed_s * self._tick_rate + self._fractional_ticks
        fraction, whole_ticks = math.modf(total_ticks)
        if 1.0 - fraction <= _TICK_ROUNDOFF_TOLERANCE:
            whole_ticks += 1
            fraction = 0.0

        self._fractional_ticks = fraction
        return int(min(whole_ticks, self._max_steps))
