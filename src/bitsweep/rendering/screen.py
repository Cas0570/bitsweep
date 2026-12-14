"""The native-resolution canvas, how it reaches the window, and the pace of the frames."""

from __future__ import annotations

import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import pygame

from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH, TICKS_PER_SECOND
from bitsweep.config.settings import (
    MAX_SCALE,
    VSYNC_CHECK_FRAMES,
    VSYNC_IGNORED_FACTOR,
    VSYNC_SNAP_S,
    VSYNC_SNAP_STEPS_PER_TICK,
)

_LETTERBOX: Final = "black"
# pygame warns with this when vsync only got a software renderer, which copies every frame once
# more and does not reliably wait for the display.
_NO_FAST_RENDERER: Final = "no fast renderer available"
# Under vsync, frame lengths snap to whole multiples of this.
_SNAP_STEP_S: Final = 1 / (VSYNC_SNAP_STEPS_PER_TICK * TICKS_PER_SECOND)


class VirtualScreen:
    """Draw at native resolution and present whole pixels centered in a window."""

    def __init__(self) -> None:
        self._surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        # The scaled canvas, kept from frame to frame; made again only when its size changes.
        self._scaled: pygame.Surface | None = None

    @property
    def surface(self) -> pygame.Surface:
        """Return the native-resolution drawing surface."""
        return self._surface

    @staticmethod
    def viewport(window_size: tuple[int, int]) -> pygame.Rect:
        """Return the centered destination rectangle at the largest fitting integer scale."""
        width, height = window_size
        # Scale is 0 when the window is smaller than one native screen; ``present`` then shows
        # only the letterbox.
        scale = min(MAX_SCALE, width // SCREEN_WIDTH, height // SCREEN_HEIGHT)
        scaled_width = SCREEN_WIDTH * scale
        scaled_height = SCREEN_HEIGHT * scale
        return pygame.Rect(
            (width - scaled_width) // 2,
            (height - scaled_height) // 2,
            scaled_width,
            scaled_height,
        )

    def present(self, window: pygame.Surface) -> None:
        """Clear the letterbox and blit the scaled canvas when a whole scale fits."""
        bounds = window.get_rect()
        viewport = self.viewport(bounds.size)
        if not viewport.width:
            window.fill(_LETTERBOX)
            return
        if self._scaled is None or self._scaled.get_size() != viewport.size:
            # Same pixel format as the canvas, which scaling into an existing surface needs.
            self._scaled = pygame.Surface(viewport.size, 0, self._surface)
        pygame.transform.scale(self._surface, viewport.size, self._scaled)
        for bar in _letterbox_bars(bounds, viewport):
            window.fill(_LETTERBOX, bar)
        window.blit(self._scaled, viewport)


def _letterbox_bars(bounds: pygame.Rect, viewport: pygame.Rect) -> tuple[pygame.Rect, ...]:
    """Return the parts of ``bounds`` above, below, left and right of ``viewport``."""
    return (
        pygame.Rect(bounds.left, bounds.top, bounds.width, viewport.top - bounds.top),
        pygame.Rect(bounds.left, viewport.bottom, bounds.width, bounds.bottom - viewport.bottom),
        pygame.Rect(bounds.left, viewport.top, viewport.left - bounds.left, viewport.height),
        pygame.Rect(viewport.right, viewport.top, bounds.right - viewport.right, viewport.height),
    )


@dataclass(frozen=True, slots=True)
class DisplayMode:
    """How the open window shows frames.

    Attributes:
        vsync: Whether showing a frame waits for the display's next refresh.
        refresh_rate: The display's refresh rate in Hz; 0 when it is unknown.
    """

    vsync: bool = False
    refresh_rate: int = 0


def open_window(size: tuple[int, int], flags: int) -> tuple[pygame.Surface, DisplayMode]:
    """Open the window with vsync where the display supports it, else without.

    Vsync counts as unsupported when opening fails with it, when pygame can only make a
    software renderer for it, or when it ends up switched off.

    Args:
        size: The window size in pixels; (0, 0) with ``pygame.FULLSCREEN`` is the desktop size.
        flags: The ``pygame.display.set_mode`` flags.

    Returns:
        The window surface and how it shows frames.
    """
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message=_NO_FAST_RENDERER, category=Warning)
        try:
            window: pygame.Surface | None = pygame.display.set_mode(size, flags, vsync=1)
        except (pygame.error, Warning):
            window = None
    if window is not None and pygame.display.is_vsync():
        return window, DisplayMode(vsync=True, refresh_rate=_refresh_rate())
    window = pygame.display.set_mode(size, flags)
    return window, DisplayMode(vsync=False, refresh_rate=_refresh_rate())


def _refresh_rate() -> int:
    """Return the open window's refresh rate in Hz, or 0 when it is unknown."""
    try:
        return pygame.display.get_current_refresh_rate()
    except pygame.error:  # no real window, as with a stand-in display
        return 0


class FramePacer:
    """Pace the main loop and hand the real time that passed to the game.

    With vsync, showing a frame waits for the display's next refresh, so the pacer only
    measures. It hands the time over in whole snap steps (half ticks) when it is that close to
    some, so timer jitter cannot turn one tick per frame into zero and then two; what it holds
    back is handed over with a later frame, so the game keeps real time. Without vsync,
    ``Clock.tick`` caps the loop at the simulation rate and the time is handed over as measured.
    A driver can accept vsync and still not wait: when frames keep coming far faster than the
    display refreshes, the pacer stops trusting vsync and caps the rate itself.
    """

    def __init__(
        self,
        mode: DisplayMode,
        *,
        now: Callable[[], float] = time.perf_counter,
        cap: Callable[[int], object] | None = None,
    ) -> None:
        """Start timing from now.

        Args:
            mode: How the open window shows frames.
            now: The clock, in seconds.
            cap: Waits until one frame at the given rate has passed since its previous call;
                ``pygame.time.Clock().tick`` when left out.
        """
        self._now = now
        self._cap = pygame.time.Clock().tick if cap is None else cap
        self._last = now()
        self._owed = 0.0  # real time held back by snapping; at most VSYNC_SNAP_S either way
        self._vsync = mode.vsync
        self._refresh_s = _refresh_period(mode.refresh_rate)
        self._checked_from = self._last
        self._checked_frames = 0

    @property
    def vsync(self) -> bool:
        """Return whether the display's refresh paces the loop."""
        return self._vsync

    def use_display(self, mode: DisplayMode) -> None:
        """Pace a newly opened window; the time since the previous frame still counts."""
        self._vsync = mode.vsync
        self._refresh_s = _refresh_period(mode.refresh_rate)
        self._checked_from = self._now()
        self._checked_frames = 0

    def end_frame(self) -> float:
        """Wait unless vsync paces the loop, then return the seconds the game should advance.

        That is the time since the previous frame ended, plus any time held back before.
        """
        vsync = self._vsync
        if not vsync:
            self._cap(TICKS_PER_SECOND)
        now = self._now()
        owed = self._owed + now - self._last
        self._last = now
        given = owed
        if vsync:
            self._check_vsync(now)
            given = _snapped(owed)
        given = max(given, 0.0)
        self._owed = owed - given
        return given

    def _check_vsync(self, now: float) -> None:
        """Stop trusting vsync when the last frames came far faster than the display refreshes."""
        self._checked_frames += 1
        if self._checked_frames < VSYNC_CHECK_FRAMES:
            return
        average = (now - self._checked_from) / self._checked_frames
        if average * VSYNC_IGNORED_FACTOR < self._refresh_s:
            self._vsync = False
        self._checked_from = now
        self._checked_frames = 0


def _snapped(seconds: float) -> float:
    """Return ``seconds`` as a whole number of snap steps when it is that close to one."""
    steps = round(seconds / _SNAP_STEP_S)
    if steps > 0 and abs(seconds - steps * _SNAP_STEP_S) <= VSYNC_SNAP_S:
        return steps * _SNAP_STEP_S
    return seconds


def _refresh_period(refresh_rate: int) -> float:
    """Return the seconds between two display refreshes; an unknown rate is the tick rate."""
    return 1 / (refresh_rate if refresh_rate > 0 else TICKS_PER_SECOND)
