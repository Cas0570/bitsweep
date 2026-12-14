"""Draw the bonus item and the points shown where it was eaten."""

from __future__ import annotations

from typing import TYPE_CHECKING

from bitsweep.domain.enums import BonusKind
from bitsweep.rendering.animation import Animation
from bitsweep.rendering.points_popup import PointsPopup
from bitsweep.rendering.sprite_sheet import SpriteSheet, blit_anchored

if TYPE_CHECKING:
    import pygame

    from bitsweep.domain.bonus import BonusItem
    from bitsweep.rendering.text import BitmapFont
    from bitsweep.resources.theme import Theme


class BonusView:
    """Draw the ``bonus.<kind>`` clip while the item is in the maze, then its points.

    The points sprite (or the bitmap-font fallback) is centred on the item's position.
    """

    def __init__(self, bonus: BonusItem, theme: Theme, font: BitmapFont) -> None:
        """Load one clip per item kind from the theme.

        Args:
            bonus: The world's bonus item.
            theme: The loaded theme with the ``bonus.<kind>`` clips.
            font: The bitmap font for the points text.
        """
        self._bonus = bonus
        self._popup = PointsPopup(theme, font)
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        animations = theme.manifest.animations
        self._clips = {
            kind: Animation(sheet, animations[f"bonus.{kind.name.lower()}"]) for kind in BonusKind
        }

    def update(self) -> None:
        """Advance the item's clip once per tick while it is in the maze."""
        if self._bonus.is_active:
            self._clips[self._bonus.kind].tick()

    def draw(self, surface: pygame.Surface) -> None:
        """Blit the item anchored on its center point, or the shown points."""
        position = self._bonus.position
        if self._bonus.is_active:
            frame = self._clips[self._bonus.kind].current_frame
            blit_anchored(surface, frame, position.x, position.y)
            return
        points = self._bonus.shown_points
        if points is None:
            return
        self._popup.draw(surface, points, position)
