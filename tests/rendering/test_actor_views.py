from dataclasses import replace

import pygame

from pacman.config.constants import (
    PLAYER_START,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SPRITE_ANCHOR_X,
    SPRITE_ANCHOR_Y,
    SPRITE_SIZE,
)
from pacman.config.settings import DEFAULT_THEME_NAME
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.enums import GhostId
from pacman.domain.maze import Maze
from pacman.domain.world import World
from pacman.rendering.actor_views import GhostView, PlayerView
from pacman.rendering.animation import Animation
from pacman.rendering.sprite_sheet import SpriteSheet
from pacman.resources.theme import Theme, ThemeLoader
from tests.support.intents import NO_INTENT

_WALLS = "#" * 28
_ANIMATION_TICKS = 12


def _world(start_row: str) -> World:
    # The player starts on tile (13, 26) facing left.
    return World(Maze.from_rows((_WALLS, start_row, _WALLS), row_offset=25))


def _drawn(view: PlayerView | GhostView) -> pygame.Surface:
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    view.draw(surface)
    return surface


def _advance(world: World, view: PlayerView) -> None:
    for _ in range(_ANIMATION_TICKS):
        world.step(NO_INTENT)
        view.update()


def test_player_view_draws_anchored_on_the_player_center() -> None:
    # 16 x 16 sprite, top-left at (x - 7, y - 8).
    view = PlayerView(_world(_WALLS).player, ThemeLoader.load(DEFAULT_THEME_NAME))

    bounds = _drawn(view).get_bounding_rect()

    sprite = pygame.Rect(
        PLAYER_START.x - SPRITE_ANCHOR_X, PLAYER_START.y - SPRITE_ANCHOR_Y, SPRITE_SIZE, SPRITE_SIZE
    )
    assert bounds.width > 0
    assert sprite.contains(bounds)


def test_player_view_holds_its_frame_while_blocked() -> None:
    # The start tile is boxed in: the player stops at its center.
    world = _world("#" * 13 + " " + "#" * 14)
    view = PlayerView(world.player, ThemeLoader.load(DEFAULT_THEME_NAME))
    _advance(world, view)
    before = pygame.image.tobytes(_drawn(view), "RGBA")

    _advance(world, view)

    assert pygame.image.tobytes(_drawn(view), "RGBA") == before


def test_player_view_animates_while_moving() -> None:
    world = _world("#" + " " * 26 + "#")
    view = PlayerView(world.player, ThemeLoader.load(DEFAULT_THEME_NAME))
    first_frame = pygame.image.tobytes(_drawn(view), "RGBA")

    _advance(world, view)
    view_frame = pygame.image.tobytes(_drawn(view), "RGBA")

    assert view_frame != first_frame


def test_ghost_view_draws_each_ghost_anchored_and_animated() -> None:
    # Clip ghost.<id>.move.<dir>, drawn at the sprite anchor.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    world = World(Maze.classic())
    views = {
        ghost_id: GhostView(ghost_id, ghost, theme, world.fright)
        for ghost_id, ghost in world.ghosts.items()
    }
    first = {ghost_id: _drawn(view) for ghost_id, view in views.items()}

    for ghost_id, surface in first.items():
        position = world.ghosts[ghost_id].position
        sprite = pygame.Rect(
            position.x - SPRITE_ANCHOR_X, position.y - SPRITE_ANCHOR_Y, SPRITE_SIZE, SPRITE_SIZE
        )
        bounds = surface.get_bounding_rect()
        assert bounds.width > 0
        assert sprite.contains(bounds)
    images = {pygame.image.tobytes(surface, "RGBA") for surface in first.values()}
    assert len(images) == len(GhostId)


def test_ghost_view_changes_frame_as_the_ghost_moves() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    world = World(Maze.classic())
    ghost = world.ghosts[GhostId.CHASER]
    view = GhostView(GhostId.CHASER, ghost, theme, world.fright)
    before = pygame.image.tobytes(_drawn(view), "RGBA")

    for _ in range(_ANIMATION_TICKS):
        world.step(NO_INTENT)
        view.update()

    assert pygame.image.tobytes(_drawn(view), "RGBA") != before


_ENERGIZER_ROW = "#" + " " * 11 + "o" + " " * 15 + "#"


def _first_frame_of(theme: Theme, key: str, ghost: Ghost) -> bytes:
    sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
    clip = Animation(sheet, theme.manifest.animations[key])
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    position = ghost.position
    surface.blit(clip.current_frame, (position.x - SPRITE_ANCHOR_X, position.y - SPRITE_ANCHOR_Y))
    return pygame.image.tobytes(surface, "RGBA")


def _frightened_view() -> tuple[World, Ghost, GhostView, Theme]:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    world = _world(_ENERGIZER_ROW)
    # The shy ghost waits in the house the whole time, frightened too.
    ghost = world.ghosts[GhostId.SHY]
    view = GhostView(GhostId.SHY, ghost, theme, world.fright)
    while not world.fright.is_active:
        world.step(NO_INTENT)
    return world, ghost, view, theme


def test_ghost_view_shows_the_frightened_clip_during_a_fright() -> None:
    # Clip ghost.frightened.
    _, ghost, view, theme = _frightened_view()

    drawn = pygame.image.tobytes(_drawn(view), "RGBA")

    assert drawn == _first_frame_of(theme, "ghost.frightened", ghost)


def test_ghost_view_alternates_flashing_and_frightened_looks() -> None:
    # Estimated, not in the original arcade data: 7 ticks alternate look, 7 ticks normal look.
    world, ghost, view, theme = _frightened_view()
    while not world.fright.shows_alternate_look:
        world.step(NO_INTENT)
    alternate = pygame.image.tobytes(_drawn(view), "RGBA")
    flashing = _first_frame_of(theme, "ghost.flashing", ghost)
    for _ in range(7):
        world.step(NO_INTENT)

    normal = pygame.image.tobytes(_drawn(view), "RGBA")

    assert (alternate == flashing, normal == _first_frame_of(theme, "ghost.frightened", ghost)) == (
        True,
        True,
    )


def test_ghost_view_returns_to_the_move_clip_after_the_fright() -> None:
    world, ghost, view, theme = _frightened_view()
    while world.fright.is_active:
        world.step(NO_INTENT)

    drawn = pygame.image.tobytes(_drawn(view), "RGBA")

    move_clip = pygame.image.tobytes(
        _drawn(GhostView(GhostId.SHY, ghost, theme, world.fright)), "RGBA"
    )
    assert (ghost.is_waiting, drawn == move_clip) == (True, True)
    assert drawn != _first_frame_of(theme, "ghost.frightened", ghost)


def test_ghost_view_shows_the_eyes_clip_for_an_eaten_ghost() -> None:
    # Clip ghost.eyes.<dir>.
    _, ghost, view, theme = _frightened_view()
    ghost.eat()

    drawn = pygame.image.tobytes(_drawn(view), "RGBA")

    eyes_key = f"ghost.eyes.{ghost.direction.name.lower()}"
    assert (ghost.is_eyes, drawn == _first_frame_of(theme, eyes_key, ghost)) == (True, True)


def test_player_view_plays_the_death_clip_while_dying_and_restarts_it() -> None:
    # Clip player.death while the player is dying.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    view = PlayerView(_world(_WALLS).player, theme)
    alive = _drawn(view).get_view("1").raw

    view.update_death(True)
    first = _drawn(view).get_view("1").raw
    for _ in range(_ANIMATION_TICKS):
        view.update_death(True)
    later = _drawn(view).get_view("1").raw
    view.update_death(False)
    restored = _drawn(view).get_view("1").raw

    assert first != alive
    assert later != first
    assert restored == alive


def _round_frame(theme: Theme) -> bytes:
    clip = theme.manifest.animations["player.round"]
    sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
    return pygame.image.tobytes(Animation(sheet, clip).current_frame, "RGBA")


def _sprite_bytes(view: PlayerView) -> bytes:
    position = PLAYER_START
    surface = _drawn(view)
    rect = (position.x - SPRITE_ANCHOR_X, position.y - SPRITE_ANCHOR_Y, SPRITE_SIZE, SPRITE_SIZE)
    return pygame.image.tobytes(surface.subsurface(rect), "RGBA")


def test_player_view_shows_the_round_frame_in_ready_until_the_first_step() -> None:
    # The arcade shows the full circle until the first move; the theme names it.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    world = _world("#" + " " * 26 + "#")
    view = PlayerView(world.player, theme)
    view.update_ready(True)

    assert _sprite_bytes(view) == _round_frame(theme)

    world.step(NO_INTENT)
    view.update()
    view.update_ready(False)

    assert _sprite_bytes(view) != _round_frame(theme)


def test_player_view_without_a_round_key_keeps_the_movement_frame() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    animations = {k: v for k, v in theme.manifest.animations.items() if k != "player.round"}
    bare = replace(theme, manifest=replace(theme.manifest, animations=animations))
    view = PlayerView(_world(_WALLS).player, bare)
    before = _sprite_bytes(view)

    view.update_ready(True)

    assert _sprite_bytes(view) == before
