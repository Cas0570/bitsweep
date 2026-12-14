import pygame

from bitsweep.audio.sound_manager import SoundManager
from bitsweep.audio.sound_player import PygameSoundPlayer
from bitsweep.config.constants import PLAYER_START
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.events import EventBus
from bitsweep.domain.enums import BonusKind, GhostId, PelletKind
from bitsweep.domain.events import (
    BonusEaten,
    EnergizerEaten,
    ExtraLifeAwarded,
    GhostEaten,
    PelletEaten,
    PlayerDied,
)
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.maze import Maze
from bitsweep.resources.theme import ThemeLoader
from tests.support.intents import NO_INTENT


class FakePlayer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str | float]] = []

    def play(self, key: str) -> None:
        self.calls.append(("play", key))

    def play_loop(self, key: str) -> None:
        self.calls.append(("loop", key))

    def stop_loop(self) -> None:
        self.calls.append(("stop", ""))

    def stop_all(self) -> None:
        self.calls.append(("stop_all", ""))

    def set_volume(self, volume: float) -> None:
        self.calls.append(("volume", volume))

    def played(self) -> list[str]:
        return [str(arg) for name, arg in self.calls if name == "play"]

    def loops(self) -> list[str]:
        return [str(arg) for name, arg in self.calls if name == "loop"]


def _setup(volume: float = 1.0) -> tuple[FakePlayer, EventBus, GameFlow, SoundManager]:
    player, bus, flow = FakePlayer(), EventBus(), GameFlow(Maze.classic())
    return player, bus, flow, SoundManager(player, bus, flow, volume)


def _dot() -> PelletEaten:
    return PelletEaten(PelletKind.DOT, 10, PLAYER_START)


def test_munch_alternates_between_the_two_sounds() -> None:
    player, bus, _, _ = _setup()
    for _ in range(3):
        bus.publish(_dot())
    assert player.played() == ["munch_a", "munch_b", "munch_a"]


def test_events_play_their_one_shots() -> None:
    player, bus, _, _ = _setup()
    bus.publish(PelletEaten(PelletKind.ENERGIZER, 50, PLAYER_START))
    bus.publish(EnergizerEaten(PLAYER_START))
    bus.publish(GhostEaten(GhostId.CHASER, 200, PLAYER_START))
    bus.publish(BonusEaten(BonusKind.CHERRY, 100, PLAYER_START))
    bus.publish(ExtraLifeAwarded(4))
    bus.publish(PlayerDied(PLAYER_START))
    assert player.played() == [
        "energizer",
        "ghost_eaten",
        "bonus_eaten",
        "extra_life",
        "death",
    ]


def test_game_start_plays_once_and_the_loop_waits_for_play() -> None:
    player, _, _, sounds = _setup()
    sounds.update()
    sounds.update()
    assert player.played() == ["game_start"]
    assert player.loops() == []
    assert ("stop", "") in player.calls


def test_siren_plays_while_playing_and_rises_as_pellets_run_out() -> None:
    player, _, flow, sounds = _setup()
    for _ in range(300):
        flow.tick(NO_INTENT)
    sounds.update()
    assert player.loops()[-1] == "siren_1"
    tiles = [tile for tile, _ in flow.world.pellets]
    for tile in tiles[:-15]:
        flow.world.pellets.eat(tile)
    sounds.update()
    assert player.loops()[-1] == "siren_5"


def test_loop_priority_is_eyes_then_fright_then_siren() -> None:
    player, _, flow, sounds = _setup()
    for _ in range(300):
        flow.tick(NO_INTENT)
    world = flow.world
    world.fright.start()
    sounds.update()
    assert player.loops()[-1] == "fright_loop"
    ghost = next(iter(world.ghosts.values()))
    ghost.on_energizer(True)
    ghost.eat()
    assert ghost.is_eyes
    sounds.update()
    assert player.loops()[-1] == "eyes_loop"


def test_mute_toggles_volume_and_master_volume_is_applied() -> None:
    player, _, _, sounds = _setup(0.5)
    assert player.calls[0] == ("volume", 0.5)
    sounds.toggle_mute()
    assert sounds.muted
    assert player.calls[-1] == ("volume", 0.0)
    sounds.toggle_mute()
    assert player.calls[-1] == ("volume", 0.5)


def test_pygame_player_is_silent_without_loaded_sounds() -> None:
    # A fresh mixer, so no sound from an earlier test is still playing.
    pygame.mixer.quit()
    pygame.mixer.init()
    try:
        player = PygameSoundPlayer({})
        player.play("munch_a")
        player.play_loop("siren_1")
        assert not pygame.mixer.get_busy()
        player.stop_loop()
        player.stop_all()
        player.set_volume(0.5)
        assert not pygame.mixer.get_busy()
    finally:
        pygame.mixer.quit()


def test_pygame_player_plays_theme_sounds_and_keeps_the_same_loop() -> None:
    pygame.mixer.init()
    try:
        theme = ThemeLoader.load(DEFAULT_THEME_NAME)
        player = PygameSoundPlayer(theme.sounds)
        player.set_volume(0.3)
        player.play("munch_a")
        player.play_loop("siren_1")
        player.play_loop("siren_1")
        assert theme.sounds["siren_1"].get_num_channels() == 1
        player.play_loop("fright_loop")
        assert theme.sounds["siren_1"].get_num_channels() == 0
        player.stop_loop()
        assert theme.sounds["fright_loop"].get_num_channels() == 0
    finally:
        pygame.mixer.quit()
