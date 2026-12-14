import itertools
from dataclasses import dataclass, replace
from typing import cast

import pygame

from bitsweep.config.constants import (
    ONE_UP_BLINK_TICKS,
    READY_NEW_GAME_TICKS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SPRITE_SIZE,
    TILE_SIZE,
)
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.geometry import PixelPos
from bitsweep.core.intent import Intent
from bitsweep.domain.enums import GamePhaseKind, GhostId
from bitsweep.domain.events import GhostEaten
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.game_phases import GameOver, GamePhase, GhostEatenFreeze
from bitsweep.domain.maze import Maze
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.domain.world import World
from bitsweep.rendering.hud_view import TWO_UP_COL, HudView
from bitsweep.rendering.maze_view import MazeView
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme, ThemeLoader
from tests.support.local_themes import load_local_theme

_THEME = ThemeLoader.load(DEFAULT_THEME_NAME)
_TEXT = _THEME.colors["text"]
_ACCENT = _THEME.colors["text_accent"]
_RED = _THEME.colors["text_red"]
_MIN_WALL_MARGIN = 4  # px of free corridor between a wall and the text
_MIN_GAME_OVER_MARGIN = (
    1  # px: two blank tiles leave 2/3 px (synthetic theme), 5/4 px (local `original` theme)
)
_MIN_WORD_GAP = 8  # px between GAME and OVER: at least one blank tile


@dataclass
class _FlowAt:
    """Stand-in flow showing a chosen phase over a real world."""

    world: World
    phase: GamePhase


def _flow_at(phase: GamePhase) -> GameFlow:
    return cast("GameFlow", _FlowAt(GameFlow(Maze.classic()).world, phase))


def _hud(flow: GameFlow, theme: Theme = _THEME) -> HudView:
    return HudView(flow, theme, BitmapFont(_THEME.font, _THEME.manifest.font))


def _drawn(hud: HudView) -> pygame.Surface:
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    hud.draw(surface, 0)
    return surface


def _colors(surface: pygame.Surface, rect: tuple[int, int, int, int]) -> set[tuple[int, ...]]:
    area = surface.subsurface(rect)
    return {tuple(area.get_at((x, y)))[:3] for x in range(rect[2]) for y in range(rect[3])}


def _tiles(col: int, row: int, cols: int) -> tuple[int, int, int, int]:
    return (col * TILE_SIZE, row * TILE_SIZE, cols * TILE_SIZE, TILE_SIZE)


def _is_blank(surface: pygame.Surface, rect: tuple[int, int, int, int]) -> bool:
    return _colors(surface, rect) == {(0, 0, 0)}


def test_labels_and_scores_are_drawn_at_the_top() -> None:
    surface = _drawn(_hud(GameFlow(Maze.classic())))

    assert _TEXT in _colors(surface, _tiles(3, 0, 3))  # 1UP
    assert _TEXT in _colors(surface, _tiles(9, 0, 10))  # HIGH SCORE
    assert _TEXT in _colors(surface, _tiles(5, 1, 2))  # score "00"
    assert _is_blank(surface, _tiles(12, 1, 6))  # no high score digits at zero


def test_high_score_digits_are_drawn_once_above_zero() -> None:
    flow = GameFlow(Maze.classic(), scores=ScoreKeeper(high_score=1230))
    surface = _drawn(_hud(flow))

    assert _TEXT in _colors(surface, _tiles(13, 1, 4))
    assert _TEXT in _colors(surface, _tiles(5, 1, 2))  # own score still "00"


def test_reserve_lives_are_one_less_than_lives() -> None:
    flow = GameFlow(Maze.classic())
    surface = _drawn(_hud(flow))
    y = (36 - 2) * TILE_SIZE

    assert not _is_blank(surface, (0, y, SPRITE_SIZE, SPRITE_SIZE))
    assert not _is_blank(surface, (SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))
    assert _is_blank(surface, (2 * SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))


def test_hud_shows_the_chosen_starting_lives() -> None:
    """Five starting lives show four reserve icons."""
    surface = _drawn(_hud(GameFlow(Maze.classic(), starting_lives=5)))
    y = (36 - 2) * TILE_SIZE
    for slot in range(4):
        assert not _is_blank(surface, (slot * SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))
    assert _is_blank(surface, (4 * SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))


def test_level_one_shows_a_single_icon_at_the_bottom_right() -> None:
    surface = _drawn(_hud(GameFlow(Maze.classic())))
    y = (36 - 2) * TILE_SIZE

    assert not _is_blank(surface, (SCREEN_WIDTH - SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))
    assert _is_blank(surface, (SCREEN_WIDTH - 2 * SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))


def test_only_the_last_seven_levels_show_icons() -> None:
    flow = GameFlow(Maze.classic())
    flow.world.start_level(12)
    surface = _drawn(_hud(flow))
    y = (36 - 2) * TILE_SIZE

    for slot in range(1, 8):
        rect = (SCREEN_WIDTH - slot * SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE)
        assert not _is_blank(surface, rect)
    assert _is_blank(surface, (SCREEN_WIDTH - 8 * SPRITE_SIZE, y, SPRITE_SIZE, SPRITE_SIZE))


def test_ready_text_is_drawn_on_row_20() -> None:
    flow = GameFlow(Maze.classic())
    assert flow.phase.kind is GamePhaseKind.READY

    surface = _drawn(_hud(flow))

    assert _ACCENT in _colors(surface, _tiles(11, 20, 6))


def test_game_over_text_is_drawn_on_row_20() -> None:
    surface = _drawn(_hud(_flow_at(GameOver())))

    assert _RED in _colors(surface, _tiles(9, 20, 10))
    assert _ACCENT not in _colors(surface, _tiles(9, 20, 10))


def _ink_and_walls(theme: Theme, flow: GameFlow) -> tuple[list[int], int, int]:
    """Return the text ink columns on row 20 and the nearest wall pixels left and right of x=112."""
    walls = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    MazeView(Maze.classic(), theme).draw(walls)
    background = tuple(walls.get_at((112, 164)))
    y = 20 * TILE_SIZE + 3  # the middle of the row
    wall_x = [x for x in range(SCREEN_WIDTH) if tuple(walls.get_at((x, y))) != background]
    left = max(x for x in wall_x if x < 112)
    right = min(x for x in wall_x if x >= 112)
    shown = walls.copy()
    HudView(flow, theme, BitmapFont(theme.font, theme.manifest.font)).draw(shown, 0)
    ink = [
        x
        for x in range(left + 1, right)
        if any(
            tuple(shown.get_at((x, row))) != tuple(walls.get_at((x, row)))
            for row in range(20 * TILE_SIZE, 21 * TILE_SIZE)
        )
    ]
    return ink, left, right


def _themes() -> list[Theme]:
    themes = [_THEME]
    local = load_local_theme("original")  # the user's gitignored local theme, if present
    if local is not None:
        themes.append(local)
    return themes


def test_game_over_fits_between_the_walls_with_a_margin_and_is_centred() -> None:
    # The corridor on row 20 is bounded by the two wall pillars.
    for theme in _themes():
        ink, left, right = _ink_and_walls(theme, _flow_at(GameOver()))
        assert ink[0] - left - 1 >= _MIN_GAME_OVER_MARGIN, (theme.manifest.name, ink[0], left)
        assert right - ink[-1] - 1 >= _MIN_GAME_OVER_MARGIN, (theme.manifest.name, ink[-1], right)
        assert abs((ink[0] + ink[-1]) - (left + right)) <= 2, (
            theme.manifest.name
        )  # centred within 1 px


def test_game_over_has_a_clear_word_gap() -> None:
    for theme in _themes():
        ink, _left, _right = _ink_and_walls(theme, _flow_at(GameOver()))
        gap = max(b - a - 1 for a, b in itertools.pairwise(ink))
        assert gap >= _MIN_WORD_GAP


def test_ready_is_centred_in_the_corridor() -> None:
    for theme in _themes():
        ink, left, right = _ink_and_walls(theme, GameFlow(Maze.classic()))
        assert abs((ink[0] + ink[-1]) - (left + right)) <= 4
        assert ink[0] - left - 1 >= _MIN_WALL_MARGIN


def test_game_over_falls_back_to_the_accent_colour_without_text_red() -> None:
    colors = {key: value for key, value in _THEME.colors.items() if key != "text_red"}
    theme = replace(_THEME, colors=colors)
    surface = _drawn(_hud(_flow_at(GameOver()), theme))
    assert _ACCENT in _colors(surface, _tiles(9, 20, 10))


def test_ghost_points_sprite_is_drawn_centred_on_the_eaten_ghost() -> None:
    # The theme's score sprite replaces the font text.
    phase = GhostEatenFreeze((GhostEaten(GhostId.CHASER, 800, PixelPos(60, 100)),))
    x, y, width, height = _THEME.manifest.points["800"]

    surface = _drawn(_hud(_flow_at(phase)))

    left, top = 60 - width // 2, 100 - height // 2
    expected = pygame.Surface((width, height))
    expected.blit(_THEME.sprite_sheet, (0, 0), (x, y, width, height))
    assert pygame.image.tobytes(surface.subsurface((left, top, width, height)), "RGB") == (
        pygame.image.tobytes(expected, "RGB")
    )


def test_ghost_points_fall_back_to_font_text_without_sprites() -> None:
    phase = GhostEatenFreeze((GhostEaten(GhostId.CHASER, 200, PixelPos(60, 100)),))
    bare = replace(_THEME, manifest=replace(_THEME.manifest, points={}))

    surface = _drawn(_hud(_flow_at(phase), bare))

    assert _ACCENT in _colors(surface, _tiles(5, 12, 5))


def test_one_up_label_blinks_with_the_tick() -> None:
    hud = _hud(GameFlow(Maze.classic()))
    label = _tiles(3, 0, 3)

    assert _TEXT in _colors(_drawn(hud), label)
    shown = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    hud.draw(shown, ONE_UP_BLINK_TICKS)
    assert _is_blank(shown, label)
    assert _TEXT in _colors(shown, _tiles(9, 0, 10))  # HIGH SCORE stays
    again = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    hud.draw(again, ONE_UP_BLINK_TICKS * 2)
    assert _TEXT in _colors(again, label)


def test_hud_never_draws_2up_in_any_phase() -> None:
    flow = GameFlow(Maze.classic())
    seen = [flow.phase.kind]  # READY
    flows = [_flow_at(GameOver())]
    for _ in range(READY_NEW_GAME_TICKS + 5):
        flow.tick(Intent())
        seen.append(flow.phase.kind)
    assert GamePhaseKind.PLAYING in seen
    flows.append(flow)
    for shown in flows:
        surface = _drawn(_hud(shown))
        assert _is_blank(surface, _tiles(TWO_UP_COL, 0, 3))
        assert _is_blank(surface, _tiles(TWO_UP_COL, 1, 3))
