"""Generate the project logo and the repository's social preview card from code alone.

Usage:
    uv run python -m tools.build_logo [--out DIR]

Both pictures reuse the shipped ``circuit`` theme: its palette, its dot-matrix font, the
maintenance robot and the glitch bugs. The word mark is the font drawn as a lit LED
matrix. Every pixel comes from the theme generator and the integer geometry here, so two
runs write identical files.

Without ``--out`` the files go to ``assets/readme/``. Never edit them by hand: change this
tool and run it again.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pygame

from bitsweep.core.direction import Direction
from bitsweep.domain.enums import GhostId
from tools.build_default_theme import (
    CHARSET,
    DOT,
    DOT_SHINE,
    PCB,
    TEXT,
    TEXT_ACCENT,
    TRACE,
    WALL_EDGE,
    WALL_FILL,
    WALL_LIT,
    WALL_SHADE,
    Canvas,
    bug,
    font_sheet,
    robot,
)

ROOT: Final = Path(__file__).resolve().parents[1]
DEFAULT_OUT: Final = ROOT / "assets" / "readme"
LOGO_FILE: Final = "logo.png"
CARD_FILE: Final = "social-preview.png"
WORD: Final = "BITSWEEP"
ACCENT_LETTERS: Final = 3  # "BIT" lights up in the visor's magenta, "SWEEP" in white
TAGLINE: Final = "A RETRO MAZE GAME IN PYTHON"

LOGO_SIZE: Final = (176, 64)  # native px, saved 4 times larger
CARD_SIZE: Final = (320, 160)  # native px, saved at 1280 x 640 as GitHub asks for
SCALE: Final = 4
LED_OFF: Final = "#0B2018"  # an unlit LED, a shade above the board

_GLYPH_CELL = 8  # px per glyph in the font sheet
_GLYPH_LEFT = 1  # the glyph's first column inside its cell
_GLYPH_COLUMNS = 5
_GLYPH_ROWS = 7
_FONT_COLUMNS = 16  # glyphs per row in the font sheet
_SPRITE = 16
_CUT = 4  # 45 degree cut on the frame's corners, in px
_DOT_STEP = 8  # px between two pellets in the corridor


def _rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _fill(canvas: Canvas, box: tuple[int, int, int, int], color: str) -> None:
    left, top, width, height = box
    rgb = _rgb(color)
    for y in range(top, top + height):
        for x in range(left, left + width):
            canvas.put(x, y, rgb)


def _glyph(font: Canvas, char: str) -> list[tuple[int, int]]:
    """Return the lit ``(column, row)`` cells of ``char`` on its 5 x 7 grid."""
    index = CHARSET.index(char)
    left = (index % _FONT_COLUMNS) * _GLYPH_CELL + _GLYPH_LEFT
    top = (index // _FONT_COLUMNS) * _GLYPH_CELL
    return [
        (x, y)
        for y in range(_GLYPH_ROWS)
        for x in range(_GLYPH_COLUMNS)
        if font.get(left + x, top + y) is not None
    ]


def word_width(text: str, pitch: int) -> int:
    """Return the width in px of ``text`` drawn as an LED matrix with ``pitch`` px per cell."""
    columns = len(text) * (_GLYPH_COLUMNS + 1) - 1
    return columns * pitch - 1


def _led_word(canvas: Canvas, text: str, origin: tuple[int, int], pitch: int) -> None:
    """Draw ``text`` as a matrix of square LEDs, ``pitch - 1`` px wide, lit or dim."""
    font = font_sheet()
    left, top = origin
    size = pitch - 1
    for index, char in enumerate(text):
        lit = set(_glyph(font, char))
        color = TEXT_ACCENT if index < ACCENT_LETTERS else TEXT
        glyph_left = left + index * (_GLYPH_COLUMNS + 1) * pitch
        for row in range(_GLYPH_ROWS):
            for column in range(_GLYPH_COLUMNS):
                x, y = glyph_left + column * pitch, top + row * pitch
                if (column, row) in lit:
                    _fill(canvas, (x, y, size, size), color)
                else:
                    _fill(canvas, (x, y, size, size), LED_OFF)


def _text(canvas: Canvas, text: str, origin: tuple[int, int], color: str) -> None:
    """Draw ``text`` at the font's own size, one 8 px cell per character."""
    font = font_sheet()
    rgb = _rgb(color)
    for index, char in enumerate(text):
        for x, y in _glyph(font, char):
            canvas.put(origin[0] + index * _GLYPH_CELL + _GLYPH_LEFT + x, origin[1] + y, rgb)


def _inside(size: tuple[int, int], x: int, y: int, inset: int) -> bool:
    """Return whether ``(x, y)`` lies inside the frame shrunk by ``inset`` px."""
    width, height = size
    if not (inset <= x < width - inset and inset <= y < height - inset):
        return False
    dx = min(x - inset, width - 1 - inset - x)
    dy = min(y - inset, height - 1 - inset - y)
    return dx + dy >= _CUT - inset // 2


def _board(size: tuple[int, int], framed: bool) -> Canvas:
    """Return a circuit board, framed like the maze's walls or filling the whole picture."""
    width, height = size
    canvas = Canvas(width, height)
    if not framed:
        _fill(canvas, (0, 0, width, height), PCB)
        return canvas
    layers = ((0, WALL_EDGE), (1, WALL_FILL), (2, WALL_SHADE), (3, PCB))
    for y in range(height):
        for x in range(width):
            for inset, color in reversed(layers):
                if _inside(size, x, y, inset):
                    canvas.put(x, y, _rgb(color))
                    break
    # A lit edge on the top and left sides, as on the maze's walls.
    for x in range(_CUT, width - _CUT):
        canvas.put(x, 0, _rgb(WALL_LIT))
    for y in range(_CUT, height - _CUT):
        canvas.put(0, y, _rgb(WALL_LIT))
    return canvas


def _corridor(canvas: Canvas, top: int, left: int, right: int, chasers: Sequence[GhostId]) -> None:
    """Draw bugs chasing the robot along a gold trace, with pellets ahead of the robot."""
    middle = top + _SPRITE // 2
    trace = _rgb(TRACE)
    for x in range(left, right):
        canvas.put(x, top - 2, trace)
        canvas.put(x, top + _SPRITE + 1, trace)
    x = left
    for index, ghost in enumerate(chasers):
        canvas.paste(bug(ghost, Direction.RIGHT, index % 2), x, top)
        x += _SPRITE + 4
    x += 6
    canvas.paste(robot(Direction.RIGHT, 1), x, top)
    x += _SPRITE + _DOT_STEP - 2
    while x + 2 <= right:
        _fill(canvas, (x, middle - 1, 2, 2), DOT)
        canvas.put(x, middle - 1, _rgb(DOT_SHINE))
        x += _DOT_STEP


def logo() -> Canvas:
    """Return the README logo at native size: the word mark over a chase down a corridor."""
    canvas = _board(LOGO_SIZE, framed=True)
    pitch = 3
    width = word_width(WORD, pitch)
    _led_word(canvas, WORD, ((LOGO_SIZE[0] - width) // 2, 11), pitch)
    _corridor(canvas, 39, 14, LOGO_SIZE[0] - 12, (GhostId.CHASER,))
    return canvas


def social_card() -> Canvas:
    """Return the social preview card at native size."""
    canvas = _board(CARD_SIZE, framed=False)
    frame = _board((CARD_SIZE[0] - 16, CARD_SIZE[1] - 16), framed=True)
    canvas.paste(frame, 8, 8)
    pitch = 4
    width = word_width(WORD, pitch)
    _led_word(canvas, WORD, ((CARD_SIZE[0] - width) // 2, 30), pitch)
    ghosts = (GhostId.SHY, GhostId.FLANKER, GhostId.AMBUSHER, GhostId.CHASER)
    _corridor(canvas, 82, 34, CARD_SIZE[0] - 30, ghosts)
    tagline_width = len(TAGLINE) * _GLYPH_CELL
    _text(canvas, TAGLINE, ((CARD_SIZE[0] - tagline_width) // 2, 124), WALL_LIT)
    return canvas


def _save(canvas: Canvas, path: Path) -> None:
    surface = canvas.to_surface()
    size = (canvas.width * SCALE, canvas.height * SCALE)
    pygame.image.save(pygame.transform.scale(surface, size), str(path))


def build_logo(folder: Path) -> tuple[Path, Path]:
    """Write the logo and the social preview card into ``folder`` and return their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = (folder / LOGO_FILE, folder / CARD_FILE)
    _save(logo(), paths[0])
    _save(social_card(), paths[1])
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and write both pictures."""
    parser = argparse.ArgumentParser(
        prog="python -m tools.build_logo",
        description="Generate the project logo and social preview card from code.",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder to write")
    args = parser.parse_args(argv)
    try:
        written = build_logo(args.out)
    except OSError as exc:
        sys.stderr.write(f"build_logo: {exc}\n")
        return 1
    sys.stdout.write(f"wrote {', '.join(path.name for path in written)} to {args.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
