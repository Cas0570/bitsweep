from __future__ import annotations

from collections.abc import Callable

import pygame

from pacman.config.constants import SCREEN_COLS, TILE_SIZE
from pacman.rendering.text import BitmapFont
from pacman.resources.theme import Theme
from pacman.scenes.scene import Scene

COMING_SOON_TEXT = "COMING SOON"
BACK_HINT = "ESC BACK"
_TITLE_ROW = 14
_TEXT_ROW = 17
_HINT_ROW = 30


class ComingSoonScene(Scene):
    """Interim screen behind a menu button whose real screen does not exist yet.

    Escape returns to the menu. The App replaces it with the real screen through its screen
    factories.
    """

    def __init__(self, theme: Theme, title: str, on_back: Callable[[], None]) -> None:
        """Build the scene with the button's ``title`` and the Escape callback."""
        self._title = title
        self._on_back = on_back
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._text_color = theme.colors["text"]
        self._accent_color = theme.colors["text_accent"]

    def handle_event(self, event: pygame.event.Event) -> None:
        """Go back on Escape."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self._on_back()

    def update(self) -> None:
        """Nothing advances on this screen."""

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the title, the notice and the hint."""
        surface.fill((0, 0, 0))
        for text, row, color in (
            (self._title, _TITLE_ROW, self._accent_color),
            (COMING_SOON_TEXT, _TEXT_ROW, self._text_color),
            (BACK_HINT, _HINT_ROW, self._text_color),
        ):
            x = (SCREEN_COLS * TILE_SIZE - BitmapFont.width(text)) // 2
            self._font.draw_at(surface, text, x, row * TILE_SIZE, color)
