"""The app in a browser page: the page owns the window, so the game leaves it alone."""

import asyncio
from dataclasses import replace

import pygame
import pytest

from bitsweep.app import App
from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH
from bitsweep.config.settings import BROWSER_SCALE, load_settings
from bitsweep.controls.keyboard import FULLSCREEN_KEY
from bitsweep.scenes.menu_scene import (
    BUTTON_LEAVE,
    BUTTON_REPLAY,
    BUTTON_SETTINGS,
    BUTTON_START,
    MenuScene,
)
from bitsweep.scenes.settings_scene import SettingsScene
from tests.support.app_state import active_scene

_BROWSER_SIZE = (SCREEN_WIDTH * BROWSER_SCALE, SCREEN_HEIGHT * BROWSER_SCALE)


def _run(app: App, batches: list[list[pygame.event.Event]], monkeypatch: pytest.MonkeyPatch) -> int:
    """Run ``app`` in browser mode over the event batches; return the frames handed back."""
    handed_back: list[int] = []

    async def next_frame() -> None:
        handed_back.append(1)

    monkeypatch.setattr(pygame.event, "get", lambda: batches.pop(0))
    asyncio.run(app.run_in_browser(next_frame=next_frame))
    return len(handed_back)


def test_the_menu_has_no_leave_button_in_a_browser() -> None:
    menu = active_scene(App(browser=True))
    assert isinstance(menu, MenuScene)
    assert [button.label for button in menu.buttons] == [
        BUTTON_START,
        BUTTON_SETTINGS,
        BUTTON_REPLAY,
    ]
    desktop = active_scene(App())
    assert isinstance(desktop, MenuScene)
    assert desktop.buttons[-1].label == BUTTON_LEAVE


def test_the_settings_offer_no_scale_or_fullscreen_in_a_browser() -> None:
    app = App(browser=True)
    menu = active_scene(app)
    assert isinstance(menu, MenuScene)
    menu.buttons[1].on_press()
    settings = active_scene(app)
    assert isinstance(settings, SettingsScene)
    labels = [entry.label for entry in settings.entries]
    assert "SCALE" not in labels
    assert "FULLSCREEN" not in labels
    assert "THEME" in labels


def test_the_browser_loop_hands_control_back_after_every_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sizes: list[tuple[int, int]] = []
    after: list[int] = []
    batches: list[list[pygame.event.Event]] = [[], [], [pygame.event.Event(pygame.QUIT)]]

    def get_events() -> list[pygame.event.Event]:
        window = pygame.display.get_surface()
        assert window is not None
        sizes.append(window.get_size())
        assert not window.get_flags() & pygame.RESIZABLE
        return batches.pop(0)

    async def next_frame() -> None:
        after.append(-1)

    monkeypatch.setattr(pygame.event, "get", get_events)
    asyncio.run(App(browser=True).run_in_browser(lambda: after.append(1), next_frame))
    # Two frames are shown; the third ends at the quit event before it is drawn.
    assert after == [1, -1, 1, -1]
    assert sizes == [_BROWSER_SIZE] * 3
    assert not pygame.display.get_init()


def test_the_browser_loop_never_waits_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    class Clock:
        def tick(self, framerate: float = 0, /) -> int:
            raise AssertionError("the page paces the frames, not the game")

    monkeypatch.setattr(pygame.time, "Clock", Clock)
    batches: list[list[pygame.event.Event]] = [[], [], [pygame.event.Event(pygame.QUIT)]]
    assert _run(App(browser=True), batches, monkeypatch) == 2


def test_f11_does_nothing_in_a_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    app = App(browser=True)
    batches = [
        [pygame.event.Event(pygame.KEYDOWN, key=FULLSCREEN_KEY)],
        [pygame.event.Event(pygame.QUIT)],
    ]
    _run(app, batches, monkeypatch)
    assert not app.settings.fullscreen
    assert not load_settings().fullscreen


def test_scale_and_fullscreen_changes_keep_the_browser_canvas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = App(browser=True)
    sizes: list[tuple[int, int]] = []

    def get_events() -> list[pygame.event.Event]:
        if not sizes:
            app.apply_settings(replace(app.settings, scale=5, fullscreen=True))
        window = pygame.display.get_surface()
        assert window is not None
        sizes.append(window.get_size())
        return [pygame.event.Event(pygame.QUIT)] if len(sizes) > 1 else []

    monkeypatch.setattr(pygame.event, "get", get_events)
    asyncio.run(app.run_in_browser(next_frame=lambda: asyncio.sleep(0)))
    assert sizes == [_BROWSER_SIZE, _BROWSER_SIZE]
