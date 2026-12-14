from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

import pygame

from bitsweep.config.constants import SCREEN_COLS, TILE_SIZE
from bitsweep.config.settings import WINDOW_TITLE
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme
from bitsweep.scenes.scene import Scene

CONFIRM_KEYS: Final = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
BUTTON_START: Final = "START"
BUTTON_SETTINGS: Final = "SETTINGS"
BUTTON_REPLAY: Final = "REPLAY"
BUTTON_LEAVE: Final = "LEAVE GAME"
_MENU_TITLE: Final = WINDOW_TITLE.upper()  # the project's name, in the font's capitals
_MENU_CREDIT: Final = "MADE BY CAS DOORN"  # the theme font has capitals only
# Layout in tiles of the 28 x 36 tile logical screen, so it scales with the window.
_MENU_TITLE_ROW: Final = 6
_MENU_CREDIT_ROW: Final = 9
_BUTTON_FIRST_ROW: Final = 14  # top row of the first button box
_BUTTON_ROW_STEP: Final = 4  # tiles from one box top to the next (three tall plus a gap)
_BUTTON_HEIGHT_TILES: Final = 3
_BUTTON_WIDTH_TILES: Final = 16
_BUTTON_COL: Final = (SCREEN_COLS - _BUTTON_WIDTH_TILES) // 2
_BORDER: Final = 1


@dataclass(frozen=True)
class Button:
    """A labelled menu entry; ``on_press`` runs when it is chosen."""

    label: str
    on_press: Callable[[], None]

    def rect(self, index: int) -> pygame.Rect:
        """Return the pixel rectangle of the button at ``index`` on the logical screen."""
        return pygame.Rect(
            _BUTTON_COL * TILE_SIZE,
            (_BUTTON_FIRST_ROW + index * _BUTTON_ROW_STEP) * TILE_SIZE,
            _BUTTON_WIDTH_TILES * TILE_SIZE,
            _BUTTON_HEIGHT_TILES * TILE_SIZE,
        )


class MenuScene(Scene):
    """The pre-start screen: title, credit and a column of buttons.

    Up/Down move the highlight, Enter or Space presses it. The mouse (positions in
    logical screen pixels) highlights on hover and presses on a left click. Escape does
    nothing here: only a button ends the program.
    """

    def __init__(self, theme: Theme, buttons: Sequence[Button]) -> None:
        """Build the scene.

        Args:
            theme: The loaded theme (font and colours only).
            buttons: The buttons from top to bottom; at least one.

        Raises:
            ValueError: If ``buttons`` is empty.
        """
        if not buttons:
            raise ValueError("a menu needs at least one button")
        self._buttons = tuple(buttons)
        self._selected = 0
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._text_color = theme.colors["text"]
        self._accent_color = theme.colors["text_accent"]
        self._frame_color = theme.colors["wall"]

    @property
    def selected(self) -> int:
        """Return the index of the highlighted button."""
        return self._selected

    @property
    def buttons(self) -> tuple[Button, ...]:
        """Return the buttons from top to bottom."""
        return self._buttons

    def button_at(self, pos: tuple[int, int]) -> int | None:
        """Return the index of the button under a logical pixel position, if any."""
        for index, button in enumerate(self._buttons):
            if button.rect(index).collidepoint(pos):
                return index
        return None

    def handle_event(self, event: pygame.event.Event) -> None:
        """Move the highlight with Up/Down or the mouse; press with Enter, Space or a click."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_UP:
                self._selected = (self._selected - 1) % len(self._buttons)
            elif event.key == pygame.K_DOWN:
                self._selected = (self._selected + 1) % len(self._buttons)
            elif event.key in CONFIRM_KEYS:
                self._buttons[self._selected].on_press()
        elif event.type == pygame.MOUSEMOTION:
            hovered = self.button_at(event.pos)
            if hovered is not None:
                self._selected = hovered
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = self.button_at(event.pos)
            if hit is not None:
                self._selected = hit
                self._buttons[hit].on_press()

    def update(self) -> None:
        """Nothing advances on this screen."""

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the title, the credit and the buttons."""
        surface.fill((0, 0, 0))
        self._centered(surface, _MENU_TITLE, _MENU_TITLE_ROW, self._accent_color)
        self._centered(surface, _MENU_CREDIT, _MENU_CREDIT_ROW, self._text_color)
        for index, button in enumerate(self._buttons):
            chosen = index == self._selected
            box = button.rect(index)
            color = self._accent_color if chosen else self._text_color
            pygame.draw.rect(
                surface, self._accent_color if chosen else self._frame_color, box, _BORDER
            )
            width = BitmapFont.width(button.label)
            x = box.x + (box.width - width) // 2
            self._font.draw_at(surface, button.label, x, box.y + TILE_SIZE, color)

    def _centered(
        self,
        surface: pygame.Surface,
        text: str,
        row: int,
        color: pygame.Color | tuple[int, int, int],
    ) -> None:
        x = (SCREEN_COLS * TILE_SIZE - BitmapFont.width(text)) // 2
        self._font.draw_at(surface, text, x, row * TILE_SIZE, color)
