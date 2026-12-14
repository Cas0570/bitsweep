"""Turn domain events and game state into sounds. Never mutates domain state."""

from __future__ import annotations

from typing import Final

from bitsweep.audio.sound_player import SoundPlayer
from bitsweep.config.constants import READY_NEW_GAME_TICKS
from bitsweep.config.settings import DEFAULT_VOLUME, MAX_VOLUME, MIN_VOLUME
from bitsweep.core.events import EventBus
from bitsweep.domain.enums import GamePhaseKind, PelletKind
from bitsweep.domain.events import (
    BonusEaten,
    EnergizerEaten,
    ExtraLifeAwarded,
    GhostEaten,
    PelletEaten,
    PlayerDied,
)
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.game_phases import GamePhase

# Estimated; not in the original arcade data. Siren level by pellets remaining: the first
# pair whose limit covers the count wins.
SIREN_LEVEL_LIMITS: Final = ((20, 5), (60, 4), (100, 3), (160, 2))
SIREN_BASE_LEVEL: Final = 1
_LOOPING_PHASES: Final = frozenset({GamePhaseKind.PLAYING, GamePhaseKind.GHOST_EATEN})


class SoundManager:
    """Play one-shot sounds for domain events and pick the background loop each tick.

    The loop priority is eyes, then fright, then the siren whose level grows as
    pellets run out. The loop plays only while the game runs or ghosts are being
    eaten.
    """

    def __init__(
        self, player: SoundPlayer, bus: EventBus, flow: GameFlow, volume: float = DEFAULT_VOLUME
    ) -> None:
        """Subscribe to the bus.

        Args:
            player: Where the sounds go.
            bus: The bus that carries the domain events.
            flow: The game flow whose phase and world pick the background loop.
            volume: Master volume from 0.0 to 1.0.
        """
        self._player = player
        self._flow = flow
        self._volume = max(MIN_VOLUME, min(MAX_VOLUME, volume))
        self._muted = False
        self._munch_key = "munch_a"
        # The phase seen last tick; held (not its id) so a freed phase's id cannot be reused.
        self._last_phase: GamePhase | None = None
        self._apply_volume()
        bus.subscribe(PelletEaten, self._on_pellet)
        bus.subscribe(EnergizerEaten, self._on_energizer)
        bus.subscribe(GhostEaten, self._on_ghost_eaten)
        bus.subscribe(BonusEaten, self._on_bonus)
        bus.subscribe(ExtraLifeAwarded, self._on_extra_life)
        bus.subscribe(PlayerDied, self._on_death)

    @property
    def muted(self) -> bool:
        """Return whether the sound is muted."""
        return self._muted

    @property
    def volume(self) -> float:
        """Return the master volume."""
        return self._volume

    def toggle_mute(self) -> None:
        """Switch between muted and the master volume."""
        self._muted = not self._muted
        self._apply_volume()

    def silence_loop(self) -> None:
        """Stop the background loop (while paused); the next ``update`` restarts it."""
        self._player.stop_loop()

    def stop_all(self) -> None:
        """Stop every sound, e.g. when the scene is left."""
        self._player.stop_all()

    def update(self) -> None:
        """Start the game-start jingle on a new game and pick the background loop.

        Call once per tick after the tick's events were published.
        """
        phase = self._flow.phase
        if phase is not self._last_phase:
            self._last_phase = phase
            # Only a new game's READY lasts READY_NEW_GAME_TICKS; a new life's READY is shorter.
            if phase.kind is GamePhaseKind.READY and phase.duration_ticks == READY_NEW_GAME_TICKS:
                self._player.play("game_start")
        if phase.kind in _LOOPING_PHASES:
            self._player.play_loop(self._loop_key())
        else:
            self._player.stop_loop()

    def _loop_key(self) -> str:
        world = self._flow.world
        if any(ghost.is_eyes for ghost in world.ghosts.values()):
            return "eyes_loop"
        if world.fright.is_active:
            return "fright_loop"
        remaining = world.pellets.remaining
        level = next((lvl for limit, lvl in SIREN_LEVEL_LIMITS if remaining <= limit), None)
        return f"siren_{level or SIREN_BASE_LEVEL}"

    def _apply_volume(self) -> None:
        self._player.set_volume(0.0 if self._muted else self._volume)

    def _on_pellet(self, event: PelletEaten) -> None:
        if event.kind is PelletKind.DOT:
            self._player.play(self._munch_key)
            self._munch_key = "munch_b" if self._munch_key == "munch_a" else "munch_a"

    def _on_energizer(self, _event: EnergizerEaten) -> None:
        self._player.play("energizer")

    def _on_ghost_eaten(self, _event: GhostEaten) -> None:
        self._player.play("ghost_eaten")

    def _on_bonus(self, _event: BonusEaten) -> None:
        self._player.play("bonus_eaten")

    def _on_extra_life(self, _event: ExtraLifeAwarded) -> None:
        self._player.play("extra_life")

    def _on_death(self, _event: PlayerDied) -> None:
        self._player.play("death")
