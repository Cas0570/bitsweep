"""Global scatter/chase mode timer."""

from __future__ import annotations

from pacman.domain.enums import GhostMode
from pacman.domain.events import ModeChanged
from pacman.domain.levels import ModePhase, mode_schedule


class ModeController:
    """Step through a level's scatter/chase schedule one tick at a time.

    The controller starts in the first scatter phase. Each unpaused tick counts
    towards the current phase; when the phase's duration is reached the next
    phase begins and a ``ModeChanged`` event is returned, so the world can
    order the forced reversal every scatter/chase change causes.
    """

    def __init__(self, level: int) -> None:
        """Start the schedule for ``level``.

        Args:
            level: The 1-based level number.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self._schedule: tuple[ModePhase, ...] = ()
        self._phase_index = 0
        self._elapsed = 0
        self._paused = False
        self.restart(level)

    @property
    def mode(self) -> GhostMode:
        """Return the current scheduled mode."""
        return self._schedule[self._phase_index].mode

    @property
    def is_paused(self) -> bool:
        """Return whether the timer is paused (during a fright)."""
        return self._paused

    def tick(self) -> ModeChanged | None:
        """Advance the timer by one tick.

        Returns:
            A ``ModeChanged`` event when this tick ends the current phase,
            otherwise ``None``. Paused ticks never change the mode.
        """
        if self._paused:
            return None
        duration = self._schedule[self._phase_index].duration_ticks
        if duration is None:
            return None
        self._elapsed += 1
        if self._elapsed < duration:
            return None
        self._phase_index += 1
        self._elapsed = 0
        return ModeChanged(mode=self.mode)

    def pause(self) -> None:
        """Freeze the timer while a fright is active."""
        self._paused = True

    def resume(self) -> None:
        """Continue the timer after a fright ends."""
        self._paused = False

    def restart(self, level: int) -> None:
        """Restart from the first scatter phase for a new level or a lost life.

        Args:
            level: The 1-based level number.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self._schedule = mode_schedule(level)
        self._phase_index = 0
        self._elapsed = 0
        self._paused = False
