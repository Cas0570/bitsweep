"""Recording games in play and the replay list and playback screens."""

import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pygame
import pytest
from pygame.typing import ColorLike

from bitsweep.app import App
from bitsweep.config.constants import (
    MESSAGE_ROW,
    READY_NEW_GAME_TICKS,
    REPLAY_FORMAT_VERSION,
    RNG_SEED,
    SCREEN_COLS,
    TILE_SIZE,
)
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.direction import Direction
from bitsweep.core.intent import Intent
from bitsweep.data.replay_store import ReplayStore, SavedReplay
from bitsweep.domain.enums import GamePhaseKind
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.maze import Maze
from bitsweep.domain.replay import Recording, world_state_hash
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import ThemeLoader
from bitsweep.scenes.menu_scene import MenuScene
from bitsweep.scenes.play_scene import PlayScene
from bitsweep.scenes.replay_list_scene import (
    EMPTY_TEXT,
    LEGEND_ROW,
    MARK_COL,
    UNVERIFIABLE_LEGEND,
    UNVERIFIABLE_MARK,
    VISIBLE_ENTRIES,
    ReplayListScene,
    entry_columns,
)
from bitsweep.scenes.replay_scene import REPLAY_UNVERIFIABLE_TEXT, ReplayScene
from bitsweep.scenes.title_scene import TitleScene
from tests.audio.test_sound_manager import FakePlayer
from tests.support.app_state import active_scene
from tests.support.intents import NO_INTENT
from tests.support.pygame_events import key_down
from tests.support.replay import replay_recording

_START = datetime(2026, 12, 8, 9, 5)
_FIRST_ENTRY_ROW = 9  # the list's first row; the rows are two tiles apart
_MISMATCH_TEXT = "REPLAY DIFFERS"
_FINISHED_TEXT = "REPLAY FINISHED"


def _blank() -> bytes:
    surface = VirtualScreen().surface
    surface.fill((0, 0, 0))
    return pygame.image.tobytes(surface, "RGB")


def _drawn(scene: ReplayListScene | ReplayScene) -> bytes:
    surface = VirtualScreen().surface
    scene.draw(surface)
    return pygame.image.tobytes(surface, "RGB")


def _saved(count: int, old: frozenset[int] = frozenset()) -> tuple[SavedReplay, ...]:
    """Return ``count`` replays, newest first; those at the ``old`` indexes are version 1."""
    recording = Recording(RNG_SEED, (Intent(direction=Direction.LEFT),))
    return tuple(
        SavedReplay(
            recording,
            _START - timedelta(minutes=n),
            n * 10,
            1,
            "x",
            format_version=1 if n in old else REPLAY_FORMAT_VERSION,
        )
        for n in range(count)
    )


def _font() -> BitmapFont:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    return BitmapFont(theme.font, theme.manifest.font)


def _shows_alone(surface: pygame.Surface, text: str, x: int, row: int, color: ColorLike) -> bool:
    """Return whether exactly ``text`` fills its cells at pixel ``x`` of a tile row, on black."""
    expected = pygame.Surface((BitmapFont.width(text), TILE_SIZE))
    expected.fill((0, 0, 0))
    _font().draw_at(expected, text, 0, 0, color)
    drawn = surface.subsurface((x, row * TILE_SIZE, expected.get_width(), TILE_SIZE))
    return pygame.image.tobytes(drawn, "RGB") == pygame.image.tobytes(expected, "RGB")


def _centered_x(text: str) -> int:
    return (SCREEN_COLS * TILE_SIZE - BitmapFont.width(text)) // 2


def _shows_message(surface: pygame.Surface, text: str, color: ColorLike) -> bool:
    """Return whether ``text`` is the centred message: drawing it again changes no pixel."""
    again = surface.copy()
    _font().draw(again, text, (SCREEN_COLS - len(text)) // 2, MESSAGE_ROW, color)
    return pygame.image.tobytes(again, "RGB") == pygame.image.tobytes(surface, "RGB")


def _played(
    ticks: int,
    seed: int = RNG_SEED,
    lives: int = 3,
    extra_keys: Mapping[int, int] | None = None,
) -> SavedReplay:
    """Play a scripted game through ``PlayScene`` and return what it would save.

    ``extra_keys`` maps a tick to a key pressed just before that tick's update.
    """
    ended: list[SavedReplay] = []
    scores = ScoreKeeper(high_score=777, starting_lives=lives)

    def on_end(recording: Recording, flow: GameFlow) -> None:
        world = flow.world
        ended.append(
            SavedReplay(
                recording,
                _START,
                world.scores.score,
                world.level_number,
                world_state_hash(flow),
                777,
            )
        )

    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME),
        player=FakePlayer(),
        scores=scores,
        on_exit=lambda: None,
        seed=seed,
        on_game_end=on_end,
    )
    keys = (pygame.K_a, pygame.K_w, pygame.K_d, pygame.K_s)
    for tick in range(ticks):
        if tick % 40 == 0:
            scene.handle_event(key_down(keys[(tick // 40) % 4]))
        if extra_keys is not None and tick in extra_keys:
            scene.handle_event(key_down(extra_keys[tick]))
        scene.update()
    scene.handle_event(key_down(pygame.K_ESCAPE))
    scene.update()
    (saved,) = ended
    return saved


# --- recording in PlayScene -------------------------------------------------------------


def test_escape_hands_over_a_recording_that_replays_to_the_same_hash() -> None:
    saved = _played(READY_NEW_GAME_TICKS + 600, seed=5, lives=2)
    assert saved.recording.seed == 5
    assert saved.recording.starting_lives == 2
    assert saved.score > 0
    flow = replay_recording(saved.recording, Maze.classic(), ScoreKeeper(high_score=777))
    assert world_state_hash(flow) == saved.state_hash


def test_invincibility_toggle_is_recorded_and_replays_to_the_same_hash() -> None:
    toggle_tick = READY_NEW_GAME_TICKS + 5
    saved = _played(
        READY_NEW_GAME_TICKS + 3000,
        extra_keys={
            toggle_tick: pygame.K_F2,
            toggle_tick + 1: pygame.K_F1,
            toggle_tick + 2: pygame.K_m,
        },
    )
    intents = saved.recording.intents
    assert intents[toggle_tick].invincible_toggle
    # Presentation-only fields never reach the recording.
    assert not any(i.debug_toggle or i.mute_toggle or i.pause or i.quit for i in intents)
    flow = replay_recording(saved.recording, Maze.classic(), ScoreKeeper(high_score=777))
    assert world_state_hash(flow) == saved.state_hash
    # The toggle changed the game: without it the same directions end elsewhere.
    without_toggle = replace(
        saved.recording, intents=tuple(replace(i, invincible_toggle=False) for i in intents)
    )
    other = replay_recording(without_toggle, Maze.classic(), ScoreKeeper(high_score=777))
    assert world_state_hash(other) != saved.state_hash


def test_untouched_game_is_not_handed_over() -> None:
    ended: list[Recording] = []
    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME),
        player=FakePlayer(),
        on_exit=lambda: None,
        on_game_end=lambda recording, _flow: ended.append(recording),
    )
    for _ in range(100):
        scene.update()
    scene.handle_event(key_down(pygame.K_ESCAPE))
    scene.update()
    assert not ended


def test_game_over_hands_over_the_recording() -> None:
    ended: list[Recording] = []
    exits: list[bool] = []
    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME),
        player=FakePlayer(),
        scores=ScoreKeeper(starting_lives=1),
        on_exit=lambda: exits.append(True),
        on_game_end=lambda recording, _flow: ended.append(recording),
    )
    scene.handle_event(key_down(pygame.K_a))
    for _ in range(30000):  # the player stops at a wall and is caught
        scene.update()
        if exits:
            break
    assert exits
    assert len(ended) == 1
    assert ended[0].starting_lives == 1


def test_paused_ticks_are_not_recorded() -> None:
    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME), player=FakePlayer(), on_exit=lambda: None
    )
    for _ in range(READY_NEW_GAME_TICKS + 5):
        scene.update()
    scene.handle_event(key_down(pygame.K_p))
    before = len(scene.recording.intents)
    for _ in range(20):
        scene.update()
    assert len(scene.recording.intents) == before


# --- ReplayScene ------------------------------------------------------------------------


def test_replay_scene_plays_to_the_end_and_verifies_the_hash() -> None:
    saved = _played(READY_NEW_GAME_TICKS + 300)
    backs: list[bool] = []
    scene = ReplayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME), saved, lambda: backs.append(True), player=FakePlayer()
    )
    scene.update()
    assert scene.flow.world.scores.high_score == 777
    while not scene.is_finished:
        scene.update()
    assert scene.hash_matches is True
    assert scene.flow.world.scores.score == saved.score
    assert _drawn(scene) != _blank()
    scene.handle_event(key_down(pygame.K_RETURN))
    assert backs == [True]


def test_replay_scene_flags_a_hash_mismatch() -> None:
    saved = replace(_played(READY_NEW_GAME_TICKS + 50), state_hash="0" * 64)
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scene = ReplayScene(theme, saved, lambda: None, player=FakePlayer())
    for _ in range(len(saved.recording.intents)):
        scene.update()
    assert scene.hash_matches is False
    surface = VirtualScreen().surface
    scene.draw(surface)
    assert _shows_message(surface, _MISMATCH_TEXT, theme.colors["text_accent"])


def _played_to_game_over() -> SavedReplay:
    """Play with one life until GAME OVER and return what ``PlayScene`` saves then."""
    ended: list[SavedReplay] = []
    exits: list[bool] = []

    def on_end(recording: Recording, flow: GameFlow) -> None:
        world = flow.world
        ended.append(
            SavedReplay(
                recording,
                _START,
                world.scores.score,
                world.level_number,
                world_state_hash(flow),
                777,
            )
        )

    scene = PlayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME),
        player=FakePlayer(),
        scores=ScoreKeeper(high_score=777, starting_lives=1),
        on_exit=lambda: exits.append(True),
        on_game_end=on_end,
    )
    scene.handle_event(key_down(pygame.K_a))
    for _ in range(30000):  # the player stops at a wall and is caught
        scene.update()
        if exits:
            break
    (saved,) = ended
    return saved


@pytest.mark.parametrize(
    ("ending", "phase"),
    [("left during READY!", GamePhaseKind.READY), ("game over", GamePhaseKind.GAME_OVER)],
)
def test_the_end_message_replaces_the_game_message_on_its_row(
    ending: str, phase: GamePhaseKind
) -> None:
    saved = _played(50) if phase is GamePhaseKind.READY else _played_to_game_over()
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scene = ReplayScene(theme, saved, lambda: None, player=FakePlayer())
    while not scene.is_finished:
        scene.update()
    assert scene.flow.phase.kind is phase, ending
    surface = VirtualScreen().surface
    scene.draw(surface)
    x = (SCREEN_COLS - len(_FINISHED_TEXT)) // 2 * TILE_SIZE
    expected = pygame.Surface((BitmapFont.width(_FINISHED_TEXT), TILE_SIZE))
    expected.fill(theme.colors["background"])
    _font().draw_at(expected, _FINISHED_TEXT, 0, 0, theme.colors["text_accent"])
    drawn = surface.subsurface((x, MESSAGE_ROW * TILE_SIZE, expected.get_width(), TILE_SIZE))
    assert pygame.image.tobytes(drawn, "RGB") == pygame.image.tobytes(expected, "RGB")


def test_an_old_replay_plays_to_the_end_and_shows_it_cannot_be_verified() -> None:
    """A version 1 replay is not checked, so it never claims to differ."""
    saved = replace(_played(READY_NEW_GAME_TICKS + 50), state_hash="0" * 64, format_version=1)
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scene = ReplayScene(theme, saved, lambda: None, player=FakePlayer())
    while not scene.is_finished:
        scene.update()
    assert scene.hash_matches is None
    assert scene.flow.world.scores.score == saved.score
    surface = VirtualScreen().surface
    scene.draw(surface)
    accent = theme.colors["text_accent"]
    assert REPLAY_UNVERIFIABLE_TEXT == "CANNOT BE VERIFIED"
    assert _shows_message(surface, REPLAY_UNVERIFIABLE_TEXT, accent)
    assert not _shows_message(surface, _MISMATCH_TEXT, accent)


def test_replay_uses_the_recorded_lives_and_escape_stops_it() -> None:
    recording = Recording(RNG_SEED, (NO_INTENT,) * 10, 5)
    saved = SavedReplay(recording, _START, 0, 1, "x")
    backs: list[bool] = []
    scene = ReplayScene(
        ThemeLoader.load(DEFAULT_THEME_NAME), saved, lambda: backs.append(True), player=FakePlayer()
    )
    assert scene.flow.world.scores.lives == 5
    scene.handle_event(key_down(pygame.K_RETURN))  # only after the end
    assert not backs
    scene.handle_event(key_down(pygame.K_ESCAPE))
    assert backs == [True]


# --- ReplayListScene --------------------------------------------------------------------


def _list(count: int, chosen: list[SavedReplay], backs: list[bool]) -> ReplayListScene:
    return ReplayListScene(
        ThemeLoader.load(DEFAULT_THEME_NAME),
        _saved(count),
        chosen.append,
        lambda: backs.append(True),
    )


def test_empty_list_shows_text_and_escape_goes_back() -> None:
    chosen: list[SavedReplay] = []
    backs: list[bool] = []
    scene = _list(0, chosen, backs)
    assert _drawn(scene) != _blank()
    assert EMPTY_TEXT == "NO REPLAYS YET"
    scene.handle_event(key_down(pygame.K_RETURN))
    scene.handle_event(key_down(pygame.K_DOWN))
    assert not chosen
    scene.handle_event(key_down(pygame.K_ESCAPE))
    assert backs == [True]


def test_keyboard_moves_scrolls_and_chooses() -> None:
    chosen: list[SavedReplay] = []
    scene = _list(VISIBLE_ENTRIES + 5, chosen, [])
    scene.handle_event(key_down(pygame.K_UP))
    assert scene.selected == 0
    for _ in range(VISIBLE_ENTRIES):
        scene.handle_event(key_down(pygame.K_DOWN))
    assert (scene.selected, scene.top) == (VISIBLE_ENTRIES, 1)
    scene.handle_event(key_down(pygame.K_PAGEDOWN))
    assert (scene.selected, scene.top) == (VISIBLE_ENTRIES + 4, 5)
    assert _drawn(scene) != _blank()
    scene.handle_event(key_down(pygame.K_RETURN))
    assert chosen == [scene.replays[VISIBLE_ENTRIES + 4]]


def test_mouse_hover_click_and_wheel() -> None:
    chosen: list[SavedReplay] = []
    scene = _list(VISIBLE_ENTRIES + 3, chosen, [])
    third = ReplayListScene.row_rect(2).center
    scene.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=third))
    assert scene.selected == 2
    scene.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-10))
    assert scene.top == 3
    assert scene.selected == 3  # kept on screen
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=third, button=1))
    assert chosen == [scene.replays[5]]


def test_rows_show_date_time_score_and_level() -> None:
    (replay,) = _saved(1)
    texts = [text for text, _ in entry_columns(replace(replay, score=12340, level=7))]
    assert texts == ["2026-12-08", "09:05", "12340", "7"]


def test_rows_of_old_replays_start_with_the_mark() -> None:
    (replay,) = _saved(1, old=frozenset({0}))
    assert entry_columns(replay)[0] == (UNVERIFIABLE_MARK, MARK_COL)
    assert entry_columns(replay)[1:] == entry_columns(replace(replay, format_version=2))
    assert (UNVERIFIABLE_MARK, UNVERIFIABLE_LEGEND) == ("!", "! CANNOT BE VERIFIED")


def test_the_list_marks_old_replays_and_explains_the_mark() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    scene = ReplayListScene(theme, _saved(3, old=frozenset({1})), lambda _: None, lambda: None)
    surface = VirtualScreen().surface
    scene.draw(surface)
    text, frame = theme.colors["text"], theme.colors["wall"]
    mark_x = MARK_COL * TILE_SIZE
    second_row = _FIRST_ENTRY_ROW + 2
    assert _shows_alone(surface, UNVERIFIABLE_MARK, mark_x, second_row, text)
    assert _shows_alone(surface, " ", mark_x, second_row + 2, text)  # the third is not old
    legend_x = _centered_x(UNVERIFIABLE_LEGEND)
    assert _shows_alone(surface, UNVERIFIABLE_LEGEND, legend_x, LEGEND_ROW, frame)


def test_the_legend_shows_only_while_an_old_replay_is_on_screen() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    last = VISIBLE_ENTRIES
    replays = _saved(VISIBLE_ENTRIES + 1, old=frozenset({last}))
    scene = ReplayListScene(theme, replays, lambda _: None, lambda: None)
    legend_x = _centered_x(UNVERIFIABLE_LEGEND)
    blank = " " * len(UNVERIFIABLE_LEGEND)
    surface = VirtualScreen().surface
    scene.draw(surface)
    assert _shows_alone(surface, blank, legend_x, LEGEND_ROW, theme.colors["wall"])
    scene.handle_event(key_down(pygame.K_PAGEDOWN))  # scrolls the old replay into view
    scene.draw(surface)
    assert _shows_alone(surface, UNVERIFIABLE_LEGEND, legend_x, LEGEND_ROW, theme.colors["wall"])


# --- App wiring -------------------------------------------------------------------------


def test_app_saves_games_and_plays_them_from_the_replay_screen(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path)
    app = App(replay_store=store)
    scenes = app._scenes
    theme = app.theme
    assert theme is not None
    app._start_game(theme)
    play = active_scene(app)
    assert isinstance(play, PlayScene)
    scenes.handle_event(key_down(pygame.K_a))
    for _ in range(READY_NEW_GAME_TICKS + 200):
        scenes.update()
    high_before = app._scores.high_score
    scenes.handle_event(key_down(pygame.K_ESCAPE))
    scenes.update()
    assert isinstance(active_scene(app), TitleScene)
    (saved,) = store.list_all()
    assert saved.score == play.world.scores.score

    app.show_menu(theme)
    for _ in range(2):
        scenes.handle_event(key_down(pygame.K_DOWN))
    scenes.handle_event(key_down(pygame.K_RETURN))
    assert isinstance(active_scene(app), ReplayListScene)
    scenes.handle_event(key_down(pygame.K_RETURN))
    replay = active_scene(app)
    assert isinstance(replay, ReplayScene)
    while not replay.is_finished:
        scenes.update()
    assert replay.hash_matches is True
    assert app._scores.high_score == high_before
    assert len(store.list_all()) == 1  # a replay is not recorded again
    scenes.handle_event(key_down(pygame.K_ESCAPE))
    assert isinstance(active_scene(app), ReplayListScene)
    scenes.handle_event(key_down(pygame.K_ESCAPE))
    assert isinstance(active_scene(app), MenuScene)


def test_replay_ignores_the_current_starting_lives_setting(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path)
    store.save(_saved(1)[0])
    app = App(replay_store=store)
    app.apply_settings(replace(app.settings, starting_lives=5))
    theme = app.theme
    assert theme is not None
    app._show_replay_list(theme)
    app._scenes.handle_event(key_down(pygame.K_RETURN))
    replay = app._scenes.active_scene
    assert isinstance(replay, ReplayScene)
    assert replay.flow.world.scores.lives == 3


def test_app_lists_an_old_replay_and_plays_it_without_verifying(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path)
    old = replace(_played(READY_NEW_GAME_TICKS + 30), state_hash="0" * 64, format_version=1)
    store.save(old)
    assert json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))["version"] == 1
    app = App(replay_store=store)
    theme = app.theme
    assert theme is not None
    app._show_replay_list(theme)
    listed = active_scene(app)
    assert isinstance(listed, ReplayListScene)
    assert [replay.verifiable for replay in listed.replays] == [False]
    app._scenes.handle_event(key_down(pygame.K_RETURN))
    replay = active_scene(app)
    assert isinstance(replay, ReplayScene)
    while not replay.is_finished:
        app._scenes.update()
    assert replay.hash_matches is None
