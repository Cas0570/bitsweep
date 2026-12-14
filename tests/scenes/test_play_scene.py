import pygame

from bitsweep.config.constants import (
    DEATH_FREEZE_TICKS,
    PLAYER_START,
    READY_NEW_GAME_TICKS,
    TILE_SIZE,
)
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.direction import Direction
from bitsweep.domain.enums import GamePhaseKind, GhostId
from bitsweep.domain.events import PelletEaten
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.resources.theme import ThemeLoader
from bitsweep.scenes.play_scene import PlayScene
from tests.audio.test_sound_manager import FakePlayer


def test_keys_steer_the_player_and_eaten_pellets_reach_the_bus() -> None:
    scene = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), on_exit=lambda: None)
    eaten: list[PelletEaten] = []
    scene.bus.subscribe(PelletEaten, eaten.append)

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    for _ in range(READY_NEW_GAME_TICKS + 3 * TILE_SIZE):
        scene.update()

    assert scene.flow.phase.kind is GamePhaseKind.PLAYING
    assert scene.world.player.direction is Direction.RIGHT
    assert scene.world.player.position.x > PLAYER_START.x
    assert eaten
    assert scene.world.scores.score == sum(event.points for event in eaten)


def test_score_is_drawn_top_left() -> None:
    # The score is drawn on row 1, ending at column 6.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scene = PlayScene(theme, on_exit=lambda: None)
    surface = VirtualScreen().surface

    scene.draw(surface)

    score_area = surface.subsurface((0, TILE_SIZE, 7 * TILE_SIZE, TILE_SIZE))
    colors = {score_area.get_at((x, y))[:3] for x in range(56) for y in range(8)}
    assert theme.colors["text"] in colors


def test_f1_toggles_the_debug_overlay() -> None:
    scene = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), on_exit=lambda: None)

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F1))
    scene.update()
    shown = scene.debug_overlay.visible
    scene.update()
    still_shown = scene.debug_overlay.visible
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F1))
    scene.update()

    assert (shown, still_shown, scene.debug_overlay.visible) == (True, True, False)


def _is_drawn_at_start(scene: PlayScene, background: tuple[int, int, int]) -> tuple[bool, bool]:
    """Return whether the shy ghost's and the player's start points are drawn over."""
    surface = VirtualScreen().surface
    scene.draw(surface)
    shy = scene.world.ghosts[GhostId.SHY].position
    return (
        surface.get_at((shy.x, shy.y))[:3] != background,
        surface.get_at((PLAYER_START.x, PLAYER_START.y))[:3] != background,
    )


def test_actors_appear_for_the_second_half_of_the_new_game_ready() -> None:
    # READY (new game) shows the actors for its second half.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scene = PlayScene(theme, on_exit=lambda: None)
    background = theme.colors["background"]

    hidden = _is_drawn_at_start(scene, background)
    for _ in range(READY_NEW_GAME_TICKS // 2):
        scene.update()
    shown = _is_drawn_at_start(scene, background)

    assert (hidden, shown) == ((False, False), (True, True))


def test_f2_toggles_invincibility() -> None:
    scene = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), on_exit=lambda: None)
    start = scene.flow.world.invincible

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2))
    scene.update()

    assert (start, scene.flow.world.invincible) == (False, True)


def test_death_animation_changes_the_player_image_after_the_freeze() -> None:
    # DYING freezes, then the death animation plays.
    scene = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), on_exit=lambda: None)
    for _ in range(20_000):
        if scene.flow.phase.kind is GamePhaseKind.DYING:
            break
        scene.update()
    assert scene.flow.phase.kind is GamePhaseKind.DYING

    def _player_pixels() -> bytes:
        surface = VirtualScreen().surface
        scene.draw(surface)
        position = scene.world.player.position
        area = pygame.Rect(position.x - 8, position.y - 8, 16, 16)
        return pygame.image.tobytes(surface.subsurface(area), "RGB")

    for _ in range(DEATH_FREEZE_TICKS + 1):
        scene.update()
    early = _player_pixels()
    for _ in range(15):
        scene.update()

    assert scene.flow.phase.is_player_dying
    assert _player_pixels() != early


def test_m_mutes_and_play_scene_drives_the_sound_player() -> None:
    player = FakePlayer()
    scene = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), player=player, on_exit=lambda: None)

    scene.update()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    scene.update()

    assert "game_start" in player.played()
    assert scene.sounds.muted
