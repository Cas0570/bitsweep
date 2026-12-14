from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from typing import Final

import pygame

from bitsweep.config.constants import (
    DOT_POINTS,
    ENERGIZER_POINTS,
    SCREEN_COLS,
    SPRITE_SIZE,
    TILE_SIZE,
)
from bitsweep.config.settings import WINDOW_TITLE
from bitsweep.core.geometry import TilePos
from bitsweep.domain.enums import PelletKind
from bitsweep.domain.pellets import PelletField
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.rendering.animation import Animation
from bitsweep.rendering.attract_chase import AttractChase
from bitsweep.rendering.hud_view import (
    HIGH_LABEL_COL,
    HIGH_RIGHT_COL,
    LABEL_ROW,
    SCORE_LABEL_COL,
    SCORE_RIGHT_COL,
    TWO_UP_COL,
    VALUE_ROW,
)
from bitsweep.rendering.maze_view import PelletView
from bitsweep.rendering.sprite_sheet import SpriteSheet
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.manifest import AttractGhost, AttractManifest
from bitsweep.resources.theme import Theme
from bitsweep.scenes.scene import Scene

_START_KEYS: Final = (pygame.K_RETURN, pygame.K_KP_ENTER)
_TITLE: Final = WINDOW_TITLE.upper()  # the project's name; the theme font has capitals only
_PROMPT: Final = "PRESS ENTER"
_HIGH_LABEL: Final = "HIGH SCORE"
_TITLE_ROW: Final = 11
_ZERO_SCORE: Final = "00"  # the arcade shows 00 under 1UP from the start
_PROMPT_ROW: Final = 20
# Estimated, not from the original arcade data: half period of the PRESS ENTER blink, in ticks.
PROMPT_BLINK_TICKS: Final = 30

# Ghost introduction. Timings in ticks; presentation only and estimated (not from the
# original arcade data). The order is explicit in ``TitleStage``: header, then for each
# ghost its sprite, name and nickname in the manifest's first language; the pellet legend;
# the chase (once); the second language on all rows with the legend hidden; the legend
# again; the chase again; PRESS ENTER. Enter starts the game at any moment. Afterwards the
# screen stays as it is.
ATTRACT_HEADER_TICKS: Final = 30  # header alone before the first sprite
ATTRACT_NAME_DELAY_TICKS: Final = 30  # sprite appears, then the name
ATTRACT_NICKNAME_DELAY_TICKS: Final = 30  # name appears, then the nickname
ATTRACT_GHOST_STEP_TICKS: Final = 120  # from one ghost's sprite to the next
ATTRACT_REPLACE_STEP_TICKS: Final = 90  # second language: from one ghost row's switch to the next
ATTRACT_LEGEND_DELAY_TICKS: Final = 30  # after the last text (either language), the legend appears
ATTRACT_CHASE_DELAY_TICKS: Final = 30  # after the legend appears, the chase starts
_ATTRACT_HEADER_ROW: Final = (
    5  # three empty rows above (labels on rows 0-1); one tile up from row 6
)
_ATTRACT_FIRST_ROW: Final = 7  # keeps the two-row distance to the header
_ATTRACT_ROW_STEP: Final = 3
_ATTRACT_SPRITE_COL: Final = 1  # the 16 px sprite covers columns 1 and 2 (before the shift)
_ATTRACT_PROMPT_ROW: Final = 30  # below the legend (the plain title keeps row 20)
_SECOND_LANGUAGE: Final = 1  # the second manifest language (English) replaces the first
_LEGEND_DOT_ROW: Final = 23
_LEGEND_ENERGIZER_ROW: Final = 25
# The legend block (pellet, gap, two digits, gap, three-letter unit) is eight tiles wide,
# so columns 10..17 centre it on the 28 tile screen. Change these three to move it.
_LEGEND_PELLET_COL: Final = 10
_LEGEND_POINTS_COL: Final = 12
_LEGEND_UNIT_COL: Final = 15
_LEGEND_UNIT: Final = "PTS"
_LEGEND_SMALL_UNIT: Final = (
    "pts"  # the original font sheet's small glyphs, when the theme maps them
)
_ATTRACT_DASH: Final = "-"
_ATTRACT_QUOTE: Final = '"'
_ATTRACT_SPACE: Final = " "
_ATTRACT_NAME_PREFIX: Final = "-"  # directly before the names of the later (English) languages
_ATTRACT_NAME_ANCHOR: Final = "H"  # every name starts under the header's first H (the dash under C)
_ATTRACT_WORD_BREAK: Final = (
    " "  # the header's last word (NICKNAME) starts the English nickname column
)
_ATTRACT_ANCHOR: Final = "M"  # the header's last M: the closing quote lands in its column
_TWO_UP_LABEL: Final = "2UP"
_ATTRACT_ALIGN: Final = "A"  # the header's last A (the A of NICKNAME) sits under the P of 2UP
_ATTRACT_ALIGN_UNDER: Final = "P"  # a letter of _TWO_UP_LABEL


def _centered(text: str) -> int:
    return (SCREEN_COLS - len(text)) // 2


def _attract_header_col(header: str) -> int:
    """Return the column where the header starts.

    The A of NICKNAME (the header's last ``A``) lands in the column of the P of ``2UP``.
    """
    target = TWO_UP_COL + _TWO_UP_LABEL.index(_ATTRACT_ALIGN_UNDER)
    return target - header.rindex(_ATTRACT_ALIGN)


def _attract_shift(header: str) -> int:
    """Return how many columns the whole list moved right from its base layout."""
    return _attract_header_col(header) - _centered(header)


def _attract_name_col(header: str) -> int:
    """Return the column where every name starts: under the header's first ``H``."""
    return _attract_header_col(header) + header.index(_ATTRACT_NAME_ANCHOR)


def attract_dash_count(name: str, nickname: str, header: str) -> int:
    """Return the dashes between ``name`` and the quoted ``nickname`` (at least one).

    The original-language line starts at the name column with no leading dash and its
    closing quote sits in the column of the header's last ``M`` (the M of NICKNAME), so
    every such line ends aligned. A line too long for that column keeps one dash.
    """
    anchor = _attract_header_col(header) + header.rindex(_ATTRACT_ANCHOR)
    length = anchor - _attract_name_col(header) + 1
    used = len(name) + len(nickname) + 2 * len(_ATTRACT_QUOTE)
    return max(1, length - used)


def attract_space_count(name: str, header: str) -> int:
    """Return the spaces between ``name`` and the opening quote of an English nickname.

    The first nickname letter (right after the quote) lands in the column of the
    header's N of NICKNAME. A name too long for that keeps one space.
    """
    letter = _attract_header_col(header) + header.rfind(_ATTRACT_WORD_BREAK) + 1
    gap = letter - len(_ATTRACT_QUOTE) - (_attract_name_col(header) + len(name))
    return max(1, gap)


def _attract_tail(name: str, nickname: str, header: str, language: int) -> str:
    """Return what follows the name: dashes then ``"NICKNAME"`` (language 0), or spaces then it."""
    if language == 0:
        filler = _ATTRACT_DASH * attract_dash_count(name, nickname, header)
    else:
        filler = _ATTRACT_SPACE * attract_space_count(name, header)
    return filler + _ATTRACT_QUOTE + nickname + _ATTRACT_QUOTE


@dataclass(frozen=True, slots=True)
class _AttractLayout:
    """Columns of the introduction that depend only on the fixed header text.

    Attributes:
        header_col: The column where the header starts.
        shift: How many columns the whole list moved right from its base layout.
        name_col: The column where every name starts.
    """

    header_col: int
    shift: int
    name_col: int

    @classmethod
    def of(cls, header: str) -> _AttractLayout:
        """Return the layout for ``header``."""
        return cls(_attract_header_col(header), _attract_shift(header), _attract_name_col(header))


class TitleStage(Enum):
    """The start screen's steps, in the order they happen."""

    NAMES_FIRST = auto()  # header, ghosts one by one in the first language
    LEGEND_FIRST = auto()  # pellet legend visible, chase about to start
    CHASE_FIRST = auto()  # chase plays once
    NAMES_SECOND = auto()  # second language, one ghost row at a time, legend hidden
    LEGEND_SECOND = auto()
    CHASE_SECOND = auto()
    PROMPT = auto()  # PRESS ENTER visible; nothing changes after


_CHASE_STAGES: Final = (TitleStage.CHASE_FIRST, TitleStage.CHASE_SECOND)
_LEGEND_STAGES: Final = (
    TitleStage.LEGEND_FIRST,
    TitleStage.CHASE_FIRST,
    TitleStage.LEGEND_SECOND,
    TitleStage.CHASE_SECOND,
    TitleStage.PROMPT,
)
# Ticks each stage lasts; ``None`` means "until the chase has finished". NAMES_FIRST is
# longer and computed from the number of ghosts (``TitleScene.names_first_ticks``).
_STAGE_TICKS: dict[TitleStage, int | None] = {
    TitleStage.LEGEND_FIRST: ATTRACT_CHASE_DELAY_TICKS,
    TitleStage.CHASE_FIRST: None,
    TitleStage.LEGEND_SECOND: ATTRACT_CHASE_DELAY_TICKS,
    TitleStage.CHASE_SECOND: None,
}
# Stages in which every ghost row shows the second language.
_SECOND_LANGUAGE_STAGES: Final = frozenset(
    {TitleStage.LEGEND_SECOND, TitleStage.CHASE_SECOND, TitleStage.PROMPT}
)
_NEXT_STAGE: Final = {
    TitleStage.NAMES_FIRST: TitleStage.LEGEND_FIRST,
    TitleStage.LEGEND_FIRST: TitleStage.CHASE_FIRST,
    TitleStage.CHASE_FIRST: TitleStage.NAMES_SECOND,
    TitleStage.NAMES_SECOND: TitleStage.LEGEND_SECOND,
    TitleStage.LEGEND_SECOND: TitleStage.CHASE_SECOND,
    TitleStage.CHASE_SECOND: TitleStage.PROMPT,
}


class TitleScene(Scene):
    """Title screen with the score header and a blinking PRESS ENTER.

    Without a theme ``attract`` section it shows the game name. With one it plays the ghost
    introduction, the pellet legend and the chase before the prompt. Enter starts the game;
    Escape goes back when an ``on_back`` callback is given.
    """

    def __init__(
        self,
        theme: Theme,
        scores: ScoreKeeper,
        on_start: Callable[[], None],
        on_back: Callable[[], None] | None = None,
    ) -> None:
        """Build the scene.

        Args:
            theme: The loaded theme (font and colours).
            scores: The session's score keeper; only its high score is shown.
            on_start: Called when Enter is pressed.
            on_back: Called when Escape is pressed (the main menu); nothing without it.
        """
        self._scores = scores
        self._on_start = on_start
        self._on_back = on_back
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._text_color = theme.colors["text"]
        self._accent_color = theme.colors["text_accent"]
        self._tick = 0  # ticks since the screen opened: the introduction timeline, pellet blink
        self._stage_tick = 0  # ticks since the current stage began: its length, prompt blink
        self._attract = theme.manifest.attract
        self._stage = TitleStage.PROMPT if self._attract is None else TitleStage.NAMES_FIRST
        self._unit = (
            _LEGEND_SMALL_UNIT
            if all(char in theme.manifest.font.charset for char in _LEGEND_SMALL_UNIT)
            else _LEGEND_UNIT
        )
        legend = PelletField(
            [
                (TilePos(_LEGEND_PELLET_COL, _LEGEND_DOT_ROW), PelletKind.DOT),
                (TilePos(_LEGEND_PELLET_COL, _LEGEND_ENERGIZER_ROW), PelletKind.ENERGIZER),
            ]
        )
        self._legend = PelletView(legend, theme)
        self._sprites: list[Animation] = []
        self._chase: AttractChase | None = None
        self._layout = _AttractLayout(0, 0, 0)  # only read when there is an introduction
        if self._attract is not None:
            self._layout = _AttractLayout.of(self._attract.header)
            sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
            animations = theme.manifest.animations
            self._sprites = [
                Animation(sheet, animations[ghost.animation]) for ghost in self._attract.ghosts
            ]
            self._chase = AttractChase(theme, self._font)

    @property
    def stage(self) -> TitleStage:
        """Return the current step (``PROMPT`` at once without an introduction)."""
        return self._stage

    @property
    def names_first_ticks(self) -> int:
        """Return how long the first-language introduction lasts (including the legend delay)."""
        attract = self._attract
        if attract is None:
            return 0
        return (
            ATTRACT_HEADER_TICKS
            + (len(attract.ghosts) - 1) * ATTRACT_GHOST_STEP_TICKS
            + ATTRACT_NAME_DELAY_TICKS
            + ATTRACT_NICKNAME_DELAY_TICKS
            + ATTRACT_LEGEND_DELAY_TICKS
        )

    @property
    def _names_second_ticks(self) -> int:
        """Return how long the second-language switch lasts (including the legend delay)."""
        attract = self._attract
        count = 0 if attract is None else len(attract.ghosts) - 1
        return count * ATTRACT_REPLACE_STEP_TICKS + ATTRACT_LEGEND_DELAY_TICKS

    def _second_language_shown(self, ghost: int) -> bool:
        """Return whether ghost row ``ghost`` already shows the second language."""
        if self._stage is TitleStage.NAMES_SECOND:
            return self._stage_tick >= ghost * ATTRACT_REPLACE_STEP_TICKS
        return self._stage in _SECOND_LANGUAGE_STAGES

    @property
    def legend_visible(self) -> bool:
        """Return whether the pellet legend is drawn."""
        return self._attract is not None and self._stage in _LEGEND_STAGES

    def _text_start(self, ghost: int) -> int:
        """Return the tick when ``ghost``'s first-language name appears."""
        return ATTRACT_HEADER_TICKS + ghost * ATTRACT_GHOST_STEP_TICKS + ATTRACT_NAME_DELAY_TICKS

    def _advance_stage(self) -> None:
        """Move to the next stage when the current one is over."""
        # Without an introduction there is no chase and the stage is PROMPT from the start.
        if self._stage is TitleStage.PROMPT or self._chase is None:
            return
        if self._stage is TitleStage.NAMES_SECOND:
            limit: int | None = self._names_second_ticks
        else:
            limit = _STAGE_TICKS.get(self._stage, self.names_first_ticks)
        # A chase stage (no tick limit) ends when the chase is finished.
        over = self._chase.finished if limit is None else self._stage_tick >= limit
        if over:
            self._stage = _NEXT_STAGE[self._stage]
            self._stage_tick = 0
            if self._stage in _CHASE_STAGES:
                self._chase.reset()

    def handle_event(self, event: pygame.event.Event) -> None:
        """Start a game on Enter (or Keypad Enter) at any moment; Escape goes back."""
        if event.type == pygame.KEYDOWN and event.key in _START_KEYS:
            self._on_start()
        elif (
            event.type == pygame.KEYDOWN
            and event.key == pygame.K_ESCAPE
            and self._on_back is not None
        ):
            self._on_back()

    def update(self) -> None:
        """Advance the introduction stages, sprite animations and chase by one tick."""
        self._tick += 1
        self._stage_tick += 1
        for sprite in self._sprites:
            sprite.tick()
        if self._chase is not None and self._stage in _CHASE_STAGES:
            self._chase.update()
        self._advance_stage()

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the score header, the title or the ghost introduction, and the prompt."""
        surface.fill((0, 0, 0))
        self._font.draw(surface, "1UP", SCORE_LABEL_COL, LABEL_ROW, self._text_color)
        score = str(self._scores.score) if self._scores.score else _ZERO_SCORE
        self._font.draw(surface, score, SCORE_RIGHT_COL - len(score), VALUE_ROW, self._text_color)
        self._font.draw(surface, _TWO_UP_LABEL, TWO_UP_COL, LABEL_ROW, self._text_color)
        attract = self._attract
        if attract is None:
            self._font.draw(surface, _TITLE, _centered(_TITLE), _TITLE_ROW, self._accent_color)
        else:
            self._draw_attract(surface, attract)
        self._font.draw(surface, _HIGH_LABEL, HIGH_LABEL_COL, LABEL_ROW, self._text_color)
        if self._scores.high_score:  # nothing shown until points are scored
            value = str(self._scores.high_score)
            self._font.draw(
                surface, value, HIGH_RIGHT_COL - len(value), VALUE_ROW, self._text_color
            )
        shown = self._stage_tick
        if self._stage is TitleStage.PROMPT and shown // PROMPT_BLINK_TICKS % 2 == 0:
            row = _PROMPT_ROW if self._attract is None else _ATTRACT_PROMPT_ROW
            self._font.draw(surface, _PROMPT, _centered(_PROMPT), row, self._text_color)

    def _draw_attract(self, surface: pygame.Surface, attract: AttractManifest) -> None:
        layout = self._layout
        self._font.draw(
            surface, attract.header, layout.header_col, _ATTRACT_HEADER_ROW, self._text_color
        )
        for index, ghost in enumerate(attract.ghosts):
            appears = ATTRACT_HEADER_TICKS + index * ATTRACT_GHOST_STEP_TICKS
            if self._tick >= appears:
                self._draw_ghost_row(surface, attract.header, index, ghost)
        if self.legend_visible:
            self._draw_legend(surface)
        if self._chase is not None and self._stage in _CHASE_STAGES:
            self._chase.draw(surface)

    def _draw_ghost_row(
        self, surface: pygame.Surface, header: str, index: int, ghost: AttractGhost
    ) -> None:
        """Draw ghost row ``index``: its sprite, then its name and nickname once they are due."""
        layout = self._layout
        row = _ATTRACT_FIRST_ROW + index * _ATTRACT_ROW_STEP
        x = (_ATTRACT_SPRITE_COL + layout.shift) * TILE_SIZE
        # Lift the 16 px sprite so it is vertically centred on the 8 px text row.
        y = row * TILE_SIZE - (SPRITE_SIZE - TILE_SIZE) // 2
        surface.blit(self._sprites[index].current_frame, (x, y))
        second = self._second_language_shown(index)
        language = min(_SECOND_LANGUAGE, len(ghost.lines) - 1) if second else 0
        if not second and self._tick < self._text_start(index):
            return
        line = ghost.lines[language]
        prefix = _ATTRACT_NAME_PREFIX if language > 0 else ""
        name_col = layout.name_col
        self._font.draw(surface, prefix + line.name, name_col - len(prefix), row, ghost.color)
        nickname_at = self._text_start(index) + ATTRACT_NICKNAME_DELAY_TICKS
        if second or self._tick >= nickname_at:
            tail = _attract_tail(line.name, line.nickname, header, language)
            self._font.draw(surface, tail, name_col + len(line.name), row, ghost.color)

    def _draw_legend(self, surface: pygame.Surface) -> None:
        self._legend.draw(surface, self._tick)
        for row, points in (
            (_LEGEND_DOT_ROW, DOT_POINTS),
            (_LEGEND_ENERGIZER_ROW, ENERGIZER_POINTS),
        ):
            self._font.draw(surface, str(points), _LEGEND_POINTS_COL, row, self._text_color)
            self._font.draw(surface, self._unit, _LEGEND_UNIT_COL, row, self._text_color)
