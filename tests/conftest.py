"""Shared pytest configuration.

Forces SDL to use dummy video/audio drivers so tests that touch pygame run
headless (CI or a terminal without a display) without opening a window or a sound device.

Tests do not depend on the theme the package ships: the session builds a synthetic
theme in a temporary folder, under the default theme name, and points ``ThemeLoader``
at it. Tests never see the package's themes or the user's own unless they ask for
them, and the user theme folder always points into the test's temporary folder.
"""

import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest

from bitsweep.config import settings

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

SYNTHETIC_ROOT = Path(tempfile.mkdtemp(prefix="bitsweep-test-themes-"))


def pytest_configure(config: pytest.Config) -> None:
    """Build the synthetic theme before collection (some modules load it at import)."""
    # Imported here so pygame loads after the SDL environment above is set.
    from bitsweep.config.settings import DEFAULT_THEME_NAME  # noqa: PLC0415
    from bitsweep.resources.theme import ThemeLoader  # noqa: PLC0415
    from tests.support.synthetic_theme import build_synthetic_theme  # noqa: PLC0415

    build_synthetic_theme(SYNTHETIC_ROOT / DEFAULT_THEME_NAME)
    ThemeLoader.use_root(SYNTHETIC_ROOT)


def pytest_unconfigure(config: pytest.Config) -> None:
    """Remove the synthetic theme folder after the session."""
    from bitsweep.resources.theme import ThemeLoader  # noqa: PLC0415

    ThemeLoader.use_root(None)
    shutil.rmtree(SYNTHETIC_ROOT, ignore_errors=True)


@pytest.fixture
def themes_root() -> Iterator[Callable[[Traversable | None], None]]:
    """Let a test read themes from another folder; the synthetic root comes back after it."""
    from bitsweep.resources.theme import ThemeLoader  # noqa: PLC0415

    yield ThemeLoader.use_root
    ThemeLoader.use_root(SYNTHETIC_ROOT)


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests away from the real ~/.bitsweep settings, replays, high score and themes."""
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path / "default-data")
    monkeypatch.setattr(settings, "SETTINGS_PATH", tmp_path / "default-settings.json")
    monkeypatch.setattr(settings, "REPLAY_DIR", tmp_path / "default-replays")
    monkeypatch.setattr(settings, "HIGH_SCORE_PATH", tmp_path / "default-high_score.dat")
    monkeypatch.setattr(settings, "USER_THEMES_DIR", tmp_path / "default-themes")


@pytest.fixture(autouse=True)
def _pygame_video() -> None:
    """Start pygame's video subsystem, as the running game always has it before input is read.

    Key-name lookups (``pygame.key.key_code``) need it, and ``App.run`` shuts it down when a
    test's app exits, so it is restarted per test when needed.
    """
    # Imported here, like the hooks above, so pygame loads after the SDL environment is set.
    import pygame  # noqa: PLC0415

    if not pygame.display.get_init():
        pygame.display.init()
