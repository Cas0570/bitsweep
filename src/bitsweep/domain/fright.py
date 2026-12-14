"""Fright timer and the flashing window at its end."""

from __future__ import annotations

from typing import Final

from bitsweep.config.constants import FRIGHT_FLASH_TICKS_PER_FLASH
from bitsweep.domain.events import FrightEnded, FrightFlashing, FrightStarted
from bitsweep.domain.levels import LevelSpec, level_spec

# Estimated; not in the original arcade data: each flash shows the alternate look for its
# first half, then the normal frightened look.
_FLASH_ALTERNATE_TICKS: Final = FRIGHT_FLASH_TICKS_PER_FLASH // 2


class FrightController:
    """Count down a level's fright and report when it flashes and ends.

    ``start`` (an energizer) starts or restarts the fright with the level's full
    duration. Each ``tick`` during a fright counts down one tick; the tick that
    reaches the flashing window returns ``FrightFlashing`` and the tick that
    reaches zero returns ``FrightEnded``. On levels without a fright ``start``
    does nothing.
    """

    def __init__(self, level: int) -> None:
        """Use the fright time and flash count of ``level``.

        Args:
            level: The 1-based level number.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self._spec: LevelSpec = level_spec(level)
        self._remaining = 0
        self.reset(level)

    @property
    def is_active(self) -> bool:
        """Return whether a fright is running."""
        return self._remaining > 0

    @property
    def remaining_ticks(self) -> int:
        """Return the ticks left in the running fright, 0 when none runs."""
        return self._remaining

    @property
    def duration_ticks(self) -> int:
        """Return the level's full fright time in ticks, 0 on levels without a fright."""
        return self._spec.fright_ticks

    @property
    def flash_ticks(self) -> int:
        """Return the length in ticks of the flashing window at the end of a fright."""
        return self._spec.fright_flashes * FRIGHT_FLASH_TICKS_PER_FLASH

    @property
    def is_flashing(self) -> bool:
        """Return whether the running fright is inside its final flashing window."""
        return self.is_active and self._remaining <= self.flash_ticks

    @property
    def shows_alternate_look(self) -> bool:
        """Return whether frightened ghosts show the alternate flash look this tick.

        Each flash lasts ``FRIGHT_FLASH_TICKS_PER_FLASH`` ticks: the first half
        shows the alternate look, the second half the normal frightened look.
        """
        if not self.is_flashing:
            return False
        # Counted from the start of the flashing window, not from the start of the fright.
        elapsed = self.flash_ticks - self._remaining
        return elapsed % FRIGHT_FLASH_TICKS_PER_FLASH < _FLASH_ALTERNATE_TICKS

    def start(self) -> FrightStarted | None:
        """Start or restart the fright with the level's full duration.

        Returns:
            ``FrightStarted`` with the duration, or ``None`` on a level without
            a fright, where the energizer only reverses the ghosts.
        """
        if not self._spec.has_fright:
            return None
        self._remaining = self._spec.fright_ticks
        return FrightStarted(duration_ticks=self._remaining)

    def tick(self) -> FrightFlashing | FrightEnded | None:
        """Count one tick of the running fright.

        Returns:
            ``FrightFlashing`` on the tick the flashing window begins,
            ``FrightEnded`` on the tick the fright runs out, otherwise ``None``.
            Ticks without a running fright return ``None``.
        """
        if not self.is_active:
            return None
        self._remaining -= 1
        if self._remaining == 0:
            return FrightEnded()
        if self._remaining == self.flash_ticks:
            return FrightFlashing()
        return None

    def reset(self, level: int) -> None:
        """Stop any fright and use the parameters of ``level`` (new level or life lost).

        Args:
            level: The 1-based level number.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self._spec = level_spec(level)
        self._remaining = 0
