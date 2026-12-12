"""The list of saved replays behind the menu's Replay button."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pygame

from pacman.config.constants import SCREEN_COLS, TILE_SIZE
from pacman.data.replay_store import SavedReplay
from pacman.rendering.text import BitmapFont
from pacman.resources.theme import Theme
from pacman.scenes.menu_scene import CONFIRM_KEYS
from pacman.scenes.scene import Scene

REPLAY_LIST_TITLE = "REPLAYS"
EMPTY_TEXT = "NO REPLAYS YET"
LIST_HINT = "ENTER PLAY  ESC BACK"
COLUMN_HEADER = "DATE       TIME   SCORE LV"
MORE_TEXT = "- MORE -"
# Layout in tiles of the 28 x 36 tile logical screen.
TITLE_ROW = 3
HEADER_ROW = 5
FIRST_ENTRY_ROW = 9
ENTRY_ROW_STEP = 2
VISIBLE_ENTRIES = 10
MORE_ABOVE_ROW = FIRST_ENTRY_ROW - 2
MORE_BELOW_ROW = FIRST_ENTRY_ROW + VISIBLE_ENTRIES * ENTRY_ROW_STEP
EMPTY_ROW = 17
HINT_ROW = 33
ENTRY_COL = 1
ENTRY_WIDTH_TILES = SCREEN_COLS - 2 * ENTRY_COL
_DATE_COL = 1
_TIME_COL = 12
_SCORE_END_COL = 24  # right-aligned columns end before these
_LEVEL_END_COL = 27
_BORDER = 1
# Highlight box padding in px around an entry's 8 px text row.
_ROW_PAD_X = 2
_ROW_PAD_Y = 3


def entry_columns(replay: SavedReplay) -> tuple[tuple[str, int], ...]:
    """Return the texts of one list row with the tile column each starts at."""
    score = str(replay.score)
    level = str(replay.level)
    return (
        (replay.created.strftime("%Y-%m-%d"), _DATE_COL),
        (replay.created.strftime("%H:%M"), _TIME_COL),
        (score, _SCORE_END_COL - len(score)),
        (level, _LEVEL_END_COL - len(level)),
    )


class ReplayListScene(Scene):
    """Show saved replays newest first: date, time, final score and level.

    Up/Down (Page Up/Down by a page) move the highlight and scroll, Enter or Space plays
    the highlighted replay, Escape goes back. The mouse highlights on hover, plays on a
    left click and scrolls with the wheel.
    """

    def __init__(
        self,
        theme: Theme,
        replays: Sequence[SavedReplay],
        on_choose: Callable[[SavedReplay], None],
        on_back: Callable[[], None],
        selected: int = 0,
    ) -> None:
        """Build the scene.

        Args:
            theme: The loaded theme (font and colours only).
            replays: The replays to list, newest first.
            on_choose: Called with the replay to play.
            on_back: Called on Escape (back to the menu).
            selected: The index highlighted first (clamped to the list).
        """
        self._replays = tuple(replays)
        self._on_choose = on_choose
        self._on_back = on_back
        self._selected = 0
        self._top = 0
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._text_color = theme.colors["text"]
        self._accent_color = theme.colors["text_accent"]
        self._frame_color = theme.colors["wall"]
        self._select(selected)

    @property
    def replays(self) -> tuple[SavedReplay, ...]:
        """Return the listed replays, newest first."""
        return self._replays

    @property
    def selected(self) -> int:
        """Return the index of the highlighted replay."""
        return self._selected

    @property
    def top(self) -> int:
        """Return the index of the first visible replay (the scroll position)."""
        return self._top

    @staticmethod
    def row_rect(slot: int) -> pygame.Rect:
        """Return the pixel rectangle of visible list slot ``slot``."""
        # The 8 px text row plus padding on every side.
        return pygame.Rect(
            ENTRY_COL * TILE_SIZE - _ROW_PAD_X,
            (FIRST_ENTRY_ROW + slot * ENTRY_ROW_STEP) * TILE_SIZE - _ROW_PAD_Y,
            ENTRY_WIDTH_TILES * TILE_SIZE + 2 * _ROW_PAD_X,
            TILE_SIZE + 2 * _ROW_PAD_Y,
        )

    def entry_at(self, pos: tuple[int, int]) -> int | None:
        """Return the index of the replay under a logical pixel position, if any."""
        for slot, index in enumerate(self._visible()):
            if self.row_rect(slot).collidepoint(pos):
                return index
        return None

    def handle_event(self, event: pygame.event.Event) -> None:
        """Move, scroll, choose or go back with the keyboard or the mouse."""
        if event.type == pygame.KEYDOWN:
            self._handle_key(event.key)
        elif event.type == pygame.MOUSEMOTION:
            hovered = self.entry_at(event.pos)
            if hovered is not None:
                self._selected = hovered
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = self.entry_at(event.pos)
            if hit is not None:
                self._selected = hit
                self._on_choose(self._replays[hit])
        elif event.type == pygame.MOUSEWHEEL:
            self._scroll(-event.y)

    def _handle_key(self, key: int) -> None:
        steps = {
            pygame.K_UP: -1,
            pygame.K_DOWN: 1,
            pygame.K_PAGEUP: -VISIBLE_ENTRIES,
            pygame.K_PAGEDOWN: VISIBLE_ENTRIES,
        }
        if key == pygame.K_ESCAPE:
            self._on_back()
        elif key in steps:
            self._select(self._selected + steps[key])
        elif key in CONFIRM_KEYS and self._replays:
            self._on_choose(self._replays[self._selected])

    def _select(self, index: int) -> None:
        if not self._replays:
            return
        self._selected = max(0, min(index, len(self._replays) - 1))
        if self._selected < self._top:
            self._top = self._selected
        elif self._selected >= self._top + VISIBLE_ENTRIES:
            self._top = self._selected - VISIBLE_ENTRIES + 1

    def _scroll(self, rows: int) -> None:
        last_top = max(0, len(self._replays) - VISIBLE_ENTRIES)
        self._top = max(0, min(self._top + rows, last_top))
        # Keep the highlight on screen.
        bottom = min(self._top + VISIBLE_ENTRIES, len(self._replays)) - 1
        self._selected = max(self._top, min(self._selected, bottom))

    def _visible(self) -> range:
        return range(self._top, min(self._top + VISIBLE_ENTRIES, len(self._replays)))

    def update(self) -> None:
        """Nothing advances on this screen."""

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the title, the visible rows (or the empty text) and the hint."""
        surface.fill((0, 0, 0))
        self._centered(surface, REPLAY_LIST_TITLE, TITLE_ROW, self._accent_color)
        self._centered(surface, LIST_HINT, HINT_ROW, self._text_color)
        if not self._replays:
            self._centered(surface, EMPTY_TEXT, EMPTY_ROW, self._text_color)
            return
        self._font.draw(surface, COLUMN_HEADER, ENTRY_COL, HEADER_ROW, self._frame_color)
        for slot, index in enumerate(self._visible()):
            chosen = index == self._selected
            color = self._accent_color if chosen else self._text_color
            if chosen:
                pygame.draw.rect(surface, self._accent_color, self.row_rect(slot), _BORDER)
            row = FIRST_ENTRY_ROW + slot * ENTRY_ROW_STEP
            for text, col in entry_columns(self._replays[index]):
                self._font.draw(surface, text, col, row, color)
        if self._top > 0:
            self._centered(surface, MORE_TEXT, MORE_ABOVE_ROW, self._frame_color)
        if self._top + VISIBLE_ENTRIES < len(self._replays):
            self._centered(surface, MORE_TEXT, MORE_BELOW_ROW, self._frame_color)

    def _centered(
        self,
        surface: pygame.Surface,
        text: str,
        row: int,
        color: pygame.Color | tuple[int, int, int],
    ) -> None:
        x = (SCREEN_COLS * TILE_SIZE - BitmapFont.width(text)) // 2
        self._font.draw_at(surface, text, x, row * TILE_SIZE, color)
