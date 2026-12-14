"""Draw score popups from theme sprites or, when a value has none, the bitmap font."""

from __future__ import annotations

from typing import TYPE_CHECKING

from bitsweep.config.constants import TILE_SIZE

if TYPE_CHECKING:
    import pygame

    from bitsweep.core.geometry import PixelPos
    from bitsweep.rendering.text import BitmapFont
    from bitsweep.resources.theme import Theme


class PointsPopup:
    """Draw a score value centred on a pixel position.

    Uses the theme's ``points`` sprite rect for the value when it has one;
    otherwise the value is written with the bitmap font in ``text_accent``,
    centred on the tile column and row of the position.
    """

    def __init__(self, theme: Theme, font: BitmapFont) -> None:
        """Cut the theme's point sprites from its sheet.

        Args:
            theme: The loaded theme (sprite sheet, ``points`` rects, colours).
            font: The bitmap font used when a value has no sprite.
        """
        self._font = font
        self._color = theme.colors["text_accent"]
        self._sprites = {
            int(value): theme.sprite_sheet.subsurface(rect)
            for value, rect in theme.manifest.points.items()
        }

    def draw(self, surface: pygame.Surface, points: int, position: PixelPos) -> None:
        """Draw ``points`` centred on ``position``.

        Args:
            surface: The target surface.
            points: The score value to show.
            position: The pixel centre of the eaten ghost or bonus item.
        """
        sprite = self._sprites.get(points)
        if sprite is not None:
            surface.blit(
                sprite,
                (position.x - sprite.get_width() // 2, position.y - sprite.get_height() // 2),
            )
            return
        text = str(points)
        # Font fallback on the tile grid: ``(x + 1) // TILE_SIZE`` rounds a centre that sits
        # between two tiles (e.g. x = 111 for the bonus) up to the tile boundary, and
        # ``(len + 1) // 2`` puts the text's middle on that boundary.
        col = (position.x + 1) // TILE_SIZE - (len(text) + 1) // 2
        self._font.draw(surface, text, col, position.y // TILE_SIZE, self._color)
