from dataclasses import replace

import pygame

from bitsweep.config.constants import (
    BONUS_POSITION,
    BONUS_SPAWN_PELLETS,
    BONUS_TILE,
    RNG_SEED,
    SPRITE_ANCHOR_X,
    SPRITE_ANCHOR_Y,
    SPRITE_SIZE,
    TILE_SIZE,
)
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.rng import GameRng
from bitsweep.domain.bonus import BonusItem
from bitsweep.rendering.bonus_view import BonusView
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme, ThemeLoader
from tests.support.drawing import drawn


def _view(bonus: BonusItem, *, sprites: bool = False) -> tuple[BonusView, Theme]:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    if not sprites:  # the font fallback path: a theme without score sprites
        theme = replace(theme, manifest=replace(theme.manifest, points={}))
    return BonusView(bonus, theme, BitmapFont(theme.font, theme.manifest.font)), theme


def _spawned() -> BonusItem:
    bonus = BonusItem(1)
    bonus.on_pellets_eaten(BONUS_SPAWN_PELLETS[0], GameRng(RNG_SEED))
    return bonus


def test_nothing_is_drawn_without_a_bonus() -> None:
    view, _ = _view(BonusItem(1))

    assert drawn(view).get_bounding_rect().width == 0


def test_active_item_is_drawn_anchored_on_its_position() -> None:
    # The bonus sits at pixel (111, 164); sprites are drawn with their top-left at (x - 7, y - 8).
    view, _ = _view(_spawned())
    view.update()

    bounds = drawn(view).get_bounding_rect()

    sprite = pygame.Rect(
        BONUS_POSITION.x - SPRITE_ANCHOR_X,
        BONUS_POSITION.y - SPRITE_ANCHOR_Y,
        SPRITE_SIZE,
        SPRITE_SIZE,
    )
    assert bounds.width > 0
    assert sprite.contains(bounds)


def test_eaten_item_shows_its_points_on_its_row() -> None:
    # The points are shown where the item was.
    bonus = _spawned()
    view, theme = _view(bonus)
    bonus.tick(BONUS_TILE)

    surface = drawn(view)

    bounds = surface.get_bounding_rect()
    row_top = BONUS_TILE.row * TILE_SIZE
    assert (bounds.top >= row_top, bounds.bottom <= row_top + TILE_SIZE) == (True, True)
    assert bounds.left <= BONUS_POSITION.x <= bounds.right
    colors = {
        surface.get_at((x, y))[:3]
        for x in range(bounds.left, bounds.right)
        for y in range(bounds.top, bounds.bottom)
    }
    assert theme.colors["text_accent"] in colors


def test_removed_item_draws_nothing() -> None:
    bonus = _spawned()
    view, _ = _view(bonus)

    bonus.remove()

    assert drawn(view).get_bounding_rect().width == 0


def test_eaten_item_shows_the_theme_points_sprite_centred_on_it() -> None:
    # The theme's own score sprite replaces the font text.
    bonus = _spawned()
    view, theme = _view(bonus, sprites=True)
    bonus.tick(BONUS_TILE)
    points = bonus.shown_points
    assert points is not None
    x, y, width, height = theme.manifest.points[str(points)]

    surface = drawn(view)

    left = BONUS_POSITION.x - width // 2
    top = BONUS_POSITION.y - height // 2
    assert surface.get_bounding_rect().width > 0
    assert pygame.image.tobytes(surface.subsurface((left, top, width, height)), "RGBA") == (
        pygame.image.tobytes(theme.sprite_sheet.subsurface((x, y, width, height)), "RGBA")
    )
