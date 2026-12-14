import os
import subprocess
import sys
import warnings
from dataclasses import replace
from pathlib import Path

import pygame
import pytest

from pacman.app import App, main
from pacman.config.settings import load_settings


def test_window_quits_on_close(monkeypatch: pytest.MonkeyPatch) -> None:
    def get_events() -> list[pygame.event.Event]:
        window = pygame.display.get_surface()
        assert window is not None
        assert window.get_size() == (672, 864)
        assert window.get_flags() & pygame.RESIZABLE
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.event, "get", get_events)
    App().run()
    assert not pygame.display.get_init()


def test_escape_never_quits_and_leave_game_does(monkeypatch: pytest.MonkeyPatch) -> None:
    key = pygame.event.Event
    batches = [
        [key(pygame.KEYDOWN, key=pygame.K_ESCAPE)],  # menu: nothing
        [key(pygame.KEYDOWN, key=pygame.K_ESCAPE)],
        [key(pygame.KEYDOWN, key=pygame.K_UP)],  # wraps to Leave game
        [key(pygame.KEYDOWN, key=pygame.K_RETURN)],
    ]
    served: list[int] = []

    def get_events() -> list[pygame.event.Event]:
        served.append(1)
        assert batches, "the loop kept running after Leave game"
        return batches.pop(0)

    monkeypatch.setattr(pygame.event, "get", get_events)
    App().run()
    assert len(served) == 4
    assert not pygame.display.get_init()


def test_mouse_click_in_window_presses_button(monkeypatch: pytest.MonkeyPatch) -> None:
    # Scale 3: the Leave button (index 3) spans logical x 48..176, y 200..224.
    batches = [[pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(3 * 100, 3 * 210), button=1)]]

    def get_events() -> list[pygame.event.Event]:
        assert batches
        return batches.pop(0)

    monkeypatch.setattr(pygame.event, "get", get_events)
    App().run()
    assert not batches


def test_cli_caps_startup_scale_at_five(monkeypatch: pytest.MonkeyPatch) -> None:
    set_mode = pygame.display.set_mode

    def record_set_mode(size: tuple[int, int], flags: int) -> pygame.Surface:
        assert size == (1120, 1440)
        window = set_mode(size, flags)
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        return window

    monkeypatch.setattr(pygame.display, "set_mode", record_set_mode)
    assert main(["--scale", "8"]) == 0


def test_cli_captures_seeded_pattern_after_exact_ticks(tmp_path: Path) -> None:
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    console_script = Path(sys.executable).with_name("pacman")
    for command, ticks, marker_x in (
        ([sys.executable, "-m", "pacman"], "0", 217),
        ([str(console_script)], "2", 9),
    ):
        screenshot = tmp_path / f"pattern-{ticks}.png"
        result = subprocess.run(
            [
                *command,
                "--scale",
                "2",
                "--seed",
                "0",
                "--test-pattern",
                "--screenshot",
                str(screenshot),
                "--ticks",
                ticks,
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert screenshot.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        image = pygame.image.load(screenshot)
        assert image.get_size() == (224, 288)
        assert image.get_at((marker_x, 145)) == pygame.Color("#ffad70")


@pytest.mark.filterwarnings("error")
def test_window_fits_whole_scale_after_os_resize(monkeypatch: pytest.MonkeyPatch) -> None:
    set_mode = pygame.display.set_mode
    requested_sizes: list[tuple[int, int]] = []

    def constrained_set_mode(size: tuple[int, int], flags: int) -> pygame.Surface:
        requested_sizes.append(size)
        if size == (896, 1152):
            warnings.warn(
                "Requested window was forcibly resized by the OS.", RuntimeWarning, stacklevel=2
            )
            size = (896, 1128)
        return set_mode(size, flags)

    def get_events() -> list[pygame.event.Event]:
        window = pygame.display.get_surface()
        assert window is not None
        assert window.get_size() == (672, 864)
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.display, "set_mode", constrained_set_mode)
    monkeypatch.setattr(pygame.event, "get", get_events)
    App(scale=4).run()
    assert requested_sizes == [(896, 1152), (672, 864)]


def test_scale_and_fullscreen_changes_reopen_an_open_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    set_mode = pygame.display.set_mode
    requests: list[tuple[tuple[int, int], int]] = []

    def record_set_mode(size: tuple[int, int], flags: int) -> pygame.Surface:
        requests.append((size, flags))
        # The dummy driver gets a plain window instead of the desktop-sized one.
        return set_mode((224, 288) if flags & pygame.FULLSCREEN else size, pygame.RESIZABLE)

    settings_path = tmp_path / "settings.json"
    app = App(scale=3, settings_path=settings_path)
    changes = [
        replace(app.settings, scale=2),
        replace(app.settings, scale=2, fullscreen=True),
        replace(app.settings, scale=2, fullscreen=True, volume=0.25),
    ]

    def get_events() -> list[pygame.event.Event]:
        if changes:
            app.apply_settings(changes.pop(0))
            return []
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.display, "set_mode", record_set_mode)
    monkeypatch.setattr(pygame.event, "get", get_events)
    app.run()
    assert requests == [
        ((672, 864), pygame.RESIZABLE),
        ((448, 576), pygame.RESIZABLE),
        ((0, 0), pygame.FULLSCREEN),
    ]
    saved = load_settings(settings_path)
    assert (saved.scale, saved.fullscreen, saved.volume) == (2, True, 0.25)


def test_scale_change_without_a_window_opens_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    opened: list[tuple[int, int]] = []
    monkeypatch.setattr(pygame.display, "set_mode", lambda size, flags=0: opened.append(size))
    app = App(settings_path=tmp_path / "settings.json")
    app.apply_settings(replace(app.settings, scale=4))
    assert app.settings.scale == 4
    assert not opened


def test_the_window_title_is_the_project_name(monkeypatch: pytest.MonkeyPatch) -> None:
    titles: list[str] = []

    def get_events() -> list[pygame.event.Event]:
        titles.append(pygame.display.get_caption()[0])
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.event, "get", get_events)
    App().run()
    assert titles == ["pacman-replica"]
