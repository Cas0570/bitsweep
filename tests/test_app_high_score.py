"""App wiring of the persistent high score."""

from dataclasses import replace
from pathlib import Path

import pygame
import pytest

from pacman.app import App, MenuScreen
from pacman.config.constants import READY_NEW_GAME_TICKS
from pacman.data.high_score_store import HighScoreStore
from pacman.data.replay_store import ReplayStore
from pacman.domain.scoring import ScoreKeeper
from pacman.rendering.screen import VirtualScreen
from pacman.resources.theme import Theme
from pacman.scenes.play_scene import PlayScene
from pacman.scenes.replay_scene import ReplayScene
from pacman.scenes.scene import Scene
from pacman.scenes.title_scene import TitleScene


class SpyStore(HighScoreStore):
    """A real store that counts loads and saves."""

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.loads = 0
        self.saved: list[int] = []

    def load(self) -> int:
        self.loads += 1
        return super().load()

    def save(self, score: int) -> bool:
        self.saved.append(score)
        return super().save(score)


def _key(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _active(app: App) -> Scene:
    return app._scenes.active_scene


def _theme(app: App) -> Theme:
    theme = app.theme
    assert theme is not None
    return theme


def _play_and_escape(app: App) -> PlayScene:
    app._start_game(_theme(app))
    play = _active(app)
    assert isinstance(play, PlayScene)
    app._scenes.handle_event(_key(pygame.K_a))
    for _ in range(READY_NEW_GAME_TICKS + 200):
        app._scenes.update()
    assert play.world.scores.score > 0
    app._scenes.handle_event(_key(pygame.K_ESCAPE))
    app._scenes.update()
    assert isinstance(_active(app), TitleScene)
    return play


def _title_pixels(theme: Theme, scores: ScoreKeeper) -> bytes:
    surface = VirtualScreen().surface
    TitleScene(theme, scores, lambda: None).draw(surface)
    return pygame.image.tobytes(surface, "RGB")


def test_stored_high_score_seeds_the_keeper_and_shows_on_the_title(tmp_path: Path) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    store.save(1230)
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    assert store.loads == 1
    assert app._scores.high_score == 1230
    theme = _theme(app)
    shown = _title_pixels(theme, app._scores)
    assert shown == _title_pixels(theme, ScoreKeeper(high_score=1230))
    assert shown != _title_pixels(theme, ScoreKeeper())


def test_escape_saves_a_beaten_high_score(tmp_path: Path) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    assert app._scores.high_score == 0
    play = _play_and_escape(app)
    assert store.saved == [play.world.scores.score]
    assert HighScoreStore(store.path).load() == play.world.scores.score
    # Leaving again without beating it writes nothing.
    _play_and_escape(app)
    assert len(store.saved) == 1


def test_no_save_when_the_high_score_is_not_beaten(tmp_path: Path) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    store.save(1_000_000)
    before = store.path.read_bytes()
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    _play_and_escape(app)
    assert store.saved == [1_000_000]  # only the setup save
    assert store.path.read_bytes() == before


def test_game_over_saves_a_beaten_high_score(tmp_path: Path) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    app.apply_settings(replace(app.settings, starting_lives=1))
    app._start_game(_theme(app))
    play = _active(app)
    assert isinstance(play, PlayScene)
    app._scenes.handle_event(_key(pygame.K_a))
    for _ in range(30000):  # the player runs left until it is caught
        app._scenes.update()
        if isinstance(_active(app), TitleScene):
            break
    assert isinstance(_active(app), TitleScene)
    assert play.world.scores.score > 0
    assert store.saved == [play.world.scores.score]
    assert HighScoreStore(store.path).load() == app._scores.high_score


def test_replay_neither_reads_nor_writes_the_stored_high_score(tmp_path: Path) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    replays = ReplayStore(tmp_path / "replays")
    app = App(high_score_store=store, replay_store=replays)
    play = _play_and_escape(app)
    after_game = store.path.read_bytes()
    assert (store.loads, len(store.saved)) == (1, 1)

    theme = _theme(app)
    app._open(MenuScreen.REPLAY, theme)
    app._scenes.handle_event(_key(pygame.K_RETURN))
    replay = _active(app)
    assert isinstance(replay, ReplayScene)
    while not replay.is_finished:
        app._scenes.update()
    assert replay.flow.world.scores.high_score == play.world.scores.score  # recorded start 0
    app._scenes.handle_event(_key(pygame.K_ESCAPE))
    assert (store.loads, len(store.saved)) == (1, 1)
    assert store.path.read_bytes() == after_game


def test_hand_edited_settings_and_replays_do_not_touch_the_high_score(tmp_path: Path) -> None:
    """The settings and replay files are separate files the store never reads."""
    store = HighScoreStore(tmp_path / "high_score.dat")
    store.save(1230)
    settings_path = tmp_path / "settings.json"
    settings_path.write_text('{"high_score": 999999, "starting_lives": 5}', encoding="utf-8")
    replays = tmp_path / "replays"
    replays.mkdir()
    (replays / "x.json").write_text('{"start_high_score": 999999}', encoding="utf-8")
    app = App(
        settings_path=settings_path,
        high_score_store=store,
        replay_store=ReplayStore(replays),
    )
    assert app._scores.high_score == 1230


def _run_with(
    monkeypatch: pytest.MonkeyPatch, app: App, *batches: list[pygame.event.Event]
) -> None:
    queue = list(batches)
    monkeypatch.setattr(pygame.event, "get", lambda: queue.pop(0))
    app.run()
    assert not queue


def _quit() -> list[pygame.event.Event]:
    return [pygame.event.Event(pygame.QUIT)]


def _play_some(app: App) -> PlayScene:
    app._start_game(_theme(app))
    play = _active(app)
    assert isinstance(play, PlayScene)
    app._scenes.handle_event(_key(pygame.K_a))
    for _ in range(READY_NEW_GAME_TICKS + 200):
        app._scenes.update()
    assert play.world.scores.score > 0
    return play


def test_window_close_mid_game_saves_a_beaten_high_score(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    play = _play_some(app)
    _run_with(monkeypatch, app, _quit())
    assert store.saved == [play.world.scores.score]
    assert HighScoreStore(store.path).load() == play.world.scores.score


def test_window_close_writes_nothing_when_not_beaten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    store.save(1_000_000)
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    _play_some(app)
    _run_with(monkeypatch, app, _quit())
    assert store.saved == [1_000_000]  # only the setup save


def test_window_close_on_the_menu_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    _run_with(monkeypatch, app, _quit())
    assert store.saved == []


def test_leave_game_after_a_game_saves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    play = _play_and_escape(app)
    store.saved.clear()
    store.path.unlink()  # as if the earlier write had failed
    app._stored_high_score = 0
    app.show_menu(_theme(app))
    leave = [
        [_key(pygame.K_UP)],
        [_key(pygame.K_RETURN)],
    ]
    _run_with(monkeypatch, app, *leave)
    assert store.saved == [play.world.scores.score]


def test_window_close_during_a_replay_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SpyStore(tmp_path / "high_score.dat")
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    _play_and_escape(app)
    app._open(MenuScreen.REPLAY, _theme(app))
    app._scenes.handle_event(_key(pygame.K_RETURN))
    assert isinstance(_active(app), ReplayScene)
    for _ in range(300):
        app._scenes.update()
    saves = list(store.saved)
    _run_with(monkeypatch, app, _quit())
    assert store.saved == saves


def test_a_failed_write_on_close_is_logged_and_does_not_block_the_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "blocked"
    blocker.write_text("x", encoding="utf-8")
    store = SpyStore(blocker / "high_score.dat")  # the parent is a file: every write fails
    app = App(high_score_store=store, replay_store=ReplayStore(tmp_path / "replays"))
    _play_some(app)
    _run_with(monkeypatch, app, _quit())
    assert len(store.saved) == 1
    assert not pygame.display.get_init()
