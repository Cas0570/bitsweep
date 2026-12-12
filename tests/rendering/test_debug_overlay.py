import pygame

from pacman.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH, TILE_SIZE
from pacman.config.settings import DEFAULT_THEME_NAME
from pacman.domain.maze import Maze
from pacman.domain.world import World
from pacman.rendering.debug_overlay import DebugOverlay
from pacman.resources.theme import ThemeLoader


def _drawn(overlay: DebugOverlay) -> pygame.Surface:
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.draw(surface)
    return surface


def test_overlay_starts_hidden_and_draws_nothing() -> None:
    overlay = DebugOverlay(World(Maze.classic()), ThemeLoader.load(DEFAULT_THEME_NAME))

    assert not overlay.visible
    assert _drawn(overlay).get_bounding_rect().width == 0


def test_toggle_shows_the_grid_targets_and_mode() -> None:
    world = World(Maze.classic())
    overlay = DebugOverlay(world, ThemeLoader.load(DEFAULT_THEME_NAME))

    overlay.toggle()
    surface = _drawn(overlay)

    assert overlay.visible
    # A cross on every ghost's target tile: both diagonal corners are painted opaque.
    for target in world.ghost_targets().values():
        left, top = target.col * TILE_SIZE, target.row * TILE_SIZE
        far = TILE_SIZE - 1
        assert surface.get_at((left + far, top + far)).a == 255
        assert surface.get_at((left + 1, top + far - 1)).a == 255
    # Grid lines cover the whole screen.
    assert surface.get_at((0, SCREEN_HEIGHT // 2)).a > 0
    overlay.toggle()
    assert not overlay.visible


def test_invincible_label_shows_next_to_the_mode_only_while_on() -> None:
    world = World(Maze.classic())
    overlay = DebugOverlay(world, ThemeLoader.load(DEFAULT_THEME_NAME))
    overlay.toggle()

    plain = pygame.image.tobytes(_drawn(overlay), "RGBA")
    world.invincible = True
    labelled = pygame.image.tobytes(_drawn(overlay), "RGBA")
    world.invincible = False
    again = pygame.image.tobytes(_drawn(overlay), "RGBA")

    assert (plain != labelled, plain == again) == (True, True)
