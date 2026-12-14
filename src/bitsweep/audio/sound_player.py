"""The playback port of the audio layer and its pygame adapter."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

import pygame


class SoundPlayer(Protocol):
    """Play theme sounds by manifest key."""

    def play(self, key: str) -> None:
        """Play the sound once."""
        ...

    def play_loop(self, key: str) -> None:
        """Loop the sound as the background sound, replacing the current loop."""
        ...

    def stop_loop(self) -> None:
        """Stop the background loop."""
        ...

    def set_volume(self, volume: float) -> None:
        """Set the output volume from 0.0 (silent) to 1.0 (full)."""
        ...

    def stop_all(self) -> None:
        """Stop every playing sound, one-shots and the loop."""
        ...


class PygameSoundPlayer:
    """Play decoded pygame sounds; every call is a no-op for sounds that were not loaded.

    A theme loads no sounds when the mixer has no audio device, so this player
    is silent then instead of failing.
    """

    def __init__(self, sounds: Mapping[str, pygame.mixer.Sound]) -> None:
        """Wrap the theme's decoded sounds."""
        self._sounds = sounds
        self._loop_key: str | None = None

    def play(self, key: str) -> None:
        """Play the sound once if it was loaded."""
        sound = self._sounds.get(key)
        if sound is not None:
            sound.play()

    def play_loop(self, key: str) -> None:
        """Loop the sound; the same loop keeps playing without a restart."""
        if key == self._loop_key:
            return
        self.stop_loop()
        sound = self._sounds.get(key)
        if sound is not None:
            sound.play(loops=-1)
            self._loop_key = key

    def stop_loop(self) -> None:
        """Stop the background loop if one plays."""
        if self._loop_key is not None:
            self._sounds[self._loop_key].stop()
            self._loop_key = None

    def stop_all(self) -> None:
        """Stop every playing sound; sounds are shared, so this also ends older scenes' sounds."""
        for sound in self._sounds.values():
            sound.stop()
        self._loop_key = None

    def set_volume(self, volume: float) -> None:
        """Apply the volume to every loaded sound."""
        for sound in self._sounds.values():
            sound.set_volume(volume)
