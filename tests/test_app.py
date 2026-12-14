import os
import shutil
import subprocess
import sys
import warnings
from dataclasses import replace
from pathlib import Path

import pygame
import pytest

from bitsweep.app import App, main
from bitsweep.config.constants import TICKS_PER_SECOND
from bitsweep.config.settings import DEFAULT_THEME_NAME, load_settings
from bitsweep.resources.theme import Theme
from bitsweep.scenes.menu_scene import MenuScene
from bitsweep.scenes.scene import Scene
from tests.conftest import SYNTHETIC_ROOT
from tests.support.app_state import active_scene, app_theme
from tests.support.local_themes import UseRoot

# What pygame raises when the display cannot do vsync. The fake displays below refuse vsync, so
# the app opens each window again without it, as it does on such a display.
_NO_VSYNC = "could not enable vsync"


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

    def record_set_mode(size: tuple[int, int], flags: int, vsync: int = 0) -> pygame.Surface:
        if vsync:
            raise pygame.error(_NO_VSYNC)
        assert size == (1120, 1440)
        window = set_mode(size, flags)
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        return window

    monkeypatch.setattr(pygame.display, "set_mode", record_set_mode)
    assert main(["--scale", "8"]) == 0


def test_cli_captures_seeded_pattern_after_exact_ticks(tmp_path: Path) -> None:
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    console_script = Path(sys.executable).with_name("bitsweep")
    for command, ticks, marker_x in (
        ([sys.executable, "-m", "bitsweep"], "0", 217),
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

    def constrained_set_mode(size: tuple[int, int], flags: int, vsync: int = 0) -> pygame.Surface:
        if vsync:
            raise pygame.error(_NO_VSYNC)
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

    def record_set_mode(size: tuple[int, int], flags: int, vsync: int = 0) -> pygame.Surface:
        if vsync:
            raise pygame.error(_NO_VSYNC)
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
    monkeypatch.setattr(
        pygame.display, "set_mode", lambda size, flags=0, vsync=0: opened.append(size)
    )
    app = App(settings_path=tmp_path / "settings.json")
    app.apply_settings(replace(app.settings, scale=4))
    assert app.settings.scale == 4
    assert not opened


def _frame_caps(monkeypatch: pytest.MonkeyPatch, *, supports_vsync: bool) -> list[int]:
    """Run the app for two frames; return the rates the loop capped its frames at."""
    caps: list[int] = []
    batches: list[list[pygame.event.Event]] = [[], [], [pygame.event.Event(pygame.QUIT)]]
    set_mode = pygame.display.set_mode

    class Clock:
        def tick(self, framerate: float = 0, /) -> int:
            caps.append(int(framerate))
            return 0

    def display(size: tuple[int, int], flags: int = 0, vsync: int = 0) -> pygame.Surface:
        if vsync and not supports_vsync:
            raise pygame.error(_NO_VSYNC)
        return set_mode(size, flags)  # the headless display itself never waits

    monkeypatch.setattr(pygame.time, "Clock", Clock)
    monkeypatch.setattr(pygame.display, "set_mode", display)
    monkeypatch.setattr(pygame.display, "is_vsync", lambda: supports_vsync)
    monkeypatch.setattr(pygame.event, "get", lambda: batches.pop(0))
    App().run()
    return caps


def test_vsync_paces_the_frames_where_the_display_supports_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _frame_caps(monkeypatch, supports_vsync=True) == []


def test_without_vsync_the_loop_caps_its_frame_rate_at_the_tick_rate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _frame_caps(monkeypatch, supports_vsync=False) == [TICKS_PER_SECOND] * 2


def _in_window_format(theme: Theme, window: pygame.Surface) -> bool:
    """Return whether every picture of ``theme`` has the window's pixel format, with alpha."""
    pictures = (theme.sprite_sheet, theme.font, theme.maze_image)
    return all(
        picture is not None
        and picture.get_masks()[:3] == window.get_masks()[:3]
        and bool(picture.get_flags() & pygame.SRCALPHA)
        for picture in pictures
    )


def test_run_draws_with_the_theme_converted_to_the_window_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = App()
    loaded = app_theme(app)
    first_screen = active_scene(app)
    seen: list[tuple[bool, Scene]] = []

    def get_events() -> list[pygame.event.Event]:
        window = pygame.display.get_surface()
        assert window is not None
        seen.append((_in_window_format(app_theme(app), window), active_scene(app)))
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.event, "get", get_events)
    app.run()
    [(converted, screen)] = seen
    assert converted
    assert app_theme(app) is not loaded
    # The first screen is built again with the converted pictures.
    assert isinstance(screen, MenuScene)
    assert screen is not first_screen


def test_the_converted_theme_stays_in_use_when_the_window_reopens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = App()
    seen: list[tuple[Theme, bool]] = []
    f11 = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11)
    batches = [[f11], [], [f11], [pygame.event.Event(pygame.QUIT)]]  # fullscreen and back

    def get_events() -> list[pygame.event.Event]:
        window = pygame.display.get_surface()
        assert window is not None
        seen.append((app_theme(app), _in_window_format(app_theme(app), window)))
        return batches.pop(0)

    monkeypatch.setattr(pygame.event, "get", get_events)
    app.run()
    assert len(seen) == 4
    assert len({id(theme) for theme, _ in seen}) == 1
    assert all(converted for _, converted in seen)


def test_a_theme_picked_while_the_window_is_open_is_converted_too(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, themes_root: UseRoot
) -> None:
    for name in (DEFAULT_THEME_NAME, "other"):
        shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, tmp_path / "themes" / name)
    themes_root(tmp_path / "themes")
    app = App(settings_path=tmp_path / "settings.json")
    checks: list[bool] = []

    def get_events() -> list[pygame.event.Event]:
        window = pygame.display.get_surface()
        assert window is not None
        if not checks:
            playing = app_theme(app)
            app.apply_settings(replace(app.settings, theme="other"))
            checks.append(app.settings.theme == "other" and app_theme(app) is not playing)
            checks.append(_in_window_format(app_theme(app), window))
            return []
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.event, "get", get_events)
    app.run()
    assert checks == [True, True]


def test_the_window_title_is_the_project_name(monkeypatch: pytest.MonkeyPatch) -> None:
    titles: list[str] = []

    def get_events() -> list[pygame.event.Event]:
        titles.append(pygame.display.get_caption()[0])
        return [pygame.event.Event(pygame.QUIT)]

    monkeypatch.setattr(pygame.event, "get", get_events)
    App().run()
    assert titles == ["bitsweep"]
