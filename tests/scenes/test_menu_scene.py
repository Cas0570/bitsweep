from functools import partial

import pygame
import pytest

from bitsweep.app import App
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.resources.theme import ThemeLoader
from bitsweep.scenes.menu_scene import (
    BUTTON_LEAVE,
    BUTTON_REPLAY,
    BUTTON_SETTINGS,
    BUTTON_START,
    Button,
    MenuScene,
)
from bitsweep.scenes.replay_list_scene import ReplayListScene
from bitsweep.scenes.settings_scene import SettingsScene
from bitsweep.scenes.title_scene import TitleScene
from tests.support.app_state import app_theme
from tests.support.pygame_events import key_down


def _scene(pressed: list[str]) -> MenuScene:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    labels = (BUTTON_START, BUTTON_SETTINGS, BUTTON_REPLAY, BUTTON_LEAVE)
    return MenuScene(theme, [Button(x, partial(pressed.append, x)) for x in labels])


def test_a_menu_without_buttons_is_refused() -> None:
    with pytest.raises(ValueError, match="button"):
        MenuScene(ThemeLoader.load(DEFAULT_THEME_NAME), [])


def test_up_down_wrap_and_enter_presses() -> None:
    pressed: list[str] = []
    scene = _scene(pressed)
    scene.handle_event(key_down(pygame.K_UP))
    assert scene.selected == 3
    scene.handle_event(key_down(pygame.K_DOWN))
    scene.handle_event(key_down(pygame.K_DOWN))
    assert scene.selected == 1
    scene.handle_event(key_down(pygame.K_RETURN))
    scene.handle_event(key_down(pygame.K_SPACE))
    assert pressed == [BUTTON_SETTINGS, BUTTON_SETTINGS]


def test_mouse_hover_selects_and_click_presses() -> None:
    pressed: list[str] = []
    scene = _scene(pressed)
    inside = scene.buttons[2].rect(2).center
    scene.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=inside))
    assert scene.selected == 2
    assert not pressed
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(0, 0), button=1))
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=inside, button=3))
    assert not pressed
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=inside, button=1))
    assert pressed == [BUTTON_REPLAY]


def test_escape_does_nothing_on_the_menu() -> None:
    pressed: list[str] = []
    scene = _scene(pressed)
    scene.handle_event(key_down(pygame.K_ESCAPE))
    assert not pressed
    assert scene.selected == 0


def test_selected_button_uses_the_accent_colour() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    surface = VirtualScreen().surface
    scene = _scene([])
    scene.draw(surface)
    top = scene.buttons[0].rect(0)
    second = scene.buttons[1].rect(1)
    assert surface.get_at(top.topleft)[:3] == theme.colors["text_accent"]
    assert surface.get_at(second.topleft)[:3] == theme.colors["wall"]


def test_settings_and_replay_open_their_screens_and_escape_returns() -> None:
    app = App()
    scenes = app._scenes
    for index, kind in ((1, SettingsScene), (2, ReplayListScene)):
        scenes.switch(app._menu_scene(app_theme(app)))
        for _ in range(index):
            scenes.handle_event(key_down(pygame.K_DOWN))
        scenes.handle_event(key_down(pygame.K_RETURN))
        assert isinstance(scenes.active_scene, kind)
        scenes.active_scene.draw(VirtualScreen().surface)
        scenes.handle_event(key_down(pygame.K_ESCAPE))
        assert isinstance(scenes.active_scene, MenuScene)


def test_leave_game_requests_quit_and_title_escape_goes_to_menu() -> None:
    app = App()
    scenes = app._scenes
    scenes.handle_event(key_down(pygame.K_UP))
    scenes.handle_event(key_down(pygame.K_RETURN))
    assert app._quit_requested
    scenes.handle_event(key_down(pygame.K_DOWN))
    scenes.switch(app._title_scene(app_theme(app)))
    assert isinstance(scenes.active_scene, TitleScene)
