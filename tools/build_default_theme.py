"""Generate the original default theme ``circuit`` from code alone.

Usage:
    uv run python -m tools.build_default_theme [--out DIR]

The look: a small round maintenance robot with a magenta visor keeps a circuit board
clean while four glitch bugs (a spider, a beetle, a moth and a centipede) chase it.
Every picture is drawn here from explicit pixel maps and integer geometry, and every
sound is synthesised with integer arithmetic only: phase accumulators, piecewise-linear
integer envelopes and a shift-register noise source. Two runs therefore write identical
files on every machine, and the theme's originality can be checked by reading this file.

Without ``--out`` the theme goes to ``src/pacman/assets/themes/circuit/``. Never edit
those files by hand: change this generator and run it again.
"""

from __future__ import annotations

import argparse
import json
import sys
import wave
from array import array
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from functools import partial
from importlib.resources import files
from itertools import pairwise
from pathlib import Path
from typing import Final

import pygame

from pacman.config.constants import (
    MAZE_ROW_OFFSET,
    SCREEN_COLS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SPRITE_SIZE,
    TILE_SIZE,
)
from pacman.core.direction import Direction
from pacman.core.geometry import TilePos
from pacman.domain.enums import BonusKind, GhostId
from pacman.domain.maze import Maze
from pacman.domain.tile import TileType
from pacman.resources.manifest import SOUND_KEYS, ThemeManifest

THEME_NAME: Final = "circuit"
DISPLAY_NAME: Final = "Circuit"
ROOT: Final = Path(__file__).resolve().parents[1]
DEFAULT_OUT: Final = ROOT / "src" / "pacman" / "assets" / "themes" / THEME_NAME
SPRITES_FILE: Final = "sprites.png"
FONT_FILE: Final = "font.png"
MAZE_FILE: Final = "maze.png"
MANIFEST_FILE: Final = "manifest.json"
SAMPLE_RATE: Final = 44_100  # Hz, mono 16-bit: what the theme tool writes and the mixer plays
# Every file the generator writes; an output folder holding anything else is refused.
THEME_FILES: Final = (
    MANIFEST_FILE,
    SPRITES_FILE,
    FONT_FILE,
    MAZE_FILE,
    *(f"{key}.wav" for key in SOUND_KEYS),
)

type Rgb = tuple[int, int, int]
type Point = tuple[int, int]


def _hex(value: str) -> Rgb:
    """Return the ``(r, g, b)`` of a ``#RRGGBB`` string."""
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


# --- the palette ------------------------------------------------------------------------------
# One coherent set: a dark green circuit board, green solder-mask walls with gold traces,
# a silver robot with a magenta visor and four bugs in violet, gold, azure and lime.

PCB: Final = "#06120F"  # the circuit board between the walls
WALL_FILL: Final = "#0E3626"
WALL_EDGE: Final = "#2FA36E"
WALL_LIT: Final = "#5FDDA0"
WALL_SHADE: Final = "#1D6B49"
TRACE: Final = "#8F6E27"
PAD: Final = "#D9AC45"
PAD_HOLE: Final = "#06120F"
DOOR: Final = "#FF8A3D"
WALL_FLASH: Final = "#E6FFF3"
DOT: Final = "#9DF4E4"
DOT_SHINE: Final = "#E9FFFB"
TEXT: Final = "#E8F2EE"
TEXT_ACCENT: Final = "#FF62D9"
TEXT_RED: Final = "#FF4F5E"
BUG_POINTS: Final = "#9DF4E4"
BONUS_POINTS: Final = "#FFD34D"

# --- pictures ---------------------------------------------------------------------------------


class Canvas:
    """A picture of opaque or transparent pixels held as plain Python values.

    Pixels are either an ``(r, g, b)`` colour or ``None`` (transparent); nothing is
    blended, so the saved PNG holds exactly these values.
    """

    def __init__(self, width: int, height: int) -> None:
        self._width = width
        self._height = height
        self._pixels: list[Rgb | None] = [None] * (width * height)

    @property
    def width(self) -> int:
        """Return the width in pixels."""
        return self._width

    @property
    def height(self) -> int:
        """Return the height in pixels."""
        return self._height

    def get(self, x: int, y: int) -> Rgb | None:
        """Return the pixel at ``(x, y)``; outside the canvas it is transparent."""
        if 0 <= x < self._width and 0 <= y < self._height:
            return self._pixels[y * self._width + x]
        return None

    def put(self, x: int, y: int, color: Rgb | None) -> None:
        """Set the pixel at ``(x, y)``; points outside the canvas are ignored."""
        if 0 <= x < self._width and 0 <= y < self._height:
            self._pixels[y * self._width + x] = color

    def paste(self, other: Canvas, left: int, top: int) -> None:
        """Copy the opaque pixels of ``other`` with its top-left corner at ``(left, top)``."""
        for y in range(other.height):
            for x in range(other.width):
                color = other.get(x, y)
                if color is not None:
                    self.put(left + x, top + y, color)

    def opaque(self) -> set[Point]:
        """Return the positions of every opaque pixel."""
        return {
            (index % self._width, index // self._width)
            for index, color in enumerate(self._pixels)
            if color is not None
        }

    def to_surface(self) -> pygame.Surface:
        """Return an RGBA surface with exactly these pixels."""
        data = bytearray()
        for color in self._pixels:
            data.extend((0, 0, 0, 0) if color is None else (*color, 255))
        return pygame.image.frombytes(bytes(data), (self._width, self._height), "RGBA")


def from_map(rows: Sequence[str], palette: Mapping[str, str]) -> Canvas:
    """Return a canvas drawn from a pixel map: one character per pixel, ``.`` is transparent."""
    canvas = Canvas(len(rows[0]), len(rows))
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key != ".":
                canvas.put(x, y, _hex(palette[key]))
    return canvas


def rotated(canvas: Canvas, turns: int) -> Canvas:
    """Return a square ``canvas`` turned ``turns`` quarter turns counter-clockwise."""
    size = canvas.width
    result = canvas
    for _ in range(turns % 4):
        source = result
        result = Canvas(size, size)
        for y in range(size):
            for x in range(size):
                result.put(y, size - 1 - x, source.get(x, y))
    return result


def mirrored(canvas: Canvas) -> Canvas:
    """Return ``canvas`` flipped left to right."""
    result = Canvas(canvas.width, canvas.height)
    for y in range(canvas.height):
        for x in range(canvas.width):
            result.put(canvas.width - 1 - x, y, canvas.get(x, y))
    return result


def fill_ellipse(canvas: Canvas, centre: Point, radii: Point, color: str) -> None:
    """Fill the pixels whose centres lie in an ellipse; all values in half pixels.

    ``centre`` and ``radii`` are doubled coordinates, so ``(16, 16)`` is the middle of
    a 16 px frame (between pixels 7 and 8) and a radius of 9 is 4.5 px.
    """
    cx, cy = centre
    rx, ry = radii
    rgb = _hex(color)
    for y in range(canvas.height):
        dy = 2 * y + 1 - cy
        for x in range(canvas.width):
            dx = 2 * x + 1 - cx
            if dx * dx * ry * ry + dy * dy * rx * rx <= rx * rx * ry * ry:
                canvas.put(x, y, rgb)


def draw_line(canvas: Canvas, points: Sequence[Point], color: str) -> None:
    """Draw 1 px lines through ``points`` (integer Bresenham steps)."""
    rgb = _hex(color)
    for (x0, y0), (x1, y1) in pairwise(points):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        error = dx + dy
        x, y = x0, y0
        while True:
            canvas.put(x, y, rgb)
            if (x, y) == (x1, y1):
                break
            doubled = 2 * error
            if doubled >= dy:
                error += dy
                x += sx
            if doubled <= dx:
                error += dx
                y += sy


def fill_triangle(canvas: Canvas, corners: tuple[Point, Point, Point], color: str) -> None:
    """Fill the pixels whose centres lie inside a triangle given in half pixels."""
    rgb = _hex(color)
    a, b, c = corners

    def side(point: Point, start: Point, end: Point) -> int:
        return (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (
            point[0] - start[0]
        )

    for y in range(canvas.height):
        for x in range(canvas.width):
            centre = (2 * x + 1, 2 * y + 1)
            signs = (side(centre, a, b), side(centre, b, c), side(centre, c, a))
            if all(value >= 0 for value in signs) or all(value <= 0 for value in signs):
                canvas.put(x, y, rgb)


def outline(canvas: Canvas, color: str) -> None:
    """Give every opaque shape a 1 px outline on its transparent side (4-neighbourhood)."""
    rgb = _hex(color)
    shape = canvas.opaque()
    for x, y in sorted(shape):
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in shape:
                canvas.put(nx, ny, rgb)


# Quarter turns counter-clockwise from the up-facing drawing to each direction.
_TURNS: Final = {Direction.UP: 0, Direction.LEFT: 1, Direction.DOWN: 2, Direction.RIGHT: 3}
_FRAME: Final = SPRITE_SIZE
_MID: Final = SPRITE_SIZE  # the middle of a frame in half pixels (between pixels 7 and 8)


def _frame() -> Canvas:
    return Canvas(_FRAME, _FRAME)


def _facing(up: Canvas, direction: Direction) -> Canvas:
    """Return an up-facing drawing turned to face ``direction``."""
    return rotated(up, _TURNS[direction])


# --- the player: a round maintenance robot seen from above --------------------------------------

_ROBOT: Final = {
    "k": "#121822",  # outline
    "S": "#E2E9F0",  # shell, lit
    "s": "#A9B6C4",  # shell
    "d": "#66758A",  # shell, shaded
    "W": "#FFFFFF",  # shine
    "V": "#FF3FCF",  # visor
    "v": "#B0208F",  # visor rim
    "E": "#FFFFFF",  # the visor's scanning glint
    "e": "#FFC2F2",  # the glint's soft edge
    "T": "#2C3440",  # tread
    "t": "#8794A6",  # tread cleat
    "a": "#8794A6",  # antenna
    "L": "#9CFF4A",  # antenna lamp
    "l": "#3E6A2A",  # antenna lamp, off
}
_SHELL_OUTER = 150  # squared half-pixel radius of the shell with its outline (about 6 px)
_SHELL_INNER = 104  # squared half-pixel radius of the shell (about 5 px)
_RING_INNER = 64  # squared half-pixel radius inside the lit ring of the death frames (4 px)
_LIT_LIMIT = -8  # half-pixel sum dx + dy below which the shell faces the light
_SHADE_LIMIT = 8
_CLEAT_PERIOD = 3  # tread rows between two cleats
_GLINT_ROW = 3
_GLINT_STEP = 2  # px the visor glint moves per frame


def _symmetric(halves: Sequence[str]) -> tuple[str, ...]:
    """Return full pixel-map rows from left halves mirrored onto the right."""
    return tuple(half + half[::-1] for half in halves)


# The robot facing up, in two layers around its round shell: the treads under it, the
# visor and the antenna lamp over it.
_ROBOT_UNDER: Final = _symmetric(
    (
        "........",
        "........",
        "........",
        "........",
        "........",
        "........",
        "kkk.....",
        "kTk.....",
        "kTk.....",
        "kTk.....",
        "kTk.....",
        "kTk.....",
        "kkk.....",
        "........",
        "........",
        "........",
    )
)
_ROBOT_OVER: Final = _symmetric(
    (
        "........",
        "........",
        ".....kvv",
        "...kvVVV",
        "..kvVVVV",
        "..kvvvvv",
        "........",
        "........",
        "........",
        "........",
        "........",
        "........",
        "........",
        ".......a",
        "......aL",
        "........",
    )
)


def _shell() -> Canvas:
    """Return the robot's round shell lit from the top left (the same for every direction)."""
    canvas = _frame()
    for y in range(_FRAME):
        for x in range(_FRAME):
            dx, dy = 2 * x + 1 - _MID, 2 * y + 1 - _MID
            distance = dx * dx + dy * dy
            if distance <= _SHELL_INNER:
                tone = dx + dy
                key = "s"
                if tone < _LIT_LIMIT:
                    key = "S"
                elif tone > _SHADE_LIMIT:
                    key = "d"
                canvas.put(x, y, _hex(_ROBOT[key]))
            elif distance <= _SHELL_OUTER:
                canvas.put(x, y, _hex(_ROBOT["k"]))
    canvas.put(5, 6, _hex(_ROBOT["W"]))
    canvas.put(6, 5, _hex(_ROBOT["W"]))
    return canvas


def _robot_layers(frame: int, powered: bool = True) -> tuple[Canvas, Canvas]:
    """Return the up-facing treads and visor layers of one frame.

    Every frame moves the tread cleats one row and the visor glint two pixels; the
    antenna lamp blinks off on the middle frame. Unpowered, the visor and lamp are dark.
    """
    under = [
        row.replace("T", "t") if (y + frame) % _CLEAT_PERIOD == 0 else row
        for y, row in enumerate(_ROBOT_UNDER)
    ]
    over = list(_ROBOT_OVER)
    if powered:
        glint = 5 + _GLINT_STEP * frame
        row = over[_GLINT_ROW]
        over[_GLINT_ROW] = row[:glint] + "Ee" + row[glint + 2 :]
        if frame == 1:
            over = [line.replace("L", "l") for line in over]
    else:
        dark = str.maketrans({"V": "v", "v": "k", "L": "l"})
        over = [line.translate(dark) for line in over]
    return from_map(under, _ROBOT), from_map(over, _ROBOT)


def _robot_facing(direction: Direction, frame: int, powered: bool = True) -> Canvas:
    under, over = _robot_layers(frame, powered)
    canvas = _frame()
    canvas.paste(_facing(under, direction), 0, 0)
    canvas.paste(_shell(), 0, 0)
    canvas.paste(_facing(over, direction), 0, 0)
    return canvas


def robot(direction: Direction, frame: int) -> Canvas:
    """Return one movement frame of the robot facing ``direction``."""
    return _robot_facing(direction, frame)


def robot_round() -> Canvas:
    """Return the robot waiting for its round: facing left (where it sets off), powered down."""
    return _robot_facing(Direction.LEFT, 0, powered=False)


def _robot_ring(visor: str) -> Canvas:
    """Return the shell with a lit ring all round it, facing no direction in particular."""
    canvas = _shell()
    for y in range(_FRAME):
        for x in range(_FRAME):
            dx, dy = 2 * x + 1 - _MID, 2 * y + 1 - _MID
            if _RING_INNER < dx * dx + dy * dy <= _SHELL_INNER:
                canvas.put(x, y, _hex(visor))
    for x, y in ((7, 7), (8, 7), (7, 8), (8, 8)):
        canvas.put(x, y, _hex(_ROBOT["L"]))
    return canvas


# The death: the visor flashes an alarm, the shell glitches, cracks, bursts into pixels
# that spread out and fade to sparks, then a puff of smoke, then nothing.
_SPARK: Final = "#FFF6B0"
_SPARK_HOT: Final = "#FFFFFF"
_ALARM: Final = "#FF4F5E"
_SMOKE: Final = "#55606E"
_SMOKE_LIGHT: Final = "#8893A0"


def _shifted_rows(canvas: Canvas, shifts: Mapping[int, int]) -> Canvas:
    result = _frame()
    for y in range(_FRAME):
        shift = shifts.get(y, 0)
        for x in range(_FRAME):
            result.put(x + shift, y, canvas.get(x, y))
    return result


def _cracked(canvas: Canvas, gap: int) -> Canvas:
    """Return ``canvas`` split into four quarters pushed ``gap`` px apart."""
    result = _frame()
    half = _FRAME // 2
    for y in range(_FRAME):
        for x in range(_FRAME):
            color = canvas.get(x, y)
            if color is None:
                continue
            nx = x - gap if x < half else x + gap
            ny = y - gap if y < half else y + gap
            result.put(nx, ny, color)
    return result


def _scattered(canvas: Canvas, scale: int, keep: Callable[[int, int], bool]) -> Canvas:
    """Return the kept pixels of ``canvas`` pushed out from the middle by ``scale`` quarters."""
    result = _frame()
    for y in range(_FRAME):
        for x in range(_FRAME):
            color = canvas.get(x, y)
            if color is None or not keep(x, y):
                continue
            dx, dy = 2 * x + 1 - _MID, 2 * y + 1 - _MID
            nx = (_MID + dx * scale // 4 - 1) // 2
            ny = (_MID + dy * scale // 4 - 1) // 2
            result.put(nx, ny, color)
    return result


def _sparks(canvas: Canvas, points: Iterable[Point], color: str = _SPARK) -> Canvas:
    for x, y in points:
        canvas.put(x, y, _hex(color))
    return canvas


_SMOKE_PUFF: Final = (
    "................",
    "................",
    "................",
    "................",
    "......l.........",
    ".....lsl..l.....",
    "......ls.lsl....",
    ".......lssl.....",
    "......lsssl.....",
    ".......sss......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
)


def robot_death() -> tuple[Canvas, ...]:
    """Return the 11 death frames: alarm, glitch, crack, burst, sparks, smoke, gone."""
    alarm = _robot_ring(_ALARM)
    glitch_a = _shifted_rows(alarm, {4: 1, 5: 1, 9: -1, 10: -1})
    glitch_b = _shifted_rows(alarm, {3: -2, 6: 2, 7: 2, 11: -1, 12: 1})
    burst = _robot_ring(_ROBOT["V"])
    frames = [
        _sparks(alarm, ((1, 3), (14, 12))),
        _sparks(glitch_a, ((0, 6), (15, 4), (2, 13))),
        _sparks(glitch_b, ((1, 1), (14, 14), (13, 2))),
        _sparks(_cracked(alarm, 1), ((0, 8), (15, 7))),
        _sparks(_cracked(burst, 2), ((7, 0), (8, 15)), _SPARK_HOT),
        _scattered(burst, 6, lambda x, y: (x + y) % 2 == 0),
        _scattered(burst, 8, lambda x, y: (x + 2 * y) % 3 == 0),
        _sparks(_scattered(burst, 10, lambda x, y: (3 * x + y) % 5 == 0), ((7, 7),)),
        _sparks(_frame(), ((2, 2), (13, 3), (1, 12), (14, 13), (7, 0))),
        from_map(_SMOKE_PUFF, {"s": _SMOKE, "l": _SMOKE_LIGHT}),
        _frame(),
    ]
    return tuple(frames)


# --- the bugs ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BugColors:
    """The four shades and the outline of one bug."""

    main: str
    light: str
    dark: str
    line: str
    outline: str


_EYE: Final = "#FF2E4D"  # every glitch bug has red LED eyes
BUG_COLORS: Final = {
    GhostId.CHASER: BugColors("#A86BFF", "#D6BBFF", "#6B3BC9", "#7D4FE0", "#22103F"),
    GhostId.AMBUSHER: BugColors("#F7C331", "#FFEA9E", "#B07C0C", "#C8920F", "#3A2805"),
    GhostId.FLANKER: BugColors("#4DA8FF", "#BCE0FF", "#2367C7", "#3685E6", "#0B2344"),
    GhostId.SHY: BugColors("#97E23A", "#D9FF92", "#56951A", "#6DB424", "#1A3307"),
}


# Left legs of the spider (hip, knee, foot) in its two walking poses; the right legs
# mirror the other pose, so the legs on both sides step in turn.
_SPIDER_LEGS: Final = (
    (
        ((5, 4), (3, 2), (2, 0)),
        ((5, 5), (2, 4), (0, 3)),
        ((5, 6), (2, 7), (0, 9)),
        ((6, 7), (3, 10), (2, 13)),
    ),
    (
        ((5, 4), (4, 1), (3, 0)),
        ((5, 5), (2, 5), (0, 5)),
        ((5, 6), (2, 8), (1, 10)),
        ((6, 7), (3, 11), (3, 14)),
    ),
)
_ERROR_MARK: Final = ((6, 9), (9, 9), (7, 10), (8, 10), (7, 11), (8, 11), (6, 12), (9, 12))


def _spider(frame: int, colors: BugColors) -> Canvas:
    """Return the up-facing spider: small head, round abdomen with a cross, eight legs."""
    canvas = _frame()
    for side, pose in ((1, frame), (-1, 1 - frame)):
        for leg in _SPIDER_LEGS[pose]:
            points = [(x if side > 0 else _FRAME - 1 - x, y) for x, y in leg]
            draw_line(canvas, points, colors.main)
    body = _frame()
    fill_ellipse(body, (_MID, 21), (8, 7), colors.main)
    fill_ellipse(body, (_MID, 10), (4, 4), colors.dark)
    outline(body, colors.outline)
    canvas.paste(body, 0, 0)
    for x, y in ((7, 8), (8, 8), (5, 10), (10, 10)):
        canvas.put(x, y, _hex(colors.light))
    for x, y in _ERROR_MARK:
        canvas.put(x, y, _hex(colors.light))
    for x, y in ((7, 3), (8, 3), (6, 4), (9, 4)):
        canvas.put(x, y, _hex(_EYE))
    return canvas


def _beetle(frame: int, colors: BugColors) -> Canvas:
    """Return the up-facing beetle: oval shell with a circuit pattern, antennae, short legs."""
    canvas = _frame()
    wiggle = frame
    for points in (
        ((6, 2), (5, 1 - wiggle), (4, 0)),
        ((6, 9), (2, 8 + wiggle), (1, 9 + wiggle)),
        ((6, 12), (2, 13 - wiggle), (1, 14)),
        ((6, 6), (2, 5 - wiggle), (1, 4)),
    ):
        draw_line(canvas, points, colors.line)
        draw_line(canvas, [(15 - x, y) for x, y in points], colors.line)
    body = _frame()
    fill_ellipse(body, (_MID, 19), (11, 11), colors.main)
    fill_ellipse(body, (_MID, 8), (7, 4), colors.dark)
    fill_ellipse(body, (_MID, 4), (4, 3), colors.dark)
    outline(body, colors.outline)
    canvas.paste(body, 0, 0)
    for y in range(6, 15):
        canvas.put(7, y, _hex(colors.dark))
        canvas.put(8, y, _hex(colors.dark))
    for x, y in ((4, 9), (5, 9), (5, 10), (5, 11), (10, 9), (11, 9), (10, 10), (10, 11)):
        canvas.put(x, y, _hex(colors.light))
    for x, y in ((4, 12), (11, 12)):
        canvas.put(x, y, _hex(colors.light))
    for x, y in ((6, 2), (9, 2)):
        canvas.put(x, y, _hex(_EYE))
    return canvas


def _moth(frame: int, colors: BugColors) -> Canvas:
    """Return the up-facing moth: slim body and two pairs of wings that flap."""
    canvas = _frame()
    if frame == 0:
        fore = ((12, 9), (0, 5), (2, 19))
        hind = ((12, 18), (3, 21), (9, 29))
    else:
        fore = ((12, 9), (4, 1), (4, 17))
        hind = ((12, 18), (6, 19), (10, 27))
    wings = _frame()
    for corners in (fore, hind):
        fill_triangle(wings, corners, colors.main)
    wings.paste(mirrored(wings), 0, 0)
    outline(wings, colors.outline)
    canvas.paste(wings, 0, 0)
    for x, y in ((4, 6), (11, 6), (3, 7), (12, 7)) if frame == 0 else ((4, 4), (11, 4)):
        canvas.put(x, y, _hex(colors.light))
    body = _frame()
    fill_ellipse(body, (_MID, 18), (3, 11), colors.dark)
    fill_ellipse(body, (_MID, 7), (4, 3), colors.dark)
    outline(body, colors.outline)
    canvas.paste(body, 0, 0)
    draw_line(canvas, ((7, 2), (5, 0)), colors.light)
    draw_line(canvas, ((8, 2), (10, 0)), colors.light)
    for x, y in ((6, 3), (9, 3)):
        canvas.put(x, y, _hex(_EYE))
    return canvas


_SEGMENT_ROWS: Final = (15, 21, 27)  # half-pixel centre rows of the three body segments
_SEGMENT_SWAY: Final = ((1, 0, -1), (-1, 0, 1))  # px each segment sways, per frame


def _centipede(frame: int, colors: BugColors) -> Canvas:
    """Return the up-facing centipede: a head and three segments that sway, legs on each."""
    canvas = _frame()
    sway = _SEGMENT_SWAY[frame]
    for index, (cy, shift) in enumerate(zip(_SEGMENT_ROWS, sway, strict=True)):
        y = cy // 2
        tilt = 1 if (index + frame) % 2 else -1
        left, right = 3 + shift, 12 + shift
        draw_line(canvas, ((left + 1, y), (left - 1, y + tilt)), colors.light)
        draw_line(canvas, ((right - 1, y), (right + 1, y + tilt)), colors.light)
    body = _frame()
    for cy, shift in zip(reversed(_SEGMENT_ROWS), reversed(sway), strict=True):
        fill_ellipse(body, (_MID + 2 * shift, cy), (7, 4), colors.main)
    fill_ellipse(body, (_MID, 7), (8, 5), colors.dark)
    outline(body, colors.outline)
    canvas.paste(body, 0, 0)
    for cy, shift in zip(_SEGMENT_ROWS, sway, strict=True):
        y = cy // 2
        for x in (6 + shift, 7 + shift, 8 + shift, 9 + shift):
            canvas.put(x, y - 1, _hex(colors.light))
    draw_line(canvas, ((6, 1), (5, 0)), colors.light)
    draw_line(canvas, ((9, 1), (10, 0)), colors.light)
    for x, y in ((6, 3), (9, 3)):
        canvas.put(x, y, _hex(_EYE))
    return canvas


_BUG_DRAWINGS: Final[dict[GhostId, Callable[[int, BugColors], Canvas]]] = {
    GhostId.CHASER: _spider,
    GhostId.AMBUSHER: _beetle,
    GhostId.FLANKER: _moth,
    GhostId.SHY: _centipede,
}


def bug(ghost: GhostId, direction: Direction, frame: int) -> Canvas:
    """Return one movement frame of ``ghost``'s bug facing ``direction``."""
    return _facing(_BUG_DRAWINGS[ghost](frame, BUG_COLORS[ghost]), direction)


# The frightened bug curls into a corrupted data block with a torn scan line; near the
# end of the fright the block blinks in alarm colours. The eaten bug flies home as a
# small spark with a tail.
_FRIGHT_MAPS: Final = (
    (
        "................",
        "................",
        "...kkkkkkkkkk...",
        "..kbbbbbbbbbbk..",
        "..kbaaaaanaaak..",
        "..kbaaaaaaaaak..",
        "..kbaWWaaWWaak..",
        "..kbaWWaaWWaak..",
        "..kbanaaaaaaak..",
        "..kbaaaaaaanak..",
        "...kssssssssssk.",
        "..kbaaanaaaaak..",
        "..kcccccccccck..",
        "...kkkkkkkkkk...",
        "................",
        "................",
    ),
    (
        "................",
        "................",
        "...kkkkkkkkkk...",
        "..kbbbbbbbbbbk..",
        ".kssssssssssk...",
        "..kbaaaanaaaak..",
        "..kbaWWaaWWaak..",
        "..kbaWWaaWWaak..",
        "..kbaaaaaaanak..",
        "..kbanaaaaaaak..",
        "..kbaaaaaaaaak..",
        "..kbaaaaanaaak..",
        "..kcccccccccck..",
        "...kkkkkkkkkk...",
        "................",
        "................",
    ),
)
_FRIGHT: Final = {
    "k": "#2A3040",
    "b": "#C9D1DE",
    "a": "#8E98AE",
    "n": "#B9C3D2",
    "c": "#5F687D",
    "s": "#E6EBF2",
    "W": "#FFFFFF",
}
_FLASH: Final = {
    "k": "#4A0A18",
    "b": "#FFC2CE",
    "a": "#FF5C7A",
    "n": "#FF9AAD",
    "c": "#C2304E",
    "s": "#FFE6EB",
    "W": "#4A0A18",
}


def fright_block(frame: int, colors: Mapping[str, str]) -> Canvas:
    """Return a frame of the frightened data block in ``colors``."""
    return from_map(_FRIGHT_MAPS[frame], colors)


_SPARK_CORE: Final = {"w": "#FFFFFF", "g": "#D8B8FF", "v": "#9A6BFF", "d": "#5A3BA8"}
_HOMING_UP: Final = (
    (
        "................",
        "................",
        "................",
        ".......ww.......",
        "......gwwg......",
        ".....gwwwwg.....",
        "......gwwg......",
        ".......gg.......",
        ".......vv.......",
        ".......vv.......",
        "........d.......",
        ".......d........",
        "................",
        "................",
        "................",
        "................",
    ),
    (
        "................",
        "................",
        "................",
        ".......ww.......",
        "......gwwg......",
        ".....gwwwwg.....",
        "......gwwg......",
        ".......gg.......",
        ".......vv.......",
        "........v.......",
        ".......d........",
        "........d.......",
        ".......d........",
        "................",
        "................",
        "................",
    ),
)


def homing_spark(direction: Direction, frame: int) -> Canvas:
    """Return the eaten bug flying home: a spark pointing where it goes."""
    return _facing(from_map(_HOMING_UP[frame], _SPARK_CORE), direction)


# --- bonus items: eight original electronic parts --------------------------------------------

_PART_COLORS: Final = {
    "k": "#11161E",
    "s": "#C9D2DC",
    "S": "#F2F6FA",
    "g": "#7E8A99",
    "R": "#FF4A5E",
    "r": "#B9203A",
    "W": "#FFFFFF",
    "p": "#FFB1BD",
    "B": "#7A63FF",
    "b": "#4B39C2",
    "L": "#D9D2FF",
    "t": "#E8C792",
    "T": "#B8955D",
    "1": "#E2403A",
    "2": "#8A55FF",
    "3": "#FFC93C",
    "O": "#FF9A2E",
    "o": "#C2620E",
    "C": "#2C323D",
    "c": "#4A5465",
    "F": "#2E6BFF",
    "f": "#1C45B8",
    "y": "#FFE07A",
    "Y": "#D9A92E",
    "M": "#FF5ACD",
    "m": "#B02A8E",
    "n": "#FFC2EE",
}
_PARTS: Final[dict[BonusKind, tuple[str, ...]]] = {
    BonusKind.CHERRY: (  # a red light-emitting diode
        "................",
        "................",
        "......kkkk......",
        ".....kRRRRk.....",
        "....kRWpRRRk....",
        "....kRWRRRrk....",
        "....kRpRRRrk....",
        "....kRRRRRrk....",
        "...kkkkkkkkkk...",
        "...krrrrrrrrk...",
        "...kkkkkkkkkk...",
        "......s..s......",
        "......s..s......",
        "......s...s.....",
        "......s...s.....",
        "................",
    ),
    BonusKind.STRAWBERRY: (  # an electrolytic capacitor
        "................",
        "....kkkkkkkk....",
        "...kSSSSSSSSk...",
        "...ksgsgsgssk...",
        "...kBBBBBLBBk...",
        "...kBBBBBLBBk...",
        "...kBBBBBbBBk...",
        "...kBBBBBLBBk...",
        "...kBBBBBLBBk...",
        "...kBBBBBbBBk...",
        "...kbbbbbLbbk...",
        "....kkkkkkkk....",
        "......s..s......",
        "......s..s......",
        "......s..s......",
        "................",
    ),
    BonusKind.PEACH: (  # a resistor with colour bands
        "................",
        "................",
        "................",
        "................",
        "...kkk....kkk...",
        "..kttTkkkktttk..",
        "..kt1tt2tt3ttk..",
        "sskt1tt2tt3ttkss",
        "sskT1TT2TT3TTkss",
        "..kT1TT2TT3TTk..",
        "..kTTTkkkkTTTk..",
        "...kkk....kkk...",
        "................",
        "................",
        "................",
        "................",
    ),
    BonusKind.APPLE: (  # a battery cell
        "................",
        "......kkkk......",
        "......ksSk......",
        "....kkkkkkkk....",
        "....ksSSSSgk....",
        "....kOOOOOok....",
        "....kOOWOOok....",
        "....kOWWWOok....",
        "....kOOWOOok....",
        "....kOOOOOok....",
        "....kkkkkkkk....",
        "....kCCCCCCk....",
        "....kCcWWccC....",
        "....kCCCCCCk....",
        "....kkkkkkkk....",
        "................",
    ),
    BonusKind.GRAPES: (  # a microchip
        "................",
        "................",
        "....kkkkkkkk....",
        "..sskcccccckss..",
        "....kCWCCCCk....",
        "..sskCCCCCCkss..",
        "....kCCCCCCk....",
        "..sskCCsCsCkss..",
        "....kCCCCCCk....",
        "..sskCCCCCCkss..",
        "....kCCCCCCk....",
        "..sskCCCCCCkss..",
        "....kkkkkkkk....",
        "................",
        "................",
        "................",
    ),
    BonusKind.STARSHIP: (  # a floppy disk
        "................",
        "..kkkkkkkkkkk...",
        "..kFFsssssFFfk..",
        "..kFFsCssSFFFk..",
        "..kFFsCssSFFFk..",
        "..kFFsssssFFFk..",
        "..kFFFFFFFFFFk..",
        "..kFWWWWWWWWFk..",
        "..kFWyyyyyyWFk..",
        "..kFWWWWWWWWFk..",
        "..kFWyyyyWWWFk..",
        "..kFWWWWWWWWFk..",
        "..kffffffffffk..",
        "..kkkkkkkkkkkk..",
        "................",
        "................",
    ),
    BonusKind.BELL: (  # a gear wheel
        "................",
        "......kkkk......",
        "..kk..kssk..kk..",
        "..kskkkSskkksk..",
        "..kkSSSSsssgkk..",
        "...kSSskksggk...",
        ".kkkSskYYkggkkk.",
        ".ksSSskYYksgggk.",
        ".kssSskYYksggsk.",
        ".kkksgkYYkggkkk.",
        "...ksggkkgggk...",
        "..kksgggggggkk..",
        "..kskkkgskkksk..",
        "..kk..kgsk..kk..",
        "......kkkk......",
        "................",
    ),
    BonusKind.KEY: (  # a quartz crystal
        "................",
        ".......kk.......",
        "......knMk......",
        ".....knnMMk.....",
        "....knWnMMmk....",
        "....knnnMMmk....",
        "....knnnMmmk....",
        "....kMnMMmmk....",
        "....kMMMMmmk....",
        "....kMMMmmmk....",
        "....kMMMmmmk....",
        ".....kMMmmk.....",
        "......kMmk......",
        ".......kk.......",
        "................",
        "................",
    ),
}


def bonus_part(kind: BonusKind) -> Canvas:
    """Return the collectible part shown for bonus ``kind``."""
    return from_map(_PARTS[kind], _PART_COLORS)


# --- score pop-ups: small seven-segment digits ------------------------------------------------

# Joined segments in a 4 x 7 cell; a corner where two lit segments meet is rounded off.
_SEGMENT_PIXELS: Final = {
    "a": ((0, 0), (1, 0), (2, 0), (3, 0)),
    "b": ((3, 0), (3, 1), (3, 2), (3, 3)),
    "c": ((3, 3), (3, 4), (3, 5), (3, 6)),
    "d": ((0, 6), (1, 6), (2, 6), (3, 6)),
    "e": ((0, 3), (0, 4), (0, 5), (0, 6)),
    "f": ((0, 0), (0, 1), (0, 2), (0, 3)),
    "g": ((0, 3), (1, 3), (2, 3), (3, 3)),
}
_ROUNDED_CORNERS: Final = {(0, 0): "af", (3, 0): "ab", (0, 6): "de", (3, 6): "cd"}
_DIGIT_SEGMENTS: Final = {
    "0": "abcdef",
    "1": "bc",
    "2": "abdeg",
    "3": "abcdg",
    "4": "bcfg",
    "5": "acdfg",
    "6": "acdefg",
    "7": "abc",
    "8": "abcdefg",
    "9": "abcdfg",
}
_DIGIT_HEIGHT: Final = 7
_DIGIT_GAP: Final = 1
_NARROW: Final = "1"  # drawn as its single right-hand column, one pixel wide


def _digit_pixels(char: str) -> list[Point]:
    lit = _DIGIT_SEGMENTS[char]
    pixels = {pixel for segment in lit for pixel in _SEGMENT_PIXELS[segment]}
    for corner, pair in _ROUNDED_CORNERS.items():
        if all(segment in lit for segment in pair):
            pixels.discard(corner)
    if char == _NARROW:
        return sorted((0, y) for _, y in pixels)
    return sorted(pixels)


def draw_number(canvas: Canvas, text: str, left: int, top: int, color: str) -> int:
    """Draw ``text`` in seven-segment digits and return its width in pixels."""
    rgb = _hex(color)
    x0 = left
    for char in text:
        pixels = _digit_pixels(char)
        for x, y in pixels:
            canvas.put(x0 + x, top + y, rgb)
        x0 += 1 + max(x for x, _ in pixels) + _DIGIT_GAP
    return x0 - left - _DIGIT_GAP


# --- pellets ---------------------------------------------------------------------------------

_PELLET_COLORS: Final = {"d": DOT, "w": DOT_SHINE, "c": "#2FD1B8", "C": "#7FF2DC", "W": "#FFFFFF"}
_DOT_MAP: Final = (
    "........",
    "........",
    "........",
    "...wd...",
    "...dd...",
    "........",
    "........",
    "........",
)
_ENERGIZER_MAP: Final = (
    "...cc...",
    "...CC...",
    "..cWWc..",
    "cCWWWWCc",
    "cCWWWWCc",
    "..cWWc..",
    "...CC...",
    "...cc...",
)

# --- the font ----------------------------------------------------------------------------------

CHARSET: Final = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!-./:" '
_GLYPH = TILE_SIZE
_FONT_COLUMNS = 16
# An original squared techno face: 2 px stems, 1 px bars, cut corners. 7 x 7 in an 8 x 8 cell.
_GLYPHS: Final[dict[str, tuple[str, ...]]] = {
    "A": (".#####.", "##...##", "##...##", "#######", "##...##", "##...##", "##...##"),
    "B": ("######.", "##...##", "##...##", "######.", "##...##", "##...##", "######."),
    "C": (".######", "##.....", "##.....", "##.....", "##.....", "##.....", ".######"),
    "D": ("#####..", "##..##.", "##...##", "##...##", "##...##", "##..##.", "#####.."),
    "E": ("#######", "##.....", "##.....", "######.", "##.....", "##.....", "#######"),
    "F": ("#######", "##.....", "##.....", "######.", "##.....", "##.....", "##....."),
    "G": (".######", "##.....", "##.....", "##.####", "##...##", "##...##", ".#####."),
    "H": ("##...##", "##...##", "##...##", "#######", "##...##", "##...##", "##...##"),
    "I": ("######.", "..##...", "..##...", "..##...", "..##...", "..##...", "######."),
    "J": (".....##", ".....##", ".....##", ".....##", "##...##", "##...##", ".#####."),
    "K": ("##...##", "##..##.", "##.##..", "####...", "##.##..", "##..##.", "##...##"),
    "L": ("##.....", "##.....", "##.....", "##.....", "##.....", "##.....", "#######"),
    "M": ("##...##", "###.###", "#######", "##.#.##", "##...##", "##...##", "##...##"),
    "N": ("##...##", "###..##", "####.##", "##.####", "##..###", "##...##", "##...##"),
    "O": (".#####.", "##...##", "##...##", "##...##", "##...##", "##...##", ".#####."),
    "P": ("######.", "##...##", "##...##", "######.", "##.....", "##.....", "##....."),
    "Q": (".#####.", "##...##", "##...##", "##...##", "##.#.##", "##..##.", ".###.##"),
    "R": ("######.", "##...##", "##...##", "######.", "##.##..", "##..##.", "##...##"),
    "S": (".######", "##.....", "##.....", ".#####.", ".....##", ".....##", "######."),
    "T": ("######.", "..##...", "..##...", "..##...", "..##...", "..##...", "..##..."),
    "U": ("##...##", "##...##", "##...##", "##...##", "##...##", "##...##", ".#####."),
    "V": ("##...##", "##...##", "##...##", "##...##", ".##.##.", "..###..", "...#..."),
    "W": ("##...##", "##...##", "##...##", "##.#.##", "#######", "###.###", "##...##"),
    "X": ("##...##", ".##.##.", "..###..", "...#...", "..###..", ".##.##.", "##...##"),
    "Y": ("##..##.", "##..##.", ".####..", "..##...", "..##...", "..##...", "..##..."),
    "Z": ("#######", "....##.", "...##..", "..##...", ".##....", "##.....", "#######"),
    "0": (".#####.", "##...##", "##..###", "##.#.##", "###..##", "##...##", ".#####."),
    "1": ("..##...", ".###...", "..##...", "..##...", "..##...", "..##...", "######."),
    "2": (".#####.", "##...##", ".....##", "..####.", ".##....", "##.....", "#######"),
    "3": ("######.", ".....##", ".....##", "..####.", ".....##", ".....##", "######."),
    "4": ("...###.", "..####.", ".##.##.", "##..##.", "#######", "....##.", "....##."),
    "5": ("#######", "##.....", "######.", ".....##", ".....##", "##...##", ".#####."),
    "6": (".#####.", "##.....", "##.....", "######.", "##...##", "##...##", ".#####."),
    "7": ("#######", ".....##", "....##.", "...##..", "..##...", "..##...", "..##..."),
    "8": (".#####.", "##...##", "##...##", ".#####.", "##...##", "##...##", ".#####."),
    "9": (".#####.", "##...##", "##...##", ".######", ".....##", ".....##", ".#####."),
    "!": ("..##...", "..##...", "..##...", "..##...", "..##...", ".......", "..##..."),
    "-": (".......", ".......", ".......", ".#####.", ".......", ".......", "......."),
    ".": (".......", ".......", ".......", ".......", ".......", "..##...", "..##..."),
    "/": (".....##", "....##.", "...##..", "..##...", ".##....", "##.....", "#......"),
    ":": (".......", "..##...", "..##...", ".......", "..##...", "..##...", "......."),
    '"': (".##.##.", ".##.##.", ".......", ".......", ".......", ".......", "......."),
    " ": (".......",) * 7,
}


def font_sheet() -> Canvas:
    """Return the white-on-transparent font sheet, 16 glyphs per row in ``CHARSET`` order."""
    rows = -(-len(CHARSET) // _FONT_COLUMNS)
    canvas = Canvas(_FONT_COLUMNS * _GLYPH, rows * _GLYPH)
    white = _hex("#FFFFFF")
    for index, char in enumerate(CHARSET):
        left, top = (index % _FONT_COLUMNS) * _GLYPH, (index // _FONT_COLUMNS) * _GLYPH
        for y, row in enumerate(_GLYPHS[char]):
            for x, mark in enumerate(row):
                if mark == "#":
                    canvas.put(left + x, top + y, white)
    return canvas


# --- the maze ----------------------------------------------------------------------------------

_INSET = 3  # px of corridor margin inside a wall tile next to an open tile
_HOUSE_INSET = 1  # px of margin inside a wall tile next to the floor of the bugs' house
_CONVEX_CUT = 3  # 45 degree cut on the wall's outer corners, in px
_CONCAVE_CUT = 3  # a corridor's outer corner keeps pixels with offsets summing below this
_MAZE_ROWS = len(
    files("pacman.data").joinpath("maze_classic.txt").read_text(encoding="utf-8").splitlines()
)
_NEIGHBOURS: Final = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))


def _is_open(maze: Maze, col: int, row: int) -> bool:
    return maze.tile_type(TilePos(col, row)) is not TileType.WALL


def _margin(maze: Maze, col: int, row: int) -> int | None:
    """Return the px of margin a wall keeps next to tile ``(col, row)``, or None for no margin.

    Walls and the door get no margin: the house wall runs right up to the door bar.
    """
    kind = maze.tile_type(TilePos(col, row))
    if kind in (TileType.WALL, TileType.DOOR):
        return None
    return _HOUSE_INSET if kind is TileType.HOUSE else _INSET


def _in_wall_shape(maze: Maze, col: int, row: int, i: int, j: int) -> bool:
    """Return whether pixel ``(i, j)`` of wall tile ``(col, row)`` belongs to the wall shape.

    The shape keeps a margin next to open tiles, with 45 degree cuts on its outer
    corners and on the corridors' outer corners.
    """
    last = TILE_SIZE - 1
    margin = {(dc, dr): _margin(maze, col + dc, row + dr) for dc, dr in _NEIGHBOURS}
    # Distance in px from this pixel to the tile edge facing each side.
    edge = {(-1, 0): i, (1, 0): last - i, (0, -1): j, (0, 1): last - j}
    for side, distance in edge.items():
        keep = margin[side]
        if keep is not None and distance < keep:
            return False
    for dc in (-1, 1):
        for dr in (-1, 1):
            across, along = edge[(dc, 0)], edge[(0, dr)]
            beside, ahead, corner = margin[(dc, 0)], margin[(0, dr)], margin[(dc, dr)]
            if beside is not None and ahead is not None:
                if (across - beside) + (along - ahead) < _CONVEX_CUT:
                    return False
            elif (
                corner is not None
                and beside is None
                and ahead is None
                and across < corner
                and along < corner
                and across + along < _CONCAVE_CUT
            ):
                return False
    return True


def _wall_shape(maze: Maze) -> set[Point]:
    shape: set[Point] = set()
    for row in range(MAZE_ROW_OFFSET, MAZE_ROW_OFFSET + _MAZE_ROWS):
        for col in range(SCREEN_COLS):
            if _is_open(maze, col, row):
                continue
            for j in range(TILE_SIZE):
                for i in range(TILE_SIZE):
                    if _in_wall_shape(maze, col, row, i, j):
                        shape.add((col * TILE_SIZE + i, row * TILE_SIZE + j))
    return shape


# Zhang-Suen thinning only removes a point with 2 to 6 of its eight neighbours set.
_THIN_MIN = 2
_THIN_MAX = 6
_STRAIGHT = 2  # trace links of a node in the middle of a straight trace or a bend; no pad


def _wall_nodes(maze: Maze) -> set[Point]:
    """Return the tile corners deep inside walls: all four tiles around them are visible walls."""
    nodes: set[Point] = set()
    for row in range(MAZE_ROW_OFFSET + 1, MAZE_ROW_OFFSET + _MAZE_ROWS):
        for col in range(1, SCREEN_COLS):
            if not any(
                _is_open(maze, col + dc, row + dr)
                for dc, dr in ((-1, -1), (0, -1), (-1, 0), (0, 0))
            ):
                nodes.add((col, row))
    return nodes


def _thin(nodes: set[Point]) -> set[Point]:
    """Return the centre lines of ``nodes`` by Zhang-Suen thinning on the corner grid."""
    points = set(nodes)

    def ring(col: int, row: int) -> list[bool]:
        order = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
        return [(col + dc, row + dr) in points for dc, dr in order]

    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            removable = []
            for col, row in sorted(points):
                around = ring(col, row)
                count = sum(around)
                flips = sum(
                    1 for a, b in zip(around, around[1:] + around[:1], strict=True) if not a and b
                )
                north, east, south, west = around[0], around[2], around[4], around[6]
                if step == 0:
                    keeps = (north and east and south) or (east and south and west)
                else:
                    keeps = (north and east and west) or (north and south and west)
                if _THIN_MIN <= count <= _THIN_MAX and flips == 1 and not keeps:
                    removable.append((col, row))
            if removable:
                points.difference_update(removable)
                changed = True
    return points


def _trace_pixels(nodes: set[Point]) -> tuple[set[Point], set[Point]]:
    """Return the 2 px trace pixels joining neighbouring nodes and the nodes that get a pad."""
    traces: set[Point] = set()
    degree: dict[Point, int] = {}
    for col, row in nodes:
        x, y = col * TILE_SIZE, row * TILE_SIZE
        for dc, dr in ((1, 0), (0, 1)):
            if (col + dc, row + dr) in nodes:
                degree[(col, row)] = degree.get((col, row), 0) + 1
                degree[(col + dc, row + dr)] = degree.get((col + dc, row + dr), 0) + 1
                for step in range(-1, TILE_SIZE + 1):
                    for thick in (-1, 0):
                        traces.add((x + step, y + thick) if dc else (x + thick, y + step))
    pads = {node for node in nodes if degree.get(node, 0) != _STRAIGHT}
    return traces, pads


def _house_walls(maze: Maze) -> set[Point]:
    """Return the wall tiles that touch the bugs' house floor or its door."""
    house = {TileType.HOUSE, TileType.DOOR}
    return {
        (col, row)
        for row in range(MAZE_ROW_OFFSET, MAZE_ROW_OFFSET + _MAZE_ROWS)
        for col in range(SCREEN_COLS)
        if not _is_open(maze, col, row)
        and any(maze.tile_type(TilePos(col + dc, row + dr)) in house for dc, dr in _NEIGHBOURS)
    }


def maze_art(maze: Maze) -> Canvas:
    """Return ``maze.png``: solder-mask walls with a lit rim and gold traces and pads.

    The house wall is too thin for the dark solder mask, so it is a solid lit bar.
    """
    canvas = Canvas(SCREEN_WIDTH, SCREEN_HEIGHT)
    shape = _wall_shape(maze)
    house = _house_walls(maze)
    top, bottom = MAZE_ROW_OFFSET * TILE_SIZE, (MAZE_ROW_OFFSET + _MAZE_ROWS) * TILE_SIZE

    def inside(x: int, y: int) -> bool:
        if not (0 <= x < SCREEN_WIDTH and top <= y < bottom):
            return True  # the wall continues past the screen edge
        return (x, y) in shape

    for x, y in sorted(shape):
        up, left = inside(x, y - 1), inside(x - 1, y)
        down, right = inside(x, y + 1), inside(x + 1, y)
        color = WALL_EDGE if (x // TILE_SIZE, y // TILE_SIZE) in house else WALL_FILL
        if not (up and left and down and right):
            color = WALL_EDGE
            if not up or not left:
                color = WALL_LIT
            if (not down or not right) and (up and left):
                color = WALL_SHADE
        canvas.put(x, y, _hex(color))
    nodes = _thin(_wall_nodes(maze))
    traces, pads = _trace_pixels(nodes)
    for x, y in sorted(traces):
        canvas.put(x, y, _hex(TRACE))
    for col, row in sorted(pads):
        x, y = col * TILE_SIZE, row * TILE_SIZE
        for dy in range(-2, 2):
            for dx in range(-2, 2):
                if dx in (-2, 1) and dy in (-2, 1):
                    continue
                hole = dx in (-1, 0) and dy in (-1, 0)
                canvas.put(x + dx, y + dy, _hex(PAD_HOLE if hole else PAD))
    return canvas


# --- sounds ------------------------------------------------------------------------------------


class Wave(Enum):
    """The voices of the synthesiser."""

    PULSE_12 = auto()
    PULSE_25 = auto()
    PULSE_50 = auto()
    TRIANGLE = auto()
    SAW = auto()
    NOISE = auto()
    NOISE_METAL = auto()


_PHASE_BITS = 32
_PHASE_ONE = 1 << _PHASE_BITS
_PHASE_MASK = _PHASE_ONE - 1
_FULL = 32_767
_ENVELOPE_ONE = 1000  # envelope levels and positions are in thousandths
_DUTY: Final = {Wave.PULSE_12: _PHASE_ONE // 8, Wave.PULSE_25: _PHASE_ONE // 4}
_LFSR_START = 0x7FFF
_LFSR_TOP_BIT = 14
_METAL_TAP = 6
_SEMITONES = 12
# Equal-tempered C4 to B4 in millihertz, as fixed integers; other octaves double or halve.
_OCTAVE_4: Final = (
    261_626,
    277_183,
    293_665,
    311_127,
    329_628,
    349_228,
    369_994,
    391_995,
    415_305,
    440_000,
    466_164,
    493_883,
)
_NAMES: Final = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_BASE_OCTAVE = 4


def hz(name: str) -> int:
    """Return the frequency of a note name such as ``A4`` or ``C#5`` in millihertz."""
    octave = int(name[-1])
    base = _OCTAVE_4[_NAMES.index(name[:-1])]
    shift = octave - _BASE_OCTAVE
    return base << shift if shift >= 0 else base >> -shift


def ms(value: int) -> int:
    """Return ``value`` milliseconds as a whole number of samples."""
    return value * SAMPLE_RATE // 1000


# Envelope shapes: (position, level) in thousandths of the note's length and peak level.
PLUCK: Final = ((0, 0), (15, 1000), (250, 550), (1000, 0))
HIT: Final = ((0, 0), (8, 1000), (120, 400), (1000, 0))
HELD: Final = ((0, 0), (40, 1000), (850, 800), (1000, 0))
SWELL: Final = ((0, 0), (700, 1000), (1000, 0))
CHIME: Final = ((0, 0), (10, 1000), (150, 600), (500, 250), (1000, 0))


@dataclass(frozen=True, slots=True)
class Note:
    """One sound event: a voice with a pitch glide, a level and an envelope shape.

    Attributes:
        start: First sample.
        length: Length in samples.
        wave: The voice.
        pitch: Start frequency in millihertz (for noise: the noise clock rate).
        end_pitch: Frequency at the end of the note; the pitch glides linearly to it.
        level: Peak amplitude, 0 to 1000.
        shape: Envelope breakpoints (position, level) in thousandths.
        tremolo: Whole tremolo cycles over the note (0 for none); depth is half the level.
        vibrato: Whole vibrato cycles over the note (0 for none); depth is 1/32 of the pitch.
    """

    start: int
    length: int
    wave: Wave
    pitch: int
    end_pitch: int | None = None
    level: int = 1000
    shape: tuple[tuple[int, int], ...] = PLUCK
    tremolo: int = 0
    vibrato: int = 0


def _envelope(shape: Sequence[tuple[int, int]], length: int) -> list[int]:
    """Return the envelope level (0..1000) for every sample of a note."""
    levels = [0] * length
    for (p0, v0), (p1, v1) in pairwise(shape):
        start, end = p0 * length // _ENVELOPE_ONE, p1 * length // _ENVELOPE_ONE
        span = max(1, end - start)
        for n in range(start, min(end, length)):
            levels[n] = v0 + (v1 - v0) * (n - start) // span
    return levels


def _triangle(phase: int) -> int:
    """Return a triangle wave sample (-32768..32767) for a 32-bit phase."""
    position = phase >> 16
    if position < 1 << 15:
        return 2 * position - (1 << 15)
    return 3 * (1 << 15) - 1 - 2 * position


def _increments(note: Note) -> list[int]:
    """Return the phase increment for every sample, with the glide and vibrato applied."""
    start_inc = note.pitch * _PHASE_ONE // (SAMPLE_RATE * 1000)
    end = note.pitch if note.end_pitch is None else note.end_pitch
    end_inc = end * _PHASE_ONE // (SAMPLE_RATE * 1000)
    length = note.length
    increments = [start_inc + (end_inc - start_inc) * n // length for n in range(length)]
    if note.vibrato:
        for n in range(length):
            lfo = _triangle(n * note.vibrato * _PHASE_ONE // length & _PHASE_MASK)
            increments[n] += increments[n] * lfo // (32 << 15)
    return increments


def _oscillate(note: Note) -> list[int]:
    """Return the raw waveform of a note (-32768..32767), before its envelope."""
    increments = _increments(note)
    samples = [0] * note.length
    phase = 0
    wave_kind = note.wave
    if wave_kind in (Wave.NOISE, Wave.NOISE_METAL):
        state = _LFSR_START
        tap = 1 if wave_kind is Wave.NOISE else _METAL_TAP
        for n, increment in enumerate(increments):
            phase += increment
            while phase >= _PHASE_ONE:
                phase -= _PHASE_ONE
                bit = (state ^ (state >> tap)) & 1
                state = (state >> 1) | (bit << _LFSR_TOP_BIT)
            samples[n] = _FULL if state & 1 else -_FULL
        return samples
    for n, increment in enumerate(increments):
        phase = (phase + increment) & _PHASE_MASK
        if wave_kind is Wave.TRIANGLE:
            samples[n] = _triangle(phase)
        elif wave_kind is Wave.SAW:
            samples[n] = (phase >> 16) - (1 << 15)
        else:
            duty = _DUTY.get(wave_kind, _PHASE_ONE // 2)
            samples[n] = _FULL if phase < duty else -_FULL
    return samples


def render(note: Note) -> list[int]:
    """Return a note's samples: its waveform shaped by envelope, level and tremolo."""
    raw = _oscillate(note)
    envelope = _envelope(note.shape, note.length)
    out = [0] * note.length
    for n in range(note.length):
        gain = envelope[n] * note.level
        if note.tremolo:
            lfo = _triangle(n * note.tremolo * _PHASE_ONE // note.length & _PHASE_MASK)
            gain = gain * (3 * (1 << 15) + lfo) // (4 << 15)
        out[n] = raw[n] * gain // (_ENVELOPE_ONE * _ENVELOPE_ONE)
    return out


def mix(notes: Iterable[Note], length: int, loop: bool = False) -> list[int]:
    """Mix notes into ``length`` samples; a loop wraps note tails round to its start."""
    buffer = [0] * length
    for note in notes:
        for n, value in enumerate(render(note)):
            index = note.start + n
            if loop:
                buffer[index % length] += value
            elif index < length:
                buffer[index] += value
    return buffer


def normalized(samples: Sequence[int], peak: int) -> list[int]:
    """Scale ``samples`` so the largest magnitude is ``peak``."""
    top = max((abs(value) for value in samples), default=0)
    if top == 0:
        return list(samples)
    return [value * peak // top for value in samples]


@dataclass(frozen=True, slots=True)
class Sound:
    """A finished sound: its samples and whether the game loops it."""

    samples: tuple[int, ...]
    loop: bool


def _munch_a() -> Sound:
    notes = [Note(0, ms(38), Wave.TRIANGLE, hz("C6"), hz("G5"), shape=HIT)]
    return Sound(tuple(normalized(mix(notes, ms(40)), 6500)), loop=False)


def _munch_b() -> Sound:
    notes = [
        Note(0, ms(26), Wave.PULSE_12, hz("G6"), hz("D6"), level=700, shape=HIT),
        Note(0, ms(14), Wave.NOISE, 9_000_000, level=400, shape=HIT),
    ]
    return Sound(tuple(normalized(mix(notes, ms(30)), 5500)), loop=False)


def _energizer() -> Sound:
    notes = [
        Note(ms(45 * index), ms(70), Wave.PULSE_25, hz(name), level=800, shape=PLUCK)
        for index, name in enumerate(("E5", "G#5", "B5", "E6", "G#6", "B6"))
    ]
    notes.append(Note(0, ms(330), Wave.TRIANGLE, hz("E3"), hz("E5"), level=700, shape=SWELL))
    notes.append(Note(ms(300), ms(60), Wave.NOISE, 12_000_000, level=300, shape=HIT))
    return Sound(tuple(normalized(mix(notes, ms(380)), 11000)), loop=False)


def _fright_loop() -> Sound:
    step = ms(70)
    pattern = ("A3", "C4", "A3", "D#4", "A3", "C4", "E4", "D#4")
    notes = [
        Note(index * step, step, Wave.PULSE_50, hz(name), level=650, shape=HELD, tremolo=2)
        for index, name in enumerate(pattern)
    ]
    notes += [
        Note(index * 4 * step, 4 * step, Wave.TRIANGLE, hz("A2"), level=900, shape=PLUCK)
        for index in range(2)
    ]
    return Sound(tuple(normalized(mix(notes, 8 * step, loop=True), 8000)), loop=True)


def _eyes_loop() -> Sound:
    step = ms(36)
    pitches = ("G5", "B5", "D6", "F6", "G#6", "B6")
    notes = [
        Note(index * step, ms(12), Wave.PULSE_25, hz(name), level=900, shape=HIT)
        for index, name in enumerate(pitches)
    ]
    notes += [
        Note(index * step, ms(10), Wave.TRIANGLE, hz(name) // 2, level=500, shape=HIT)
        for index, name in enumerate(pitches)
    ]
    return Sound(tuple(normalized(mix(notes, len(pitches) * step, loop=True), 8000)), loop=True)


# The siren: a bass arpeggio whose step shortens and whose root climbs with the level.
_SIREN_STEPS_MS: Final = (112, 102, 92, 82, 72)
_SIREN_ROOTS: Final = ("A2", "A#2", "B2", "C3", "C#3")
_SIREN_PATTERN: Final = (0, 12, 7, 12, 3, 12, 7, 10)
_SIREN_LEVELS: Final = len(_SIREN_STEPS_MS)


def _siren(level: int) -> Sound:
    step = ms(_SIREN_STEPS_MS[level])
    root = _NAMES.index(_SIREN_ROOTS[level][:-1]) + _SEMITONES * int(_SIREN_ROOTS[level][-1])
    notes = []
    for index, interval in enumerate(_SIREN_PATTERN):
        semitone = root + interval
        name = f"{_NAMES[semitone % _SEMITONES]}{semitone // _SEMITONES}"
        notes.append(Note(index * step, step, Wave.TRIANGLE, hz(name), level=1000, shape=PLUCK))
        if index % 2 == 0:
            notes.append(
                Note(index * step, step // 2, Wave.PULSE_12, hz(name) * 2, level=250, shape=HIT)
            )
    length = len(_SIREN_PATTERN) * step
    return Sound(tuple(normalized(mix(notes, length, loop=True), 7500)), loop=True)


def _ghost_eaten() -> Sound:
    notes = [
        Note(0, ms(180), Wave.PULSE_50, hz("A6"), hz("A2"), level=800, shape=HIT),
        Note(0, ms(150), Wave.NOISE, 20_000_000, 2_000_000, level=450, shape=HIT),
        Note(ms(230), ms(110), Wave.TRIANGLE, hz("A4"), hz("A6"), level=900, shape=PLUCK),
        Note(ms(230), ms(110), Wave.PULSE_12, hz("A5"), hz("A7"), level=300, shape=PLUCK),
    ]
    return Sound(tuple(normalized(mix(notes, ms(360)), 11000)), loop=False)


def _bonus_eaten() -> Sound:
    sparkle = ("E6", "B6", "G#6", "E7", "C#7", "G#7", "E8")
    notes = [
        Note(ms(32 * index), ms(90), Wave.PULSE_12, hz(name), level=700, shape=CHIME)
        for index, name in enumerate(sparkle)
    ]
    notes += [
        Note(ms(32 * index + 16), ms(60), Wave.TRIANGLE, hz(name), level=400, shape=HIT)
        for index, name in enumerate(sparkle)
    ]
    return Sound(tuple(normalized(mix(notes, ms(330)), 10000)), loop=False)


def _extra_life() -> Sound:
    chord = ("G5", "B5", "D6", "G6")
    notes = [
        Note(ms(70 * index), ms(760), Wave.PULSE_25, hz(name), level=500, shape=CHIME)
        for index, name in enumerate(chord)
    ]
    notes += [
        Note(ms(70 * index), ms(760), Wave.TRIANGLE, hz(name) * 2, level=700, shape=CHIME)
        for index, name in enumerate(chord)
    ]
    return Sound(tuple(normalized(mix(notes, ms(990)), 11000)), loop=False)


# The death: a hit, a crackling short circuit while the game freezes, then a stuttering
# noise burst whose pitch falls as the robot falls apart, and a last low thump.
_DEATH_LENGTH_MS = 2300
_CRACKLE_START_MS = 120
_CRACKLE_END_MS = 950
_BURST_GATE_MS = 45


def _death() -> Sound:
    notes = [
        Note(0, ms(110), Wave.PULSE_50, hz("D6"), hz("D4"), level=800, shape=HIT),
        Note(0, ms(90), Wave.NOISE, 16_000_000, level=600, shape=HIT),
    ]
    state = 0xACE1
    position = _CRACKLE_START_MS
    while position < _CRACKLE_END_MS:
        state = (state * 75 + 74) % 65_537
        length = 12 + state % 40
        notes.append(
            Note(
                ms(position),
                ms(length),
                Wave.NOISE_METAL,
                3_000_000 + state * 60,
                level=350 + state % 300,
                shape=HIT,
            )
        )
        position += length + state % 35
    notes.append(
        Note(
            ms(_CRACKLE_START_MS),
            ms(_CRACKLE_END_MS - _CRACKLE_START_MS),
            Wave.SAW,
            hz("A1"),
            level=250,
            shape=HELD,
            tremolo=14,
        )
    )
    position, gate = _CRACKLE_END_MS, 0
    burst_end = _DEATH_LENGTH_MS - 250
    while position < burst_end:
        gate += 1
        fall = (position - _CRACKLE_END_MS) * 1000 // (burst_end - _CRACKLE_END_MS)
        clock = 14_000_000 - fall * 13_400
        length = _BURST_GATE_MS - (gate % 3) * 10
        notes.append(
            Note(
                ms(position),
                ms(length),
                Wave.NOISE,
                clock,
                clock * 3 // 4,
                level=900 - fall * 5 // 10,
                shape=HELD,
            )
        )
        position += length + (gate % 2) * 15
    notes.append(
        Note(ms(burst_end), ms(220), Wave.TRIANGLE, hz("B1"), hz("B0"), level=1000, shape=HIT)
    )
    return Sound(tuple(normalized(mix(notes, ms(_DEATH_LENGTH_MS)), 11500)), loop=False)


# The game-start fanfare at 150 beats a minute, one step is a sixteenth note.
_FANFARE_STEP_MS = 100
_FANFARE_ARPEGGIO: Final = (
    ("A4", "C5", "E5", "A5"),
    ("F4", "A4", "C5", "F5"),
    ("C5", "E5", "G5", "C6"),
    ("G4", "B4", "D5", "G5"),
    ("A4", "C5", "E5", "A5"),
    ("E4", "G4", "B4", "E5"),
    ("F4", "A4", "C5", "F5"),
    ("A4", "C#5", "E5", "A5"),
)
_FANFARE_BASS: Final = (
    ("A2", 0, 4),
    ("F2", 4, 4),
    ("C3", 8, 4),
    ("G2", 12, 4),
    ("A2", 16, 4),
    ("E2", 20, 4),
    ("F2", 24, 2),
    ("G2", 26, 2),
    ("A2", 28, 7),
)
_FANFARE_MELODY: Final = (
    ("E5", 16, 2),
    ("A5", 18, 2),
    ("B5", 20, 1),
    ("C6", 21, 1),
    ("B5", 22, 1),
    ("G5", 23, 1),
    ("A5", 24, 2),
    ("E5", 26, 1),
    ("G5", 27, 1),
    ("A5", 28, 7),
)
_FANFARE_STEPS = 35


def _game_start() -> Sound:
    step = ms(_FANFARE_STEP_MS)
    notes: list[Note] = []
    for chord, names in enumerate(_FANFARE_ARPEGGIO):
        level = 600 if chord < len(_FANFARE_ARPEGGIO) // 2 else 300
        for index, name in enumerate(names):
            start = (chord * 4 + index) * step
            notes.append(Note(start, step, Wave.PULSE_12, hz(name), level=level, shape=PLUCK))
    for name, start, length in _FANFARE_BASS:
        notes.append(
            Note(start * step, length * step, Wave.TRIANGLE, hz(name), level=1000, shape=HELD)
        )
    for name, start, length in _FANFARE_MELODY:
        vibrato = length // 2
        notes.append(
            Note(
                start * step,
                length * step,
                Wave.PULSE_25,
                hz(name),
                level=750,
                shape=HELD,
                vibrato=vibrato,
            )
        )
    for beat in range(0, 28, 2):
        notes.append(Note(beat * step, ms(30), Wave.NOISE, 15_000_000, level=250, shape=HIT))
    for beat in (0, 8, 16, 24, 28):
        notes.append(
            Note(beat * step, ms(70), Wave.TRIANGLE, 150_000, 45_000, level=900, shape=HIT)
        )
    return Sound(tuple(normalized(mix(notes, _FANFARE_STEPS * step), 11000)), loop=False)


SOUND_DESIGNS: Final[dict[str, Callable[[], Sound]]] = {
    "munch_a": _munch_a,
    "munch_b": _munch_b,
    "energizer": _energizer,
    "fright_loop": _fright_loop,
    "eyes_loop": _eyes_loop,
    **{f"siren_{level + 1}": partial(_siren, level) for level in range(_SIREN_LEVELS)},
    "ghost_eaten": _ghost_eaten,
    "bonus_eaten": _bonus_eaten,
    "extra_life": _extra_life,
    "death": _death,
    "game_start": _game_start,
}


def write_wav(path: Path, samples: Sequence[int]) -> None:
    """Write mono 16-bit little-endian samples at ``SAMPLE_RATE``."""
    data = array("h", samples)
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(data.tobytes())


# --- the sprite sheet and the manifest -------------------------------------------------------

_SHEET_SIZE: Final = (12 * _FRAME, 10 * _FRAME)
_POINTS_TOP: Final = 8 * _FRAME
_POINTS_SLOT: Final = 24
_POINTS_LINE: Final = 8
_PELLET_TOP: Final = 9 * _FRAME
_BUG_POINTS_ORDER: Final = ("200", "400", "800", "1600", "100", "300", "500", "700")
_SECOND_LINE: Final = ("1000", "2000", "3000", "5000")
_GHOST_VALUES: Final = frozenset(("200", "400", "800", "1600"))


@dataclass(frozen=True, slots=True)
class Clip:
    """An animation: its frames as sheet cells and its playback timing."""

    key: str
    cells: tuple[Point, ...]
    ticks_per_frame: int
    loop: bool = True


def _place(sheet: Canvas, cell: Point, picture: Canvas) -> Point:
    sheet.paste(picture, cell[0] * _FRAME, cell[1] * _FRAME)
    return cell


def _draw_player(sheet: Canvas) -> list[Clip]:
    clips = []
    for index, direction in enumerate(Direction):
        cells = tuple(
            _place(sheet, (index * 3 + frame, 0), robot(direction, frame)) for frame in range(3)
        )
        clips.append(Clip(f"player.move.{direction.name.lower()}", cells, 4))
    clips.append(Clip("player.round", (_place(sheet, (0, 1), robot_round()),), 1))
    death = tuple(_place(sheet, (index + 1, 1), frame) for index, frame in enumerate(robot_death()))
    clips.append(Clip("player.death", death, 8, loop=False))
    return clips


def _draw_bugs(sheet: Canvas) -> list[Clip]:
    clips = []
    for row, ghost in enumerate(GhostId, start=2):
        for index, direction in enumerate(Direction):
            cells = tuple(
                _place(sheet, (index * 2 + frame, row), bug(ghost, direction, frame))
                for frame in range(2)
            )
            clips.append(
                Clip(f"ghost.{ghost.name.lower()}.move.{direction.name.lower()}", cells, 8)
            )
    fright = tuple(_place(sheet, (frame, 6), fright_block(frame, _FRIGHT)) for frame in range(2))
    flash = tuple(_place(sheet, (2 + frame, 6), fright_block(frame, _FLASH)) for frame in range(2))
    clips.append(Clip("ghost.frightened", fright, 8))
    clips.append(Clip("ghost.flashing", flash, 4))
    for index, direction in enumerate(Direction):
        cells = (
            _place(sheet, (4 + index, 6), homing_spark(direction, 0)),
            _place(sheet, (8 + index, 6), homing_spark(direction, 1)),
        )
        clips.append(Clip(f"ghost.eyes.{direction.name.lower()}", cells, 4))
    return clips


def _draw_bonus(sheet: Canvas) -> list[Clip]:
    return [
        Clip(f"bonus.{kind.name.lower()}", (_place(sheet, (index, 7), bonus_part(kind)),), 1)
        for index, kind in enumerate(BonusKind)
    ]


def _draw_points(sheet: Canvas) -> dict[str, list[int]]:
    rects: dict[str, list[int]] = {}
    for line, values in enumerate((_BUG_POINTS_ORDER, _SECOND_LINE)):
        for slot, value in enumerate(values):
            color = BUG_POINTS if value in _GHOST_VALUES else BONUS_POINTS
            left, top = slot * _POINTS_SLOT, _POINTS_TOP + line * _POINTS_LINE
            width = draw_number(sheet, value, left, top, color)
            rects[value] = [left, top, width, _DIGIT_HEIGHT]
    return rects


type PelletSprites = dict[str, dict[str, list[int]]]


def _draw_pellets(sheet: Canvas) -> PelletSprites:
    sheet.paste(from_map(_DOT_MAP, _PELLET_COLORS), 0, _PELLET_TOP)
    sheet.paste(from_map(_ENERGIZER_MAP, _PELLET_COLORS), TILE_SIZE, _PELLET_TOP)
    return {
        "dot": {"rect": [3, _PELLET_TOP + 3, 2, 2], "offset": [3, 3]},
        "energizer": {"rect": [TILE_SIZE, _PELLET_TOP, TILE_SIZE, TILE_SIZE], "offset": [0, 0]},
    }


def sprite_sheet() -> tuple[Canvas, list[Clip], dict[str, list[int]], PelletSprites]:
    """Return the sheet, its clips, its score pop-up rects and its pellet sprites."""
    sheet = Canvas(*_SHEET_SIZE)
    clips = _draw_player(sheet) + _draw_bugs(sheet) + _draw_bonus(sheet)
    points = _draw_points(sheet)
    pellets = _draw_pellets(sheet)
    return sheet, clips, points, pellets


# The title introduction: species and code name first, then role and habit.
_ATTRACT_HEADER: Final = "HAZARD / CODENAME"
_ATTRACT_LINES: Final = {
    GhostId.CHASER: (("SPIDER", "TRACER"), ("CHASER", "HOMING")),
    GhostId.AMBUSHER: (("BEETLE", "SNARE"), ("AMBUSH", "AHEAD")),
    GhostId.FLANKER: (("MOTH", "PINCER"), ("FLANK", "SIDEWAYS")),
    GhostId.SHY: (("CENTIPEDE", "DART"), ("SHY", "SKITTISH")),
}

# The door bar is 2 px tall and drawn 1 px above its tiles' centre row; this moves it
# down into the middle of the 4 px house wall.
DOOR_OFFSET_Y: Final = 1

COLORS: Final = {
    "background": PCB,
    "wall": WALL_EDGE,
    "door": DOOR,
    "pellet": DOT,
    "text": TEXT,
    "text_accent": TEXT_ACCENT,
    "text_red": TEXT_RED,
    "wall_flash": WALL_FLASH,
}


def manifest(
    clips: Sequence[Clip], points: Mapping[str, list[int]], pellets: PelletSprites
) -> dict[str, object]:
    """Return the manifest dictionary in a fixed key order."""
    return {
        "name": DISPLAY_NAME,
        "version": 1,
        "sprite_sheet": {"file": SPRITES_FILE, "frame_size": [_FRAME, _FRAME]},
        "animations": {
            clip.key: {
                "frames": [list(cell) for cell in clip.cells],
                "ticks_per_frame": clip.ticks_per_frame,
                "loop": clip.loop,
            }
            for clip in clips
        },
        "font": {"file": FONT_FILE, "glyph_size": [_GLYPH, _GLYPH], "charset": CHARSET},
        "colors": dict(COLORS),
        "points": dict(points),
        "pellet_sprites": pellets,
        "door_offset_y": DOOR_OFFSET_Y,
        "attract": {
            "header": _ATTRACT_HEADER,
            "ghosts": [
                {
                    "animation": f"ghost.{ghost.name.lower()}.move.right",
                    "color": BUG_COLORS[ghost].main,
                    "lines": [list(line) for line in _ATTRACT_LINES[ghost]],
                }
                for ghost in GhostId
            ],
        },
        "sounds": {key: f"{key}.wav" for key in SOUND_KEYS},
    }


# --- writing the theme -----------------------------------------------------------------------


class BuildError(Exception):
    """The output folder cannot take the theme; nothing was written."""


def _check_folder(folder: Path) -> None:
    if folder.exists() and not folder.is_dir():
        raise BuildError(f"{folder} is not a folder")
    if folder.is_dir():
        unexpected = sorted(
            entry.name for entry in folder.iterdir() if entry.name not in THEME_FILES
        )
        if unexpected:
            raise BuildError(
                f"{folder} holds files this tool does not write: {', '.join(unexpected)}"
            )


def _save_png(canvas: Canvas, path: Path) -> None:
    pygame.image.save(canvas.to_surface(), str(path))


def build_theme(folder: Path) -> tuple[Path, ...]:
    """Write the whole theme into ``folder`` (created if needed) and return the files written.

    Raises:
        BuildError: ``folder`` exists and holds other files, or is not a folder.
    """
    _check_folder(folder)
    folder.mkdir(parents=True, exist_ok=True)
    sheet, clips, points, pellets = sprite_sheet()
    _save_png(sheet, folder / SPRITES_FILE)
    _save_png(font_sheet(), folder / FONT_FILE)
    _save_png(maze_art(Maze.classic()), folder / MAZE_FILE)
    for key in SOUND_KEYS:
        write_wav(folder / f"{key}.wav", SOUND_DESIGNS[key]().samples)
    data = manifest(clips, points, pellets)
    text = json.dumps(data, indent=2) + "\n"
    ThemeManifest.from_dict(json.loads(text), folder)
    (folder / MANIFEST_FILE).write_text(text, encoding="utf-8", newline="\n")
    return tuple(folder / name for name in THEME_FILES)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and write the theme."""
    parser = argparse.ArgumentParser(
        prog="python -m tools.build_default_theme",
        description="Generate the default theme 'circuit' from code.",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="theme folder to write")
    args = parser.parse_args(argv)
    try:
        written = build_theme(args.out)
    except (BuildError, OSError) as exc:
        sys.stderr.write(f"build_default_theme: {exc}\n")
        return 1
    sys.stdout.write(f"wrote {len(written)} files to {args.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
