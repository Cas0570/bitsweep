from collections.abc import Callable

import pygame

from bitsweep.config.constants import GHOST_POINTS
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.rendering.attract_chase import (
    CHASE_END_PAUSE_TICKS,
    CHASE_ENERGIZER_COL,
    CHASE_GHOST_SPACING,
    CHASE_ROW,
    AttractChase,
)
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import ThemeLoader


def _chase() -> AttractChase:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    return AttractChase(theme, BitmapFont(theme.font, theme.manifest.font))


def _until(chase: AttractChase, done: Callable[[], bool], limit: int = 3000) -> int:
    for tick in range(limit):
        if done():
            return tick
        chase.update()
    raise AssertionError("condition never reached")


def test_ghosts_follow_the_player_in_order() -> None:
    chase = _chase()
    for _ in range(10):
        chase.update()
    xs = chase.ghost_xs
    assert all(x is not None for x in xs)
    gaps = [(x or 0) - chase.player_x for x in xs]
    assert gaps == [CHASE_GHOST_SPACING * n for n in (1, 2, 3, 4)]


def test_energizer_is_eaten_when_the_player_reaches_it() -> None:
    chase = _chase()
    centre = CHASE_ENERGIZER_COL * 8 + 4
    _until(chase, lambda: chase.energizer_eaten)
    assert chase.player_x == centre


# Ghost points: 200, 400, 800, 1600 in order, one ghost at a time
def test_ghost_points_come_in_order_from_the_scoring_constants() -> None:
    chase = _chase()
    shown: list[int] = []
    for _ in range(3000):
        chase.update()
        points = chase.popup_points
        if points is not None and (not shown or shown[-1] != points):
            shown.append(points)
        if chase.eaten_count == 4 and points is None:
            break
    assert tuple(shown) == GHOST_POINTS


def test_play_freezes_while_points_show() -> None:
    chase = _chase()
    _until(chase, lambda: chase.popup_points is not None)
    frozen = (chase.player_x, chase.ghost_xs)
    chase.update()
    assert (chase.player_x, chase.ghost_xs) == frozen


def test_run_finishes_once_after_the_player_left_and_the_pause() -> None:
    chase = _chase()
    _until(chase, lambda: chase.eaten_count == 4)
    _until(chase, lambda: chase.player_x > 232)
    states = [chase.finished]
    for _ in range(CHASE_END_PAUSE_TICKS):
        chase.update()
    states.append(chase.finished)
    assert states == [False, True]
    frozen = (chase.player_x, chase.ghost_xs)
    for _ in range(50):
        chase.update()
    assert (chase.finished, chase.player_x, chase.ghost_xs) == (True, *frozen)  # plays only once


def test_reset_rewinds_to_the_initial_state() -> None:
    chase = _chase()
    start = (chase.player_x, chase.ghost_xs)
    _until(chase, lambda: chase.finished)
    chase.reset()
    assert not chase.finished
    assert not chase.energizer_eaten
    assert chase.eaten_count == 0
    assert (chase.player_x, chase.ghost_xs) == start


def test_draw_stays_on_its_rows() -> None:
    chase = _chase()
    for tick in range(0, 900):
        chase.update()
        if tick % 37:
            continue
        surface = pygame.Surface((224, 288), pygame.SRCALPHA)
        chase.draw(surface)
        box = surface.get_bounding_rect()
        if box.height:
            assert box.top >= (CHASE_ROW - 1) * 8 + 4
            assert box.bottom <= (CHASE_ROW + 2) * 8
    assert isinstance(surface, pygame.Surface)
