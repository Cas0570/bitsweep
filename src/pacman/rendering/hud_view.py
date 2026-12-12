"""Draw the HUD: scores, reserve lives, level items, READY!/GAME OVER and ghost points."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from pacman.config.constants import (
    ONE_UP_BLINK_TICKS,
    SCREEN_ROWS,
    SPRITE_SIZE,
    TILE_SIZE,
)
from pacman.domain.enums import BonusKind, GamePhaseKind
from pacman.domain.levels import level_spec
from pacman.rendering.animation import Animation
from pacman.rendering.points_popup import PointsPopup
from pacman.rendering.sprite_sheet import SpriteSheet
from pacman.rendering.text import BitmapFont

if TYPE_CHECKING:
    import pygame

    from pacman.domain.game_flow import GameFlow
    from pacman.resources.theme import Theme

LABEL_ROW: Final = 0
VALUE_ROW: Final = 1
SCORE_LABEL_COL: Final = 3
SCORE_RIGHT_COL: Final = 7  # one past the score's last digit
HIGH_LABEL_COL: Final = 9
HIGH_RIGHT_COL: Final = 17
TWO_UP_COL: Final = 22  # the title screen draws a static 2UP here; the HUD never does
_MESSAGE_ROW: Final = 20  # the bonus item's row, also used for READY! and GAME OVER
_MESSAGE_CENTER_X: Final = 14 * TILE_SIZE  # the 28 columns centre on x = 112
_BOTTOM_Y: Final = (SCREEN_ROWS - 2) * TILE_SIZE  # rows 34-35 are the bottom HUD strip
_SCREEN_RIGHT: Final = 28 * TILE_SIZE
_ICON_COUNT: Final = 7  # the items of the last 7 levels are shown
_ZERO_SCORE: Final = "00"
_MESSAGES: Final = {GamePhaseKind.READY: "READY!", GamePhaseKind.GAME_OVER: "GAME  OVER"}


class HudView:
    """Draw score, high score, reserve lives, level icons, phase messages and ghost points.

    Reads the game flow through public properties only. Lives and bonus icons
    reuse the theme's ``player.move.left`` and ``bonus.<kind>`` first frames.
    """

    def __init__(self, flow: GameFlow, theme: Theme, font: BitmapFont) -> None:
        """Load the icon frames.

        Args:
            flow: The game flow whose world, scores and phase are shown.
            theme: The loaded theme (sprite sheet, clips, colours).
            font: The bitmap font for all text.
        """
        self._flow = flow
        self._font = font
        self._text_color = theme.colors["text"]
        self._accent_color = theme.colors["text_accent"]
        # GAME OVER colour; optional in a theme, falls back to the accent colour.
        self._red_color = theme.colors.get("text_red", self._accent_color)
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        animations = theme.manifest.animations
        self._popup = PointsPopup(theme, font)
        self._life_icon = Animation(sheet, animations["player.move.left"]).current_frame
        self._level_icons = {
            kind: Animation(sheet, animations[f"bonus.{kind.name.lower()}"]).current_frame
            for kind in BonusKind
        }

    def draw(self, surface: pygame.Surface, tick: int = 0) -> None:
        """Draw every HUD element for the flow's current state.

        Args:
            surface: The target surface.
            tick: The scene tick that drives the 1UP blink.
        """
        self._draw_scores(surface, tick)
        self._draw_lives(surface)
        self._draw_level_icons(surface)
        self._draw_ghost_points(surface)
        message = _MESSAGES.get(self._flow.phase.kind)
        if message is not None:
            color = (
                self._red_color
                if self._flow.phase.kind is GamePhaseKind.GAME_OVER
                else self._accent_color
            )
            x = _MESSAGE_CENTER_X - BitmapFont.width(message) // 2
            self._font.draw_at(surface, message, x, _MESSAGE_ROW * TILE_SIZE, color)

    def _draw_scores(self, surface: pygame.Surface, tick: int) -> None:
        scores = self._flow.world.scores
        if tick // ONE_UP_BLINK_TICKS % 2 == 0:
            self._font.draw(surface, "1UP", SCORE_LABEL_COL, LABEL_ROW, self._text_color)
        self._font.draw(surface, "HIGH SCORE", HIGH_LABEL_COL, LABEL_ROW, self._text_color)
        text = str(scores.score) if scores.score else _ZERO_SCORE
        self._font.draw(surface, text, SCORE_RIGHT_COL - len(text), VALUE_ROW, self._text_color)
        if scores.high_score:  # no number until the first points are scored
            text = str(scores.high_score)
            self._font.draw(surface, text, HIGH_RIGHT_COL - len(text), VALUE_ROW, self._text_color)

    def _draw_lives(self, surface: pygame.Surface) -> None:
        # The life being played is not shown; only spare lives get an icon.
        reserve = max(self._flow.world.scores.lives - 1, 0)
        for index in range(reserve):
            surface.blit(self._life_icon, (index * SPRITE_SIZE, _BOTTOM_Y))

    def _draw_level_icons(self, surface: pygame.Surface) -> None:
        level = self._flow.world.level_number
        # Newest level item at the right edge, older ones to its left; at most _ICON_COUNT shown.
        first = max(1, level - _ICON_COUNT + 1)
        for shown_level in range(first, level + 1):
            icon = self._level_icons[level_spec(shown_level).bonus_kind]
            x = _SCREEN_RIGHT - (level - shown_level + 1) * SPRITE_SIZE
            surface.blit(icon, (x, _BOTTOM_Y))

    def _draw_ghost_points(self, surface: pygame.Surface) -> None:
        for event in self._flow.phase.eaten_ghosts:
            self._popup.draw(surface, event.points, event.position)
