"""The settings screen."""

from dataclasses import fields, replace
from pathlib import Path

import pygame
import pytest

from bitsweep.app import App
from bitsweep.config.constants import STARTING_LIVES, TILE_SIZE
from bitsweep.config.settings import DEFAULT_THEME_NAME, MAX_SCALE, Settings, load_settings
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.resources.theme import Theme, ThemeLoader
from bitsweep.scenes.menu_scene import MenuScene
from bitsweep.scenes.play_scene import PlayScene
from bitsweep.scenes.settings_scene import (
    KEY_IN_USE_TEXT,
    KEY_RESERVED_TEXT,
    SLIDER_FIRST_X,
    SLIDER_SPACING,
    VOLUME_STEPS,
    KeyEntry,
    Painter,
    SettingsScene,
    entry_rect,
    slider_mark,
    slider_mark_x,
    slider_volume,
    slider_volume_at,
)
from tests.support.pygame_events import key_down

_THEME = ThemeLoader.load(DEFAULT_THEME_NAME)


class _Recorder:
    """Collects what the scene reports."""

    def __init__(self) -> None:
        self.changes: list[Settings] = []
        self.backs = 0

    def change(self, settings: Settings) -> None:
        self.changes.append(settings)

    def back(self) -> None:
        self.backs += 1


class _Preview:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def play(self, key: str) -> None:
        self.calls.append(("play", key))

    def play_loop(self, key: str) -> None:
        self.calls.append(("loop", key))

    def stop_loop(self) -> None:
        self.calls.append(("stop_loop", None))

    def set_volume(self, volume: float) -> None:
        self.calls.append(("volume", volume))

    def stop_all(self) -> None:
        self.calls.append(("stop_all", None))


def _scene(
    settings: Settings | None = None, theme: Theme = _THEME, preview: _Preview | None = None
) -> tuple[SettingsScene, _Recorder]:
    recorder = _Recorder()
    scene = SettingsScene(
        theme,
        Settings() if settings is None else settings,
        recorder.change,
        recorder.back,
        themes=("original", "mytheme"),
        preview=preview,
    )
    return scene, recorder


def _rebinding(scene: SettingsScene) -> str | None:
    """Read the property through a call so mypy does not keep an earlier narrowing."""
    return scene.rebinding


def _select(scene: SettingsScene, label: str) -> None:
    labels = [entry.label for entry in scene.entries]
    for _ in range(labels.index(label)):
        scene.handle_event(key_down(pygame.K_DOWN))


def test_slider_maths_round_trips_and_clamps() -> None:
    assert [slider_volume(mark) for mark in (0, 5, VOLUME_STEPS)] == [0.0, 0.5, 1.0]
    assert slider_volume(-3) == 0.0
    assert slider_volume(VOLUME_STEPS + 2) == 1.0
    assert slider_volume(3) == 0.3  # no float noise saved to the settings file
    assert slider_mark(0.7) == 7
    assert slider_mark(0.66) == 7
    for mark in range(VOLUME_STEPS + 1):
        assert slider_volume_at(slider_mark_x(mark)) == slider_volume(mark)
    assert slider_volume_at(slider_mark_x(4) + SLIDER_SPACING // 2 - 1) == 0.4
    assert slider_volume_at(0) == 0.0
    assert slider_volume_at(SLIDER_FIRST_X + 50 * SLIDER_SPACING) == 1.0


def test_every_setting_has_a_line() -> None:
    scene, _ = _scene()
    labels = {entry.label for entry in scene.entries}
    assert {"VOLUME", "LIVES", "SCALE", "FULLSCREEN", "THEME"} <= labels
    actions = {entry.action for entry in scene.entries if isinstance(entry, KeyEntry)}
    assert actions == set(Settings().key_bindings)
    assert {"RESET DEFAULTS", "BACK"} <= labels
    # A new Settings field must get a line here (and in this list).
    assert {item.name for item in fields(Settings)} == {
        "scale",
        "fullscreen",
        "volume",
        "theme",
        "key_bindings",
        "starting_lives",
    }


def test_volume_keys_step_and_preview_the_sound() -> None:
    preview = _Preview()
    scene, recorder = _scene(Settings(volume=0.5), preview=preview)
    scene.handle_event(key_down(pygame.K_LEFT))
    scene.handle_event(key_down(pygame.K_LEFT))
    scene.handle_event(key_down(pygame.K_RIGHT))
    assert [change.volume for change in recorder.changes] == [0.4, 0.3, 0.4]
    assert preview.calls[:2] == [("volume", 0.4), ("play", "munch_a")]


def test_volume_stops_at_the_ends() -> None:
    scene, recorder = _scene(Settings(volume=1.0))
    scene.handle_event(key_down(pygame.K_RIGHT))
    assert not recorder.changes


def test_mouse_drag_moves_the_knob() -> None:
    scene, recorder = _scene(Settings(volume=1.0))
    y = entry_rect(0).centery
    scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(slider_mark_x(2), y), button=1)
    )
    scene.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(slider_mark_x(6), y + 40)))
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(0, 0), button=1))
    scene.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(slider_mark_x(9), y)))
    assert [change.volume for change in recorder.changes] == [0.2, 0.6]
    assert scene.selected == 0


def test_lives_selector_runs_from_one_to_five() -> None:
    scene, recorder = _scene()
    _select(scene, "LIVES")
    for _ in range(5):
        scene.handle_event(key_down(pygame.K_RIGHT))
    assert scene.settings.starting_lives == 5
    for _ in range(7):
        scene.handle_event(key_down(pygame.K_LEFT))
    assert scene.settings.starting_lives == 1
    assert [change.starting_lives for change in recorder.changes] == [4, 5, 4, 3, 2, 1]


def test_lives_click_picks_the_icon_slot() -> None:
    scene, _ = _scene()
    rect = entry_rect(1)
    x = 13 * TILE_SIZE + 4 * 16 + 3  # fifth icon slot
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(x, rect.centery), button=1))
    assert scene.settings.starting_lives == 5


def test_choosers_for_scale_fullscreen_and_theme() -> None:
    scene, _ = _scene()
    _select(scene, "SCALE")
    for _ in range(MAX_SCALE + 1):
        scene.handle_event(key_down(pygame.K_RIGHT))
    assert scene.settings.scale == MAX_SCALE
    scene.handle_event(key_down(pygame.K_DOWN))
    scene.handle_event(key_down(pygame.K_RETURN))
    on = scene.settings
    scene.handle_event(key_down(pygame.K_RIGHT))
    assert (on.fullscreen, scene.settings.fullscreen) == (True, False)
    scene.handle_event(key_down(pygame.K_DOWN))
    scene.handle_event(key_down(pygame.K_LEFT))
    assert scene.settings.theme == "mytheme"  # the default "original" steps to the other one


def test_rebinding_sets_the_first_key_and_keeps_the_others() -> None:
    scene, recorder = _scene()
    _select(scene, "KEY UP")
    scene.handle_event(key_down(pygame.K_RETURN))
    assert _rebinding(scene) == "up"
    scene.handle_event(key_down(pygame.K_i))
    assert _rebinding(scene) is None
    assert recorder.changes[-1].key_bindings["up"] == ("i", "w")


def test_rebinding_refuses_a_key_of_another_action() -> None:
    scene, recorder = _scene()
    _select(scene, "KEY UP")
    scene.handle_event(key_down(pygame.K_RETURN))
    scene.handle_event(key_down(pygame.K_a))  # bound to left
    assert _rebinding(scene) == "up"
    assert scene.message == KEY_IN_USE_TEXT.format(action="LEFT")
    assert not recorder.changes
    scene.handle_event(key_down(pygame.K_F1))
    assert scene.message == KEY_RESERVED_TEXT
    scene.handle_event(key_down(pygame.K_ESCAPE))  # cancels, does not leave
    assert (_rebinding(scene), recorder.backs, len(recorder.changes)) == (None, 0, 0)


def test_rebinding_to_an_own_alternate_key_is_allowed() -> None:
    scene, recorder = _scene()
    _select(scene, "KEY UP")
    scene.handle_event(key_down(pygame.K_RETURN))
    scene.handle_event(key_down(pygame.K_w))
    assert recorder.changes[-1].key_bindings["up"] == ("w",)


def test_reset_restores_defaults_and_back_leaves() -> None:
    scene, recorder = _scene(Settings(volume=0.2, starting_lives=5, scale=1))
    _select(scene, "RESET DEFAULTS")
    scene.handle_event(key_down(pygame.K_RETURN))
    assert recorder.changes == [Settings()]
    scene.handle_event(key_down(pygame.K_DOWN))
    scene.handle_event(key_down(pygame.K_SPACE))
    scene.handle_event(key_down(pygame.K_ESCAPE))
    assert recorder.backs == 2


def test_hover_selects_and_click_presses() -> None:
    scene, _ = _scene()
    labels = [entry.label for entry in scene.entries]
    index = labels.index("FULLSCREEN")
    center = entry_rect(index).center
    scene.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=center))
    assert scene.selected == index
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=center, button=1))
    assert scene.settings.fullscreen is True


def _themes() -> list[str]:
    return list(ThemeLoader.available())


@pytest.mark.parametrize("name", _themes())
def test_draws_with_every_available_theme(name: str) -> None:
    theme = ThemeLoader.load(name)
    scene, _ = _scene(Settings(volume=0.5, starting_lives=4), theme=theme)
    surface = VirtualScreen().surface
    scene.draw(surface)
    pellet = theme.colors["pellet"]
    row_y = 5 * TILE_SIZE + TILE_SIZE // 2
    assert surface.get_at((slider_mark_x(0), row_y))[:3] == pellet  # a lit mark
    assert surface.get_at((slider_mark_x(9), row_y))[:3] == theme.colors["wall"]  # dim mark
    scene.handle_event(key_down(pygame.K_DOWN))
    _select(scene, "KEY UP")
    scene.handle_event(key_down(pygame.K_RETURN))
    scene.draw(surface)


@pytest.mark.parametrize("draw", ["centred", "right"])
def test_painter_places_text_by_its_drawn_length(draw: str) -> None:
    # Upper-casing can lengthen text ("ß" becomes "SS"); placement must use the drawn form.
    painter = Painter(_THEME)
    pixels: list[bytes] = []
    for text in ("ß", "SS"):
        surface = VirtualScreen().surface
        surface.fill((0, 0, 0))
        getattr(painter, draw)(surface, text, 3, painter.text_color)
        pixels.append(pygame.image.tobytes(surface, "RGB"))
    assert pixels[0] == pixels[1]


def test_available_themes_include_the_packaged_one() -> None:
    assert DEFAULT_THEME_NAME in ThemeLoader.available()


def test_app_saves_only_changed_fields_and_lives_reach_the_game(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    app = App(settings_path=path, scale=1)  # CLI override: not saved
    theme = app.theme
    assert theme is not None
    app._show_settings(theme)
    scene = app._scenes.active_scene
    assert isinstance(scene, SettingsScene)
    scene.change(replace(scene.settings, starting_lives=5, volume=0.3))
    saved = load_settings(path)
    assert (saved.starting_lives, saved.volume, saved.scale) == (5, 0.3, Settings().scale)
    app._start_game(theme)
    play = app._scenes.active_scene
    assert isinstance(play, PlayScene)
    assert play.flow.world.scores.lives == 5
    assert play.sounds.volume == 0.3


def test_app_default_game_keeps_the_standard_lives(tmp_path: Path) -> None:
    app = App(settings_path=tmp_path / "settings.json")
    assert app.theme is not None
    app._start_game(app.theme)
    play = app._scenes.active_scene
    assert isinstance(play, PlayScene)
    assert play.flow.world.scores.lives == STARTING_LIVES


def test_app_refuses_a_theme_that_cannot_load_and_escape_returns(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    app = App(settings_path=path)
    theme = app.theme
    assert theme is not None
    app._show_settings(theme)
    scene = app._scenes.active_scene
    assert isinstance(scene, SettingsScene)
    scene.change(replace(scene.settings, theme="no-such-theme"))
    assert app.settings.theme == DEFAULT_THEME_NAME
    assert scene.settings.theme == DEFAULT_THEME_NAME
    assert not path.exists()  # nothing changed, nothing saved
    scene.handle_event(key_down(pygame.K_ESCAPE))
    assert isinstance(app._scenes.active_scene, MenuScene)


def test_app_theme_change_rebuilds_the_screen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    app = App(settings_path=path)
    theme = app.theme
    assert theme is not None
    app._show_settings(theme)
    scene = app._scenes.active_scene
    assert isinstance(scene, SettingsScene)
    _select(scene, "THEME")
    other = ThemeLoader.load(DEFAULT_THEME_NAME)
    monkeypatch.setattr(ThemeLoader, "load", staticmethod(lambda name: other))
    scene.change(replace(scene.settings, theme="alt"))
    rebuilt = app._scenes.active_scene
    assert isinstance(rebuilt, SettingsScene)
    assert rebuilt is not scene
    assert rebuilt.selected == scene.selected
    assert (app.theme, app.settings.theme, load_settings(path).theme) == (other, "alt", "alt")
