from typing import Final

TICKS_PER_SECOND: Final = 60  # fixed simulation ticks per second


def seconds_to_ticks(seconds: float) -> int:
    """Convert seconds to whole simulation ticks.

    Uses Python's ``round``, so an exact half goes to the even tick (1.5 ticks gives 2,
    0.5 ticks gives 0).
    """
    return round(seconds * TICKS_PER_SECOND)


class TickTimer:
    """Count down in whole simulation ticks, with optional pauses."""

    def __init__(self, duration_ticks: int) -> None:
        self.restart(duration_ticks)

    @property
    def remaining(self) -> int:
        """Return the number of ticks until expiry."""
        return self._remaining

    @property
    def expired(self) -> bool:
        """Return whether the countdown has reached zero."""
        return self._remaining == 0

    def tick(self) -> None:
        """Consume one tick while the timer is running."""
        if not self._paused and not self.expired:
            self._remaining -= 1

    def pause(self) -> None:
        """Suspend the countdown."""
        self._paused = True

    def resume(self) -> None:
        """Resume the countdown from the remaining ticks."""
        self._paused = False

    def restart(self, duration: int) -> None:
        """Start an unpaused countdown for the given number of ticks."""
        if duration < 0:
            raise ValueError("Timer duration must be non-negative")
        self._remaining = duration
        self._paused = False
