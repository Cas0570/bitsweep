from typing import Final

TICKS_PER_SECOND: Final = 60  # fixed simulation ticks per second


def seconds_to_ticks(seconds: float) -> int:
    """Convert seconds to whole simulation ticks.

    Uses Python's ``round``, so an exact half goes to the even tick (1.5 ticks gives 2,
    0.5 ticks gives 0).
    """
    return round(seconds * TICKS_PER_SECOND)
