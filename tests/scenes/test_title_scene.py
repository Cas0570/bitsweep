import json
from dataclasses import replace

import pygame
import pytest

from bitsweep.app import App
from bitsweep.config.constants import (
    DOT_POINTS,
    ENERGIZER_POINTS,
    ONE_UP_BLINK_TICKS,
    READY_NEW_GAME_TICKS,
)
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.maze import Maze
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.rendering.hud_view import (
    LABEL_ROW,
    TWO_UP_COL,
    VALUE_ROW,
    HudView,
)
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.manifest import (
    AttractGhost,
    AttractLine,
    AttractManifest,
    ThemeError,
    ThemeManifest,
)
from bitsweep.resources.theme import Theme, ThemeLoader
from bitsweep.scenes.menu_scene import MenuScene
from bitsweep.scenes.play_scene import PlayScene
from bitsweep.scenes.scene_manager import SceneManager
from bitsweep.scenes.title_scene import (
    ATTRACT_GHOST_STEP_TICKS,
    ATTRACT_HEADER_TICKS,
    ATTRACT_NAME_DELAY_TICKS,
    TitleScene,
    TitleStage,
    attract_dash_count,
    attract_space_count,
)
from tests.audio.test_sound_manager import FakePlayer
from tests.support.app_state import app_theme
from tests.support.pygame_events import key_down


def test_enter_starts_a_game_and_other_keys_do_not() -> None:
    started: list[bool] = []
    scene = TitleScene(
        ThemeLoader.load(DEFAULT_THEME_NAME), ScoreKeeper(), lambda: started.append(True)
    )
    scene.handle_event(key_down(pygame.K_SPACE))
    assert not started
    scene.handle_event(key_down(pygame.K_RETURN))
    assert started


def test_title_draws_text() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    surface = VirtualScreen().surface
    TitleScene(theme, ScoreKeeper(), lambda: None).draw(surface)  # the packaged theme has attract

    colors = {surface.get_at((x, y))[:3] for x in range(0, 224) for y in range(0, 288)}
    assert theme.colors["text"] in colors


def test_app_starts_on_menu_and_start_leads_to_title_then_game() -> None:
    app = App()
    scenes = app._scenes
    assert isinstance(scenes.active_scene, MenuScene)
    scenes.handle_event(key_down(pygame.K_RETURN))  # Start is selected first
    assert isinstance(scenes.active_scene, TitleScene)
    scenes.handle_event(key_down(pygame.K_RETURN))
    assert isinstance(scenes.active_scene, PlayScene)


def test_app_title_enter_plays() -> None:
    app = App()
    app._show_title(app_theme(app))
    title = app._scenes.active_scene
    assert isinstance(title, TitleScene)
    app._scenes.handle_event(key_down(pygame.K_RETURN))
    assert isinstance(app._scenes.active_scene, PlayScene)


def test_escape_flow_game_to_title_to_menu_then_nothing() -> None:
    app = App()
    scenes = app._scenes
    scenes.handle_event(key_down(pygame.K_RETURN))  # menu -> title
    scenes.handle_event(key_down(pygame.K_RETURN))  # title -> game
    assert isinstance(scenes.active_scene, PlayScene)
    scenes.handle_event(key_down(pygame.K_ESCAPE))
    scenes.update()
    assert isinstance(scenes.active_scene, TitleScene)
    scenes.handle_event(key_down(pygame.K_ESCAPE))
    assert isinstance(scenes.active_scene, MenuScene)
    scenes.handle_event(key_down(pygame.K_ESCAPE))
    assert isinstance(scenes.active_scene, MenuScene)
    assert not app._quit_requested


def test_game_over_calls_on_exit_and_title_shows_high_score() -> None:
    exits: list[bool] = []
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scores = ScoreKeeper(high_score=1230)
    scene = PlayScene(theme, player=FakePlayer(), scores=scores, on_exit=lambda: exits.append(True))
    for _ in range(30000):  # an idle player is caught until the lives run out
        scene.update()
        if exits:
            break
    assert exits
    assert scores.high_score == 1230

    surface = VirtualScreen().surface
    TitleScene(theme, scores, lambda: None).draw(surface)
    blank = VirtualScreen().surface
    blank.fill((0, 0, 0))
    assert pygame.image.tobytes(surface, "RGB") != pygame.image.tobytes(blank, "RGB")


def test_p_pauses_and_resumes_everything() -> None:
    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME), player=FakePlayer(), on_exit=lambda: None
    )
    for _ in range(READY_NEW_GAME_TICKS + 5):
        scene.update()
    scene.handle_event(key_down(pygame.K_p))
    scene.update()
    assert scene.is_paused
    snapshot = (scene.world.player.position, scene.flow.phase)
    for _ in range(30):
        scene.update()
    assert (scene.world.player.position, scene.flow.phase) == snapshot

    surface = VirtualScreen().surface
    scene.draw(surface)
    scene.handle_event(key_down(pygame.K_p))
    scene.update()
    assert not scene.is_paused


def test_p_is_ignored_during_ready() -> None:
    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME), player=FakePlayer(), on_exit=lambda: None
    )
    scene.update()
    scene.handle_event(key_down(pygame.K_p))
    scene.update()
    assert not scene.is_paused


def test_pause_stops_the_loop_sound() -> None:
    player = FakePlayer()
    scene = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), player=player, on_exit=lambda: None)
    for _ in range(READY_NEW_GAME_TICKS + 2):
        scene.update()
    player.calls.clear()
    scene.handle_event(key_down(pygame.K_p))
    scene.update()
    assert ("stop", "") in player.calls
    assert not player.loops()


def test_switching_away_from_play_stops_all_sounds() -> None:
    player = FakePlayer()
    play = PlayScene(ThemeLoader.load(DEFAULT_THEME_NAME), player=player, on_exit=lambda: None)
    scenes = SceneManager(play)
    scenes.switch(TitleScene(ThemeLoader.load(DEFAULT_THEME_NAME), ScoreKeeper(), lambda: None))
    assert ("stop_all", "") in player.calls


def _attract_theme() -> Theme:
    base = ThemeLoader.load(DEFAULT_THEME_NAME)
    manifest = replace(
        base.manifest,
        attract=AttractManifest(
            "HELLO MAN",
            (
                AttractGhost(
                    "ghost.chaser.move.right", "#123456", (AttractLine("AAA", "BBB"),) * 2
                ),
                AttractGhost("ghost.shy.move.right", "#654321", (AttractLine("CCC", "DDD"),) * 2),
            ),
        ),
    )
    return replace(base, manifest=manifest)


def _drawn(scene: TitleScene, tick: int) -> pygame.Surface:
    for _ in range(tick):
        scene.update()
    surface = VirtualScreen().surface
    scene.draw(surface)
    return surface


def _to_stage(scene: TitleScene, stage: TitleStage, limit: int = 20000) -> int:
    """Update until ``scene.stage`` is ``stage`` and return the ticks it took."""
    for ticks in range(limit):
        if scene.stage is stage:
            return ticks
        scene.update()
    raise AssertionError(f"never reached {stage}")


def _at_stage(scene: TitleScene, stage: TitleStage) -> pygame.Surface:
    _to_stage(scene, stage)
    surface = VirtualScreen().surface
    scene.draw(surface)
    return surface


def _has(surface: pygame.Surface, color: tuple[int, int, int]) -> bool:
    return any(surface.get_at((x, y))[:3] == color for x in range(224) for y in range(288))


def test_attract_sequence_reveals_ghosts_in_order_then_prompt() -> None:
    theme = _attract_theme()
    first, second = (0x12, 0x34, 0x56), (0x65, 0x43, 0x21)

    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    surface = _drawn(scene, ATTRACT_HEADER_TICKS + ATTRACT_NAME_DELAY_TICKS - 1)
    assert not _has(surface, first)  # sprite only, name not yet drawn

    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    surface = _drawn(scene, ATTRACT_HEADER_TICKS + ATTRACT_NAME_DELAY_TICKS)
    assert _has(surface, first)
    assert not _has(surface, second)

    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    surface = _drawn(
        scene, ATTRACT_HEADER_TICKS + ATTRACT_GHOST_STEP_TICKS + ATTRACT_NAME_DELAY_TICKS
    )
    assert _has(surface, second)

    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    prompt_row = [(x, y) for x in range(224) for y in range(30 * 8, 31 * 8)]
    while scene.stage is not TitleStage.PROMPT:
        before = _drawn(scene, 0)
        assert all(before.get_at(p)[:3] == (0, 0, 0) for p in prompt_row)
        scene.update()
    after = _drawn(scene, 0)
    assert any(after.get_at(p)[:3] != (0, 0, 0) for p in prompt_row)


def test_enter_starts_the_game_at_every_stage_including_both_chases() -> None:
    for stage in TitleStage:
        for key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            calls = [0]

            def on_start(count: list[int] = calls) -> None:
                count[0] += 1

            scene = TitleScene(_attract_theme(), ScoreKeeper(), on_start)
            _to_stage(scene, stage)
            scene.handle_event(key_down(key))
            assert calls[0] == 1, (stage, key)


def test_enter_works_at_once_without_an_introduction() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    plain = replace(theme, manifest=replace(theme.manifest, attract=None))
    started: list[bool] = []
    TitleScene(plain, ScoreKeeper(), lambda: started.append(True)).handle_event(
        key_down(pygame.K_RETURN)
    )
    assert started


def test_theme_without_attract_keeps_plain_title_and_prompt() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    plain = replace(theme, manifest=replace(theme.manifest, attract=None))
    scene = TitleScene(plain, ScoreKeeper(), lambda: None)
    assert scene.stage is TitleStage.PROMPT
    surface = _drawn(scene, 0)
    assert _has(surface, plain.colors["text_accent"])


def test_two_up_label_is_drawn_on_the_title_only() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    surface = _drawn(TitleScene(theme, ScoreKeeper(), lambda: None), 0)
    two_up = [
        surface.get_at((x, y))[:3]
        for x in range(TWO_UP_COL * 8, (TWO_UP_COL + 3) * 8)
        for y in range(LABEL_ROW * 8, (LABEL_ROW + 1) * 8)
    ]
    assert theme.colors["text"] in two_up
    assert LABEL_ROW == 0  # the HUD's own top row
    assert theme.colors["text"] not in _hud_row()


def test_manifest_rejects_unknown_attract_animation_or_font_characters() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    folder = ThemeLoader.root().joinpath(DEFAULT_THEME_NAME)
    data = json.loads(folder.joinpath("manifest.json").read_text(encoding="utf-8"))
    data["attract"] = {
        "header": "h~",
        "ghosts": [{"animation": "nope", "color": "red", "lines": [["A"]]}],
    }
    with pytest.raises(ThemeError) as caught:
        ThemeManifest.from_dict(data, folder)
    assert len(caught.value.problems) >= 3
    assert theme.manifest.attract is not None


def _hud_row() -> list[tuple[int, ...]]:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    flow = GameFlow(Maze.classic())
    surface = VirtualScreen().surface
    HudView(flow, theme, BitmapFont(theme.font, theme.manifest.font)).draw(surface, 0)
    return [
        surface.get_at((x, y))[:3]
        for x in range(TWO_UP_COL * 8, (TWO_UP_COL + 3) * 8)
        for y in range(8)
    ]


_FIRST_ROW = 7  # first ghost row (header on row 5)
_HEADER = "CHARACTER / NICKNAME"
_HEADER_COL = TWO_UP_COL + 2 - _HEADER.rindex("A")  # the A of NICKNAME under the P of 2UP
_HEADER_M_COL = _HEADER_COL + _HEADER.rindex("M")  # the M of NICKNAME
_HEADER_H_COL = _HEADER_COL + _HEADER.index("H")  # every name starts under the H


def test_header_a_is_under_the_p_of_2up_and_its_m_is_in_column_25() -> None:
    assert (_HEADER_COL, _HEADER_M_COL) == (7, 25)
    assert _HEADER.rindex("A") + _HEADER_COL == TWO_UP_COL + "2UP".index("P")
    theme = _attract_theme()
    surface = _drawn(TitleScene(theme, ScoreKeeper(), lambda: None), 0)
    font = BitmapFont(theme.font, theme.manifest.font)
    text = theme.colors["text"]

    def tile(col: int, row: int) -> list[tuple[int, ...]]:
        return [surface.get_at((col * 8 + x, row * 8 + y))[:3] for y in range(8) for x in range(8)]

    def expected(char: str) -> list[tuple[int, ...]]:
        cell = pygame.Surface((8, 8))
        font.draw(cell, char, 0, 0, text)
        return [cell.get_at((x, y))[:3] for y in range(8) for x in range(8)]

    a_col = _HEADER_COL + _HEADER.rindex("A")
    assert tile(a_col, 5) == expected("A")
    assert tile(a_col, LABEL_ROW) == expected("P")  # 2UP's P, same column, HUD row
    surface = _drawn(TitleScene(_attract_theme(), ScoreKeeper(), lambda: None), 0)
    text = _attract_theme().colors["text"]

    def ink_rows(color: tuple[int, int, int]) -> set[int]:
        return {
            y // 8
            for x in range(224)
            for y in range(32, 120)
            if surface.get_at((x, y))[:3] == color
        }

    assert 5 in ink_rows(text)
    assert 4 not in ink_rows(text)


@pytest.mark.parametrize(
    ("name", "nickname", "dashes"),
    [("AAA", "BBB", 10), ("AAAAAA", "BBBBBB", 4), ("AAAAAAAA", "BBBBBBBB", 1), ("A", "B", 14)],
)
def test_dash_count_depends_on_the_text_lengths(name: str, nickname: str, dashes: int) -> None:
    assert attract_dash_count(name, nickname, _HEADER) == dashes


def test_a_line_too_long_keeps_one_dash() -> None:
    assert attract_dash_count("AAAAAAAAAA", "BBBBBBBBBB", _HEADER) == 1


def test_closing_quotes_line_up_under_the_header_m() -> None:
    base = ThemeLoader.load(DEFAULT_THEME_NAME)
    colors = ["#112233", "#223344", "#334455", "#445566"]
    names = [("AA", "BBBBBB"), ("CCCCCCC", "DD"), ("EEEEE", "FFFFF"), ("G", "HHHHHHHHH")]
    ghosts = tuple(
        AttractGhost(f"ghost.{g}.move.right", color, (AttractLine(*pair),))
        for g, color, pair in zip(
            ("chaser", "ambusher", "flanker", "shy"), colors, names, strict=True
        )
    )
    theme = replace(base, manifest=replace(base.manifest, attract=AttractManifest(_HEADER, ghosts)))
    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    surface = _at_stage(scene, TitleStage.PROMPT)
    quote = BitmapFont(theme.font, theme.manifest.font)
    cell = pygame.Surface((8, 8), pygame.SRCALPHA)
    quote.draw(cell, '"', 0, 0, (255, 255, 255))
    for index, color in enumerate(colors):
        rgb = (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
        row = _FIRST_ROW + index * 3
        columns = [
            col
            for col in range(28)
            if any(
                surface.get_at((col * 8 + x, row * 8 + y))[:3] == rgb
                for x in range(8)
                for y in range(8)
            )
        ]
        assert max(columns) == _HEADER_M_COL


def _two_language_scene() -> tuple[TitleScene, Theme, list[tuple[str, str]], list[str]]:
    base = ThemeLoader.load(DEFAULT_THEME_NAME)
    colors = ["#112233", "#223344", "#334455", "#445566"]
    names = [("AA", "BBBBBB"), ("CCCCCCC", "DD"), ("EEEEE", "FFFFF"), ("G", "HHHHHHHHH")]
    english = [("JJJJJJJ", "KLLL"), ("M", "NOO"), ("PPPPPP", "QRR"), ("S", "TUU")]
    ghosts = tuple(
        AttractGhost(f"ghost.{g}.move.right", color, (AttractLine(*a), AttractLine(*b)))
        for g, color, a, b in zip(
            ("chaser", "ambusher", "flanker", "shy"), colors, names, english, strict=True
        )
    )
    theme = replace(base, manifest=replace(base.manifest, attract=AttractManifest(_HEADER, ghosts)))
    return TitleScene(theme, ScoreKeeper(), lambda: None), theme, english, colors


def test_english_rows_have_a_leading_dash_spaces_and_the_nickname_under_the_header_n() -> None:
    scene, theme, english, colors = _two_language_scene()
    surface = _at_stage(scene, TitleStage.PROMPT)
    font = BitmapFont(theme.font, theme.manifest.font)
    n_col = _HEADER_COL + _HEADER.rindex(" ") + 1

    def glyph(char: str, rgb: tuple[int, int, int]) -> list[tuple[int, ...]]:
        cell = pygame.Surface((8, 8))
        font.draw(cell, char, 0, 0, rgb)
        return [cell.get_at((x, y))[:3] for x in range(8) for y in range(8)]

    for index, (color, (name, nickname)) in enumerate(zip(colors, english, strict=True)):
        rgb = (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
        row = _FIRST_ROW + index * 3
        assert _ink(surface, _HEADER_COL, row) == glyph("-", rgb)  # the dash under the C
        assert _ink(surface, _HEADER_H_COL, row) == glyph(name[0], rgb)  # the name under the H
        assert _ink(surface, n_col - 1, row) == glyph('"', rgb)
        assert _ink(surface, n_col, row) == glyph(nickname[0], rgb)
        assert attract_space_count(name, _HEADER) >= 1
        dashed = [
            col
            for col in range(28)
            if _ink(surface, col, row) == glyph("-", rgb) and col > _HEADER_COL
        ]
        assert dashed == []  # no dashes after an English name


def test_original_rows_start_under_the_h_without_dash_and_keep_the_quote_under_the_m() -> None:
    scene, theme, _english, colors = _two_language_scene()
    surface = _drawn(scene, ATTRACT_HEADER_TICKS + 3 * ATTRACT_GHOST_STEP_TICKS + 90)
    # all four first-language lines are shown and the second language has not started
    font = BitmapFont(theme.font, theme.manifest.font)
    for index, color in enumerate(colors[:3]):
        rgb = (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
        row = _FIRST_ROW + index * 3
        cell = pygame.Surface((8, 8))
        font.draw(cell, '"', 0, 0, rgb)
        quote = [cell.get_at((x, y))[:3] for x in range(8) for y in range(8)]
        assert _ink(surface, _HEADER_M_COL, row) == quote
        cell.fill((0, 0, 0))
        font.draw(cell, "-", 0, 0, rgb)
        dash = [cell.get_at((x, y))[:3] for x in range(8) for y in range(8)]
        assert _ink(surface, _HEADER_COL, row) != dash  # nothing under the C
        assert _ink(surface, _HEADER_H_COL, row) != dash


def test_legend_is_centred_horizontally_and_vertically_on_the_pellet_row() -> None:
    theme = _attract_theme()
    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    surface = _at_stage(scene, TitleStage.LEGEND_FIRST)
    for first, last in ((23, 24), (25, 26)):
        xs = [
            x
            for x in range(224)
            for y in range(first * 8, last * 8)
            if surface.get_at((x, y))[:3] != (0, 0, 0)
        ]
        assert abs((min(xs) + max(xs) + 1) - 224) <= 2  # block centre within 1 px of 112
        ys = [
            y
            for x in range(224)
            for y in range(first * 8, last * 8)
            if surface.get_at((x, y))[:3] != (0, 0, 0)
        ]
        assert min(ys) >= first * 8


def _ink(surface: pygame.Surface, col: int, row: int, width: int = 1) -> list[tuple[int, ...]]:
    return [
        surface.get_at((col * 8 + x, row * 8 + y))[:3] for x in range(width * 8) for y in range(8)
    ]


def test_title_shows_00_under_1up_and_nothing_under_the_zero_high_score() -> None:
    theme = _attract_theme()
    text = theme.colors["text"]
    surface = _drawn(TitleScene(theme, ScoreKeeper(), lambda: None), 0)
    assert text in _ink(surface, 5, VALUE_ROW, 2)  # "00" right-aligned to column 7
    assert text not in _ink(surface, 10, VALUE_ROW, 7)  # no high score number

    scored = ScoreKeeper(high_score=1230)
    surface = _drawn(TitleScene(theme, scored, lambda: None), 0)
    assert text in _ink(surface, 10, VALUE_ROW, 7)


def test_title_1up_never_blinks() -> None:
    """The title keeps 1UP visible even on the ticks where the in-game HUD blinks it off."""
    theme = _attract_theme()
    text = theme.colors["text"]
    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    for tick in range(ONE_UP_BLINK_TICKS * 4):
        surface = VirtualScreen().surface
        scene.draw(surface)
        assert text in _ink(surface, 3, LABEL_ROW, 3), tick
        scene.update()


def test_legend_appears_at_its_tick_with_theme_pellets_and_scoring_points() -> None:
    theme = _attract_theme()
    sprites = theme.manifest.pellet_sprites
    assert sprites.dot is not None and sprites.energizer is not None
    text = theme.colors["text"]
    scene = TitleScene(theme, ScoreKeeper(), lambda: None)
    assert scene.names_first_ticks > ATTRACT_HEADER_TICKS

    before = _drawn(scene, scene.names_first_ticks - 1)
    assert not _has_rows(before, 23, 26)
    after = _drawn(scene, 1)
    assert scene.stage is TitleStage.LEGEND_FIRST
    assert _has_rows(after, 23, 26)

    assert theme.manifest.attract is not None
    expected = VirtualScreen().surface
    expected.fill((0, 0, 0))
    font = BitmapFont(theme.font, theme.manifest.font)
    for row, points in ((23, DOT_POINTS), (25, ENERGIZER_POINTS)):
        font.draw(expected, str(points), 12, row, text)
        font.draw(expected, "PTS", 15, row, text)
    dot = theme.sprite_sheet.subsurface(sprites.dot.rect)
    expected.blit(dot, (10 * 8 + sprites.dot.offset[0], 23 * 8 + sprites.dot.offset[1]))
    energizer = theme.sprite_sheet.subsurface(sprites.energizer.rect)
    expected.blit(
        energizer,
        (10 * 8 + sprites.energizer.offset[0], 25 * 8 + sprites.energizer.offset[1]),
    )
    region = (0, 23 * 8, 224, 3 * 8)
    assert pygame.image.tobytes(after.subsurface(region), "RGB") == pygame.image.tobytes(
        expected.subsurface(region), "RGB"
    )


def _has_rows(surface: pygame.Surface, first: int, last: int) -> bool:
    return any(
        surface.get_at((x, y))[:3] != (0, 0, 0)
        for x in range(224)
        for y in range(first * 8, last * 8)
    )


def test_enter_starts_at_the_prompt() -> None:
    started: list[bool] = []
    scene = TitleScene(_attract_theme(), ScoreKeeper(), lambda: started.append(True))
    _to_stage(scene, TitleStage.PROMPT)
    scene.handle_event(key_down(pygame.K_RETURN))
    assert started


def test_plain_title_has_no_legend() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    plain = replace(theme, manifest=replace(theme.manifest, attract=None))
    surface = _drawn(TitleScene(plain, ScoreKeeper(), lambda: None), 500)
    assert not _has_rows(surface, 24, 27)


def test_ghost_sprites_sit_two_tiles_left_of_the_dash_column_and_rows_start_at_seven() -> None:
    scene, _theme, _english, _colors = _two_language_scene()
    surface = _drawn(scene, ATTRACT_HEADER_TICKS)

    def inked(col: int, row: int, width: int) -> bool:
        return any(c != (0, 0, 0) for c in _ink(surface, col, row, width))

    sprite_col = _HEADER_COL - 3  # columns 4 and 5; column 6 stays empty before the dash
    assert inked(sprite_col, _FIRST_ROW + 1, 2)
    assert not inked(sprite_col - 1, _FIRST_ROW + 1, 1)
    assert not inked(_HEADER_COL - 1, _FIRST_ROW + 1, 1)


def test_title_header_rows_equal_the_hud_rows() -> None:
    theme = _attract_theme()
    flow = GameFlow(Maze.classic(), scores=ScoreKeeper(high_score=1230))
    hud = VirtualScreen().surface
    HudView(flow, theme, BitmapFont(theme.font, theme.manifest.font)).draw(hud, 0)
    title = _drawn(TitleScene(theme, ScoreKeeper(high_score=1230), lambda: None), 0)
    for col, width in ((3, 3), (9, 10), (5, 2), (13, 4)):
        for row in (LABEL_ROW, VALUE_ROW):
            assert _ink_all(title, col, row, width) == _ink_all(hud, col, row, width)
    assert _ink_all(title, 0, 2, 28) == [(0, 0, 0)] * (28 * 8 * 8)  # row 2 is blank


def _ink_all(surface: pygame.Surface, col: int, row: int, width: int) -> list[tuple[int, ...]]:
    return [
        surface.get_at((col * 8 + x, row * 8 + y))[:3] for x in range(width * 8) for y in range(8)
    ]


def _blank_rows(surface: pygame.Surface, y0: int, y1: int) -> bool:
    return not any(
        surface.get_at((x, y))[:3] != (0, 0, 0) for x in range(224) for y in range(y0, y1)
    )


def test_chase_row_sits_between_the_ghost_list_and_the_legend_and_clear_of_both() -> None:
    scene = TitleScene(_attract_theme(), ScoreKeeper(), lambda: None)
    _to_stage(scene, TitleStage.CHASE_FIRST)
    seen = False
    for _ in range(900):
        scene.update()
        surface = VirtualScreen().surface
        scene.draw(surface)
        seen = seen or _has_rows(surface, 19, 22)
        assert _blank_rows(surface, 141, 156)  # below the last list sprite (ends at pixel 140)
        assert _blank_rows(surface, 173, 184)  # above the legend (row 23 = pixel 184)
        assert _blank_rows(surface, 26 * 8, 30 * 8)  # the old chase rows are empty
    assert seen


def test_timeline_order_names_legend_chase_names_legend_chase_prompt() -> None:
    scene, _theme, _english, _colors = _two_language_scene()
    order: list[TitleStage] = []
    legend: dict[TitleStage, bool] = {}
    while scene.stage is not TitleStage.PROMPT:
        if not order or order[-1] is not scene.stage:
            order.append(scene.stage)
        legend[scene.stage] = scene.legend_visible
        scene.update()
    assert order == [
        TitleStage.NAMES_FIRST,
        TitleStage.LEGEND_FIRST,
        TitleStage.CHASE_FIRST,
        TitleStage.NAMES_SECOND,
        TitleStage.LEGEND_SECOND,
        TitleStage.CHASE_SECOND,
    ]
    assert [legend[stage] for stage in order] == [False, True, True, False, True, True]
    assert scene.legend_visible  # and it stays for the prompt


def test_names_switch_to_english_only_after_the_first_chase() -> None:
    scene, theme, english, colors = _two_language_scene()
    rgb = (int(colors[0][1:3], 16), int(colors[0][3:5], 16), int(colors[0][5:7], 16))
    font = BitmapFont(theme.font, theme.manifest.font)
    cell = pygame.Surface((8, 8))
    font.draw(cell, "-", 0, 0, rgb)
    dash = [cell.get_at((x, y))[:3] for x in range(8) for y in range(8)]

    # first language, every row complete, while the chase runs: no dash under the C
    during = _at_stage(scene, TitleStage.CHASE_FIRST)
    assert _ink(during, _HEADER_COL, _FIRST_ROW) != dash
    assert _has(during, rgb)
    scene.update()
    # the first tick of the English stage: only row 0 switched (dash under the C)
    _to_stage(scene, TitleStage.NAMES_SECOND)

    def letter_of(index: int) -> list[tuple[int, ...]]:
        color = colors[index]
        row_rgb = (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
        cell.fill((0, 0, 0))
        font.draw(cell, english[index][0], 0, 0, row_rgb)
        return [cell.get_at((x, y))[:3] for x in range(8) for y in range(8)]

    for shown in range(4):  # rows switch one by one, in order, at their own ticks
        while scene.stage is TitleStage.NAMES_SECOND and scene._stage_tick < shown * 90:
            scene.update()
        frame = VirtualScreen().surface
        scene.draw(frame)
        for index in range(4):
            under_h = _ink(frame, _HEADER_H_COL, _FIRST_ROW + index * 3)
            assert (under_h == letter_of(index)) == (index <= shown)
        assert (_ink(frame, _HEADER_COL, _FIRST_ROW) == dash) is True
        assert not _has_rows(frame, 23, 26)  # legend hidden until the last row switched
    before = VirtualScreen().surface
    scene.draw(before)
    _to_stage(scene, TitleStage.LEGEND_SECOND)
    again = VirtualScreen().surface
    scene.draw(again)
    assert _has_rows(again, 23, 26)  # and back after the short delay


def test_the_second_chase_restarts_from_its_initial_state_and_the_prompt_follows_it() -> None:
    scene = TitleScene(_attract_theme(), ScoreKeeper(), lambda: None)
    chase = scene._chase
    assert chase is not None
    _to_stage(scene, TitleStage.NAMES_SECOND)
    assert (chase.finished, chase.eaten_count) == (True, 4)
    _to_stage(scene, TitleStage.CHASE_SECOND)
    assert (chase.finished, chase.energizer_eaten, chase.eaten_count) == (False, False, 0)
    assert chase.player_x > 224  # off the right edge again
    prompt_row = (30 * 8, 31 * 8)
    while scene.stage is TitleStage.CHASE_SECOND:
        surface = VirtualScreen().surface
        scene.draw(surface)
        assert _blank_rows(surface, *prompt_row)
        scene.update()
    assert scene.stage is TitleStage.PROMPT
    assert (chase.finished, scene.stage) == (True, TitleStage.PROMPT)


def test_nothing_animates_after_the_prompt_appears() -> None:
    scene = TitleScene(_attract_theme(), ScoreKeeper(), lambda: None)
    _to_stage(scene, TitleStage.PROMPT)
    first = VirtualScreen().surface
    scene.draw(first)
    for _ in range(3000):
        scene.update()
    assert scene.stage is TitleStage.PROMPT
    later = VirtualScreen().surface
    scene.draw(later)
    assert _blank_rows(later, 19 * 8, 23 * 8)  # no chase row ink; the prompt may blink


def test_no_chase_without_attract() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    plain = replace(theme, manifest=replace(theme.manifest, attract=None))
    surface = _drawn(TitleScene(plain, ScoreKeeper(), lambda: None), 400)
    assert not _has_rows(surface, 19, 23)
