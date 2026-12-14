"""Global scatter/chase mode timer."""

from __future__ import annotations

from dataclasses import dataclass

from bitsweep.domain.enums import GhostMode
from bitsweep.domain.events import ModeChanged
from bitsweep.domain.levels import ModePhase, mode_schedule


@dataclass(frozen=True, slots=True)
class ModeTimerSnapshot:
    """A copy of where the scatter/chase timer stands.

    Attributes:
        schedule: The level's scatter/chase phases, in order.
        phase_index: The index of the current phase in ``schedule``.
        elapsed_ticks: The ticks counted towards the current phase.
        paused: Whether the timer is paused (during a fright).
    """

    schedule: tuple[ModePhase, ...]
    phase_index: int
    elapsed_ticks: int
    paused: bool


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

    def snapshot(self) -> ModeTimerSnapshot:
        """Return a copy of the schedule and of the progress through it."""
        return ModeTimerSnapshot(self._schedule, self._phase_index, self._elapsed, self._paused)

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
