import pygame

from bitsweep.rendering.sprite_sheet import SpriteSheet
from bitsweep.resources.manifest import AnimationManifest


class Animation:
    """Play a manifest clip by advancing one tick at a time."""

    def __init__(self, sheet: SpriteSheet, manifest: AnimationManifest) -> None:
        self._frames = tuple(sheet.frame(*coords) for coords in manifest.frames)
        self._ticks_per_frame = manifest.ticks_per_frame
        self._duration = len(self._frames) * self._ticks_per_frame
        self._loop = manifest.loop
        self._elapsed = 0

    @property
    def current_frame(self) -> pygame.Surface:
        """Return the current frame, holding the final frame after playback ends."""
        frame_tick = min(self._elapsed, self._duration - 1)
        return self._frames[frame_tick // self._ticks_per_frame]

    @property
    def is_finished(self) -> bool:
        """Return whether a non-looping clip has displayed its last frame for its full duration."""
        return self._elapsed == self._duration

    def tick(self) -> None:
        """Advance playback by one tick, wrapping or stopping at the end."""
        next_tick = self._elapsed + 1
        self._elapsed = next_tick % self._duration if self._loop else min(next_tick, self._duration)

    def reset(self) -> None:
        """Restart playback at the first frame."""
        self._elapsed = 0
