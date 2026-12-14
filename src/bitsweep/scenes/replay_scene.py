"""Play back a saved game with the normal views and sounds."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Final

import pygame

from bitsweep.audio.sound_manager import SoundManager
from bitsweep.audio.sound_player import PygameSoundPlayer, SoundPlayer
from bitsweep.config.constants import MESSAGE_ROW, SCREEN_COLS, TILE_SIZE
from bitsweep.config.settings import DEFAULT_VOLUME
from bitsweep.core.events import EventBus
from bitsweep.data.replay_store import SavedReplay
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.maze import Maze
from bitsweep.domain.replay import InputReplayer, world_state_hash
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.rendering.game_views import GameViews
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme
from bitsweep.scenes.scene import Scene

_LOG: Final = logging.getLogger(__name__)

_REPLAY_FINISHED_TEXT: Final = "REPLAY FINISHED"
_REPLAY_MISMATCH_TEXT: Final = "REPLAY DIFFERS"  # the final state hash does not match the saved one
# Shown after a replay in an older format, whose saved hash cannot verify the game.
REPLAY_UNVERIFIABLE_TEXT: Final = "CANNOT BE VERIFIED"
_BACK_KEYS: Final = (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER)


class ReplayScene(Scene):
    """Feed a ``SavedReplay`` into a new game one tick at a time and show it.

    The game uses the recorded seed and starting lives and its own score keeper, so the
    session high score is never touched; the theme and volume are only presentation.
    Escape stops the playback; at the end the scene checks the state hash and shows
    ``REPLAY FINISHED`` (or ``REPLAY DIFFERS``) until Escape or Enter. A replay in an older
    format plays back the same way but is not checked: it ends with ``CANNOT BE VERIFIED``.
    """

    def __init__(
        self,
        theme: Theme,
        replay: SavedReplay,
        on_back: Callable[[], None],
        *,
        volume: float = DEFAULT_VOLUME,
        bus: EventBus | None = None,
        player: SoundPlayer | None = None,
    ) -> None:
        """Build the scene.

        Args:
            theme: The current theme (presentation only).
            replay: The saved game to play back.
            on_back: Called on Escape (back to the replay list).
            volume: Master volume from 0.0 to 1.0.
            bus: The event bus; a new one when omitted.
            player: The sound player; a pygame one when omitted.
        """
        self._replay = replay
        self._on_back = on_back
        self._replayer = InputReplayer(replay.recording)
        scores = ScoreKeeper(high_score=replay.start_high_score)
        self._flow = self._replayer.new_game(Maze.classic(), scores)
        self._index = 0
        self._finished = False
        self._matches: bool | None = None
        self._bus = bus if bus is not None else EventBus()
        sound_player = player if player is not None else PygameSoundPlayer(theme.sounds)
        self._sounds = SoundManager(sound_player, self._bus, self._flow, volume)
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._views = GameViews(self._flow, theme, self._font)
        self._accent_color = theme.colors["text_accent"]
        self._background = theme.colors["background"]

    @property
    def flow(self) -> GameFlow:
        """Return the game being played back."""
        return self._flow

    @property
    def is_finished(self) -> bool:
        """Return whether every recorded tick has been played."""
        return self._finished

    @property
    def hash_matches(self) -> bool | None:
        """Return whether the final state hash equals the saved one.

        ``None`` until the playback has finished, and for a replay that cannot be verified.
        """
        return self._matches

    def close(self) -> None:
        """Stop all sounds so they do not overlap the next scene's."""
        self._sounds.stop_all()

    def handle_event(self, event: pygame.event.Event) -> None:
        """Escape stops the playback; Enter leaves once it has finished."""
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE or (self.is_finished and event.key in _BACK_KEYS):
            self._on_back()

    def update(self) -> None:
        """Play the next recorded tick at normal speed; check the hash after the last one."""
        if self.is_finished:
            return
        intents = self._replay.recording.intents
        # One recorded intent per update, so playback runs at the game's real tick rate.
        if self._index < len(intents):
            for event in self._replayer.step(self._flow, intents[self._index]):
                self._bus.publish(event)
            self._index += 1
            self._sounds.update()
            self._views.update()
        if self._index >= len(intents):  # right after the last tick: check the state hash
            self._finish()

    def _finish(self) -> None:
        self._finished = True
        self._sounds.silence_loop()
        if not self._replay.verifiable:
            _LOG.info("Replay %s is in an older format and cannot be verified", self._replay.path)
            return
        self._matches = world_state_hash(self._flow) == self._replay.state_hash
        if not self._matches:
            _LOG.warning("Replay %s ended in a different state than recorded", self._replay.path)

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the game, and the end message once the replay has finished.

        The end message takes the place of READY! or GAME OVER on the message row: its
        cells are cleared to the background first, so the two texts never overlap.
        """
        self._views.draw(surface)
        if not self._finished:
            return
        text = self._end_text()
        col = (SCREEN_COLS - len(text)) // 2
        cells = (col * TILE_SIZE, MESSAGE_ROW * TILE_SIZE, BitmapFont.width(text), TILE_SIZE)
        surface.fill(self._background, cells)
        self._font.draw(surface, text, col, MESSAGE_ROW, self._accent_color)

    def _end_text(self) -> str:
        if not self._replay.verifiable:
            return REPLAY_UNVERIFIABLE_TEXT
        return _REPLAY_FINISHED_TEXT if self._matches else _REPLAY_MISMATCH_TEXT
