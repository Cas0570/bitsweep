"""Inspect a running ``App`` from tests."""

from bitsweep.app import App
from bitsweep.resources.theme import Theme
from bitsweep.scenes.scene import Scene


def active_scene(app: App) -> Scene:
    """Return the app's active scene (a call, so mypy keeps no narrowing between steps)."""
    return app._scenes.active_scene


def app_theme(app: App) -> Theme:
    """Return the app's loaded theme, failing the test when there is none."""
    theme = app.theme
    assert theme is not None
    return theme
