import logging

import pygame
from pygame.typing import ColorLike

from bitsweep.config.constants import TILE_SIZE
from bitsweep.rendering.sprite_sheet import SpriteSheet
from bitsweep.resources.manifest import FontManifest

_LOG = logging.getLogger(__name__)


class BitmapFont:
    """Draw fixed-width glyphs from a theme font on the tile grid."""

    def __init__(self, surface: pygame.Surface, manifest: FontManifest) -> None:
        self._glyph_size = manifest.glyph_size
        columns = surface.get_width() // self._glyph_size[0]
        self._glyph_cells = {
            char: (index % columns, index // columns) for index, char in enumerate(manifest.charset)
        }
        # A white copy of every glyph that keeps its alpha; multiplying it by a colour tints the
        # glyphs exactly.
        self._mask = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        self._mask.blit(surface, (0, 0))
        self._mask.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_MAX)
        self._sheets: dict[tuple[int, int, int, int], SpriteSheet] = {}
        self._rows: dict[tuple[int, int, int, int], int] = {}
        self._warned: set[str] = set()
        for hex_color, row in manifest.blocks.items():
            color = pygame.Color(hex_color)
            key = (color.r, color.g, color.b, color.a)
            self._sheets[key] = SpriteSheet(surface, self._glyph_size)
            self._rows[key] = row

    @staticmethod
    def width(text: str) -> int:
        """Return the text width in native pixels, including blank cells."""
        return len(text) * TILE_SIZE

    def draw(
        self, surface: pygame.Surface, text: str, col: int, row: int, color: ColorLike
    ) -> None:
        """Blit glyphs at a tile position; unknown characters stay blank (warned once).

        A colour equal to one of the font's pre-coloured blocks draws that block
        unchanged; any other colour tints the first copy of the glyphs.
        """
        self.draw_at(surface, text, col * TILE_SIZE, row * TILE_SIZE, color)

    def draw_at(self, surface: pygame.Surface, text: str, x: int, y: int, color: ColorLike) -> None:
        """Like :meth:`draw` but at a pixel position (for text centred on a pixel span)."""
        tint = pygame.Color(color)
        sheet = self._tinted_sheet(tint)
        row_offset = self._rows.get((tint.r, tint.g, tint.b, tint.a), 0)
        for offset, char in enumerate(text):
            cell = self._glyph_cells.get(char)
            if cell is None:
                self._warn_once(char)
            else:
                glyph = sheet.frame(cell[0], cell[1] + row_offset)
                surface.blit(glyph, (x + offset * TILE_SIZE, y))

    def _warn_once(self, char: str) -> None:
        if char not in self._warned:
            self._warned.add(char)
            _LOG.warning("theme font has no glyph for %r; drawing a blank", char)

    def _tinted_sheet(self, color: pygame.Color) -> SpriteSheet:
        key = (color.r, color.g, color.b, color.a)
        if key not in self._sheets:
            tinted = self._mask.copy()
            tinted.fill(color, special_flags=pygame.BLEND_RGBA_MULT)
            self._sheets[key] = SpriteSheet(tinted, self._glyph_size)
        return self._sheets[key]
