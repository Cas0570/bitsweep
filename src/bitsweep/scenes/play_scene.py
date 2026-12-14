from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Final

import pygame

from bitsweep.audio.sound_manager import SoundManager
from bitsweep.audio.sound_player import PygameSoundPlayer, SoundPlayer
from bitsweep.config.constants import MESSAGE_ROW, RNG_SEED, SCREEN_COLS
from bitsweep.config.settings import DEFAULT_VOLUME
from bitsweep.controls.keyboard import KeyboardController
from bitsweep.core.events import EventBus
from bitsweep.core.intent import Intent
from bitsweep.core.rng import GameRng
from bitsweep.domain.enums import GamePhaseKind
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.maze import Maze
from bitsweep.domain.replay import InputRecorder, InputReplayer, Recording
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.domain.world import World
from bitsweep.rendering.debug_overlay import DebugOverlay
from bitsweep.rendering.game_views import GameViews
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme
from bitsweep.scenes.scene import Scene

_PAUSED_TEXT: Final = "PAUSED"


class PlayScene(Scene):
    """Play games on the classic maze through the game flow phases and show the score."""

    def __init__(
        self,
        theme: Theme,
        bus: EventBus | None = None,
        player: SoundPlayer | None = None,
        volume: float = DEFAULT_VOLUME,
        *,
        scores: ScoreKeeper | None = None,
        on_exit: Callable[[], None],
        key_bindings: Mapping[str, Sequence[str]] | None = None,
        seed: int = RNG_SEED,
        on_game_end: Callable[[Recording, GameFlow], None] | None = None,
    ) -> None:
        """Build the scene.

        Args:
            theme: The loaded theme.
            bus: The event bus; a new one when omitted.
            player: The sound player; a pygame one when omitted.
            volume: Master volume from 0.0 to 1.0.
            scores: The session's score keeper (keeps the high score); a new one when omitted.
            on_exit: Called when ESC is pressed or the game is over.
            key_bindings: Action name to key names; the defaults when omitted.
            seed: The seed of the game RNG (recorded for the replay).
            on_game_end: Called with the recording and the flow when a game ends or ESC
                leaves it, unless the player never pressed a direction (such games are not saved).
        """
        self._flow = GameFlow(Maze.classic(), GameRng(seed), scores=scores)
        self._recorder = InputRecorder(seed, self._flow.world.scores.starting_lives)
        self._on_game_end = on_game_end
        self._on_exit = on_exit
        self._paused = False
        self._world = self._flow.world
        self._bus = bus if bus is not None else EventBus()
        sound_player = player if player is not None else PygameSoundPlayer(theme.sounds)
        self._sounds = SoundManager(sound_player, self._bus, self._flow, volume)
        self._controls = KeyboardController(key_bindings)
        self._debug_overlay = DebugOverlay(self._world, theme)
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._views = GameViews(self._flow, theme, self._font)
        self._accent_color = theme.colors["text_accent"]

    @property
    def is_paused(self) -> bool:
        """Return whether P froze the game."""
        return self._paused

    @property
    def flow(self) -> GameFlow:
        """Return the game flow that runs the phases."""
        return self._flow

    @property
    def world(self) -> World:
        """Return the simulated world."""
        return self._world

    @property
    def recording(self) -> Recording:
        """Return the ticks of the current game recorded so far."""
        return self._recorder.recording()

    @property
    def debug_overlay(self) -> DebugOverlay:
        """Return the developer overlay that F1 toggles."""
        return self._debug_overlay

    @property
    def sounds(self) -> SoundManager:
        """Return the sound manager that M mutes."""
        return self._sounds

    @property
    def bus(self) -> EventBus:
        """Return the bus that receives each tick's domain events."""
        return self._bus

    def close(self) -> None:
        """Stop all sounds so they do not overlap the next scene's."""
        self._sounds.stop_all()

    def handle_event(self, event: pygame.event.Event) -> None:
        """Pass keyboard events to the controller."""
        self._controls.handle_event(event)

    def update(self) -> None:
        """Run one game-flow tick, publish its events and toggle the debug overlay on F1.

        P pauses and resumes (not during READY!); while paused nothing advances. ESC and the end of
        GAME_OVER call ``on_exit`` (back to the title).
        """
        intent = self._controls.intent()
        self._apply_presentation_toggles(intent)
        if intent.quit:
            self._leave()
            return
        if self._update_pause(intent):
            return
        self._step(intent)
        if self._flow.is_over:
            self._leave()
            return
        self._sounds.update()
        self._views.update()

    def _apply_presentation_toggles(self, intent: Intent) -> None:
        if intent.debug_toggle:
            self._debug_overlay.toggle()
        if intent.mute_toggle:
            self._sounds.toggle_mute()

    def _update_pause(self, intent: Intent) -> bool:
        """Apply a pause press and return whether the game is paused this tick."""
        # Pause cannot start during READY but can always end. Paused ticks are neither recorded
        # nor ticked, so a replay needs no pause information.
        if intent.pause and (self._paused or self._flow.phase.kind is not GamePhaseKind.READY):
            self._paused = not self._paused
            if self._paused:
                self._sounds.silence_loop()
        return self._paused

    def _step(self, intent: Intent) -> None:
        """Record the tick's gameplay input, run it the way a replay does and publish its events."""
        # Only direction and the invincibility toggle change the game, so only they are recorded.
        # The recorded intent then runs through the replayer's own step, so recording and
        # playback share one code path and cannot drift apart.
        recorded = Intent(direction=intent.direction, invincible_toggle=intent.invincible_toggle)
        self._recorder.record(recorded)
        for event in InputReplayer.step(self._flow, recorded):
            self._bus.publish(event)

    def _leave(self) -> None:
        self._end_game()
        self._on_exit()

    def _end_game(self) -> None:
        # A game in which the player never pressed a direction is not passed on (not saved).
        recording = self._recorder.recording()
        if self._on_game_end is not None and recording.has_player_input:
            self._on_game_end(recording, self._flow)

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the maze, pellets, bonus item, player, ghosts, HUD and the debug overlay."""
        self._views.draw(surface)
        if self._paused:
            col = (SCREEN_COLS - len(_PAUSED_TEXT)) // 2
            self._font.draw(surface, _PAUSED_TEXT, col, MESSAGE_ROW, self._accent_color)
        self._debug_overlay.draw(surface)
