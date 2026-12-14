"""The list of saved replays behind the menu's Replay button."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Final

import pygame

from bitsweep.config.constants import SCREEN_COLS, TILE_SIZE
from bitsweep.data.replay_store import SavedReplay
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme
from bitsweep.scenes.menu_scene import CONFIRM_KEYS
from bitsweep.scenes.scene import Scene

_REPLAY_LIST_TITLE: Final = "REPLAYS"
EMPTY_TEXT: Final = "NO REPLAYS YET"
_LIST_HINT: Final = "ENTER PLAY  ESC BACK"
_COLUMN_HEADER: Final = "DATE       TIME   SCORE LV"
_MORE_TEXT: Final = "- MORE -"
# Marks a replay in an older format, which plays back but cannot be verified.
UNVERIFIABLE_MARK: Final = "!"
UNVERIFIABLE_LEGEND: Final = f"{UNVERIFIABLE_MARK} CANNOT BE VERIFIED"
# Layout in tiles of the 28 x 36 tile logical screen.
_TITLE_ROW: Final = 3
_HEADER_ROW: Final = 5
_FIRST_ENTRY_ROW: Final = 9
_ENTRY_ROW_STEP: Final = 2
VISIBLE_ENTRIES: Final = 10
_MORE_ABOVE_ROW: Final = _FIRST_ENTRY_ROW - 2
_MORE_BELOW_ROW: Final = _FIRST_ENTRY_ROW + VISIBLE_ENTRIES * _ENTRY_ROW_STEP
_EMPTY_ROW: Final = 17
LEGEND_ROW: Final = 31  # between the lower MORE row and the hint
_HINT_ROW: Final = 33
MARK_COL: Final = 0  # the screen's first column, just left of where the rows start
_ENTRY_COL: Final = 1
_ENTRY_WIDTH_TILES: Final = SCREEN_COLS - 2 * _ENTRY_COL
_DATE_COL: Final = 1
_TIME_COL: Final = 12
_SCORE_END_COL: Final = 24  # right-aligned columns end before these
_LEVEL_END_COL: Final = 27
_BORDER: Final = 1
# Highlight box padding in px around an entry's 8 px text row.
_ROW_PAD_X: Final = 2
_ROW_PAD_Y: Final = 3


def entry_columns(replay: SavedReplay) -> tuple[tuple[str, int], ...]:
    """Return the texts of one list row with the tile column each starts at.

    A replay that cannot be verified starts with ``UNVERIFIABLE_MARK``.
    """
    score = str(replay.score)
    level = str(replay.level)
    columns = (
        (replay.created.strftime("%Y-%m-%d"), _DATE_COL),
        (replay.created.strftime("%H:%M"), _TIME_COL),
        (score, _SCORE_END_COL - len(score)),
        (level, _LEVEL_END_COL - len(level)),
    )
    if replay.verifiable:
        return columns
    return ((UNVERIFIABLE_MARK, MARK_COL), *columns)


class ReplayListScene(Scene):
    """Show saved replays newest first: date, time, final score and level.

    Up/Down (Page Up/Down by a page) move the highlight and scroll, Enter or Space plays
    the highlighted replay, Escape goes back. The mouse highlights on hover, plays on a
    left click and scrolls with the wheel. Replays in an older format, which play back but
    cannot be verified, carry ``UNVERIFIABLE_MARK``; a legend explains it while one shows.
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
            _ENTRY_COL * TILE_SIZE - _ROW_PAD_X,
            (_FIRST_ENTRY_ROW + slot * _ENTRY_ROW_STEP) * TILE_SIZE - _ROW_PAD_Y,
            _ENTRY_WIDTH_TILES * TILE_SIZE + 2 * _ROW_PAD_X,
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
        self._centered(surface, _REPLAY_LIST_TITLE, _TITLE_ROW, self._accent_color)
        self._centered(surface, _LIST_HINT, _HINT_ROW, self._text_color)
        if not self._replays:
            self._centered(surface, EMPTY_TEXT, _EMPTY_ROW, self._text_color)
            return
        self._font.draw(surface, _COLUMN_HEADER, _ENTRY_COL, _HEADER_ROW, self._frame_color)
        for slot, index in enumerate(self._visible()):
            chosen = index == self._selected
            color = self._accent_color if chosen else self._text_color
            if chosen:
                pygame.draw.rect(surface, self._accent_color, self.row_rect(slot), _BORDER)
            row = _FIRST_ENTRY_ROW + slot * _ENTRY_ROW_STEP
            for text, col in entry_columns(self._replays[index]):
                self._font.draw(surface, text, col, row, color)
        if self._top > 0:
            self._centered(surface, _MORE_TEXT, _MORE_ABOVE_ROW, self._frame_color)
        if self._top + VISIBLE_ENTRIES < len(self._replays):
            self._centered(surface, _MORE_TEXT, _MORE_BELOW_ROW, self._frame_color)
        if not all(self._replays[index].verifiable for index in self._visible()):
            self._centered(surface, UNVERIFIABLE_LEGEND, LEGEND_ROW, self._frame_color)

    def _centered(
        self,
        surface: pygame.Surface,
        text: str,
        row: int,
        color: pygame.Color | tuple[int, int, int],
    ) -> None:
        x = (SCREEN_COLS * TILE_SIZE - BitmapFont.width(text)) // 2
        self._font.draw_at(surface, text, x, row * TILE_SIZE, color)
