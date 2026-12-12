"""Build a small synthetic theme folder for tests.

The art is original geometric shapes drawn in code: 16 x 16 sprite cells on an
8-column sheet, score popups and pellet pictures below the frames, an 8 x 8 bitmap
font, the generated wall art as ``maze.png`` and short synthesized tones as sounds.
Nothing here comes from a user's theme.
"""

import json
import math
import wave
from array import array
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import pygame

from pacman.core.direction import Direction
from pacman.domain.enums import BonusKind, GhostId
from pacman.domain.maze import Maze
from pacman.rendering.maze_view import render_wall_art
from pacman.resources.manifest import AnimationManifest, ThemeManifest

SYNTHETIC_THEME_TITLE = "Synthetic"
SOUND_KEYS = (
    "munch_a",
    "munch_b",
    "energizer",
    "fright_loop",
    "eyes_loop",
    "siren_1",
    "siren_2",
    "siren_3",
    "siren_4",
    "siren_5",
    "ghost_eaten",
    "bonus_eaten",
    "extra_life",
    "death",
    "game_start",
)
_SAMPLE_RATE = 22_050
_PEAK = 12_000

_FRAME = 16
_GLYPH = 8
_SHEET_COLUMNS = 8
_WHITE = "#F5FAFF"
_LIME = "#A6E541"
_INK = "#142035"
_GHOST_POINTS = ("200", "400", "800", "1600")
_BONUS_POINTS = (("100", "300", "500", "700"), ("1000", "2000", "3000", "5000"))
_GHOST_POINTS_COLOR = "#84DBFF"
_BONUS_POINTS_COLOR = "#F59CC7"
_POINTS_HEIGHT = 7
_POINTS_STRIDE = 6  # 5 px glyph plus a 1 px gap
# Title introduction: behaviour names, then descriptive nicknames in both "languages".
_ATTRACT_LINES = {
    GhostId.CHASER: (("CHASER", "HUNTER"), ("CHASER", "STALKER")),
    GhostId.AMBUSHER: (("AMBUSHER", "TRAPPER"), ("AMBUSHER", "LURKER")),
    GhostId.FLANKER: (("FLANKER", "CIRCLER"), ("FLANKER", "PINCER")),
    GhostId.SHY: (("SHY", "TIMID"), ("SHY", "FICKLE")),
}
_COLORS = {
    "background": "#0D1421",
    "wall": "#537AD0",
    "door": "#F3A6CC",
    "pellet": "#FFE9AC",
    "text": _WHITE,
    "text_accent": _LIME,
    "text_red": "#F0504B",  # GAME OVER (optional colour)
    "wall_flash": "#E1EEFF",
}

# Original 5 by 7 glyphs within 8 by 8 cells. The high bit is the leftmost pixel.
_GLYPHS = {
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (15, 16, 16, 16, 16, 16, 15),
    "D": (28, 18, 17, 17, 17, 18, 28),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (15, 16, 16, 19, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (31, 4, 4, 4, 4, 4, 31),
    "J": (7, 2, 2, 2, 18, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 25, 21, 19, 19, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 10, 10, 4),
    "W": (17, 17, 17, 21, 21, 27, 17),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 16, 30, 1, 1, 30),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 2, 4, 4, 4),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    "!": (4, 4, 4, 4, 4, 0, 4),
    "-": (0, 0, 0, 14, 0, 0, 0),
    '"': (10, 10, 10, 0, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 0, 4),
    "/": (1, 1, 2, 4, 8, 16, 16),
    ":": (0, 0, 4, 0, 4, 0, 0),
    " ": (),
}

type Point = tuple[int, int]
type Polygon = tuple[Point, ...]

_OCTAGON = ((5, 1), (10, 1), (14, 5), (14, 10), (10, 14), (5, 14), (1, 10), (1, 5))
_GHOST_ART: dict[GhostId, tuple[str, Polygon]] = {
    GhostId.CHASER: ("#F26875", ((7, 0), (15, 7), (7, 15), (0, 7))),
    GhostId.AMBUSHER: ("#B390F4", ((7, 1), (15, 13), (0, 13))),
    GhostId.FLANKER: ("#48CDBB", ((4, 2), (11, 2), (15, 7), (11, 13), (4, 13), (0, 7))),
    GhostId.SHY: ("#F8B956", _OCTAGON),
}
_GEM_ART: dict[BonusKind, tuple[str, Polygon]] = {
    BonusKind.CHERRY: ("#FB8293", ((7, 1), (14, 7), (7, 14), (1, 7))),
    BonusKind.STRAWBERRY: ("#F59CC7", ((2, 2), (13, 2), (12, 9), (7, 14), (3, 9))),
    BonusKind.PEACH: ("#FFAA77", ((4, 1), (11, 1), (15, 7), (11, 14), (4, 14), (0, 7))),
    BonusKind.APPLE: ("#C2E67A", ((5, 1), (14, 1), (11, 14), (2, 14))),
    BonusKind.GRAPES: ("#BBACFF", _OCTAGON),
    BonusKind.STARSHIP: (
        "#84DBFF",
        ((7, 0), (10, 4), (15, 5), (12, 9), (12, 14), (7, 12), (3, 14), (3, 9), (0, 5), (5, 4)),
    ),
    BonusKind.BELL: ("#FFDD79", ((5, 1), (10, 1), (15, 13), (0, 13))),
    BonusKind.KEY: (
        "#7BE6D0",
        ((3, 1), (12, 1), (14, 4), (12, 7), (14, 11), (12, 14), (3, 14), (1, 11), (3, 7), (1, 4)),
    ),
}


@dataclass(frozen=True, slots=True)
class _Clip:
    """Collect artwork and playback settings for one animation."""

    key: str
    frames: tuple[pygame.Surface, ...]
    ticks_per_frame: int = 1
    loop: bool = True


def _rgb(value: str) -> tuple[int, int, int]:
    color = pygame.Color(value)
    return color.r, color.g, color.b


def _frame() -> pygame.Surface:
    return pygame.Surface((_FRAME, _FRAME), pygame.SRCALPHA)


def _draw_glyph(surface: pygame.Surface, char: str, position: Point, color: str) -> None:
    x, y = position
    for row, mask in enumerate(_GLYPHS[char]):
        for col in range(5):
            if mask & (0b10000 >> col):
                surface.set_at((x + col, y + row), color)


def _player(direction: Direction, length: int, width: int) -> pygame.Surface:
    frame = _frame()
    dx, dy = direction.dx, direction.dy
    size = (length, width) if direction.is_horizontal else (width, length)
    body = pygame.Rect((0, 0), size)
    body.center = (8, 8)
    pygame.draw.rect(frame, _LIME, body, border_radius=3)
    pygame.draw.polygon(
        frame,
        _WHITE,
        ((7 + 3 * dx, 7 + 3 * dy), (7 - 2 * dy, 7 + 2 * dx), (7 + 2 * dy, 7 - 2 * dx)),
    )
    return frame


def _player_round() -> pygame.Surface:
    """Return the full-circle player frame (closed mouth) shown while a round starts."""
    frame = _frame()
    body = pygame.Rect((0, 0), (12, 12))
    body.center = (8, 8)
    pygame.draw.rect(frame, _LIME, body, border_radius=5)
    return frame


def _death() -> tuple[pygame.Surface, ...]:
    frames = []
    for size in (12, 10, 8, 6):
        frame = _frame()
        body = pygame.Rect((0, 0), (size, size))
        body.center = (8, 8)
        pygame.draw.rect(frame, _LIME, body, border_radius=2)
        frames.append(frame)
    for offset, size, color in ((2, 2, _LIME), (4, 2, _LIME), (5, 1, _WHITE), (7, 1, _LIME)):
        frame = _frame()
        for x, y in (
            (7 - offset, 7 - offset),
            (8 + offset, 7 - offset),
            (7 - offset, 8 + offset),
            (8 + offset, 8 + offset),
        ):
            pygame.draw.rect(frame, color, (x, y, size, size))
        frames.append(frame)
    return tuple(frames)


def _eyes(surface: pygame.Surface, direction: Direction, y: int) -> None:
    for x in (5, 10):
        pygame.draw.circle(surface, _WHITE, (x, y), 2)
        surface.set_at((x + direction.dx, y + direction.dy), _INK)


def _ghost(direction: Direction, ghost: GhostId | None = None) -> pygame.Surface:
    frame = _frame()
    if ghost is not None:
        color, shape = _GHOST_ART[ghost]
        pygame.draw.polygon(frame, color, shape)
    _eyes(frame, direction, 9)
    return frame


def _frightened(tip_shift: int, outline: str) -> pygame.Surface:
    frame = _frame()
    shape = tuple((x + tip_shift if y < _FRAME // 2 else x - tip_shift, y) for x, y in _OCTAGON)
    pygame.draw.polygon(frame, "#202E52", shape)
    pygame.draw.polygon(frame, outline, shape, width=1)
    for x in (5, 10):
        pygame.draw.line(frame, _WHITE, (x, 7), (x, 8))
    return frame


def _gem(kind: BonusKind) -> pygame.Surface:
    frame = _frame()
    color, shape = _GEM_ART[kind]
    pygame.draw.polygon(frame, color, shape)
    _draw_glyph(frame, str(kind.value), (5, 4), _INK)
    return frame


def clips() -> list[_Clip]:
    return [
        *(
            _Clip(
                f"player.move.{direction.name.lower()}",
                tuple(
                    _player(direction, length, width)
                    for length, width in ((12, 12), (14, 10), (10, 14))
                ),
                ticks_per_frame=4,
            )
            for direction in Direction
        ),
        _Clip("player.round", (_player_round(),)),
        _Clip("player.death", _death(), ticks_per_frame=5, loop=False),
        *(
            _Clip(
                f"ghost.{ghost.name.lower()}.move.{direction.name.lower()}",
                (_ghost(direction, ghost),),
            )
            for ghost in GhostId
            for direction in Direction
        ),
        _Clip(
            "ghost.frightened",
            (_frightened(-1, "#7087D1"), _frightened(1, "#7087D1")),
            ticks_per_frame=6,
        ),
        _Clip(
            "ghost.flashing",
            (_frightened(-1, "#7087D1"), _frightened(1, _WHITE)),
            ticks_per_frame=6,
        ),
        *(
            _Clip(f"ghost.eyes.{direction.name.lower()}", (_ghost(direction),))
            for direction in Direction
        ),
        *(_Clip(f"bonus.{kind.name.lower()}", (_gem(kind),)) for kind in BonusKind),
    ]


def _draw_points(
    sheet: pygame.Surface, y: int, values: Sequence[str], color: str
) -> dict[str, tuple[int, int, int, int]]:
    """Draw score popups left to right on one sheet row with the theme's own glyphs."""
    rects = {}
    x = 0
    for value in values:
        for index, char in enumerate(value):
            _draw_glyph(sheet, char, (x + index * _POINTS_STRIDE, y), color)
        width = len(value) * _POINTS_STRIDE - 1
        rects[value] = (x, y, width, _POINTS_HEIGHT)
        x += width + 1
    return rects


def pellet_sprites(top: int) -> dict[str, dict[str, list[int]]]:
    """Return the manifest ``pellet_sprites`` entries for pictures drawn at sheet row ``top``."""
    return {
        "dot": {"rect": [0, top, 8, 8], "offset": [0, 0]},
        "energizer": {"rect": [8, top, 8, 8], "offset": [0, 0]},
    }


def draw_pellets(sheet: pygame.Surface, top: int) -> None:
    """Draw both pellets as 8 x 8 cells: the 2 x 2 dot in the middle, the radius 4 energizer."""
    color = _rgb(_COLORS["pellet"])
    sheet.fill(color, (3, top + 3, 2, 2))
    pygame.draw.circle(sheet, color, (8 + 4, top + 4), 4)


def write_sprites(
    folder: Path, clips: Sequence[_Clip]
) -> tuple[dict[str, AnimationManifest], dict[str, tuple[int, int, int, int]], int]:
    frame_count = sum(len(clip.frames) for clip in clips)
    rows = (frame_count + _SHEET_COLUMNS - 1) // _SHEET_COLUMNS
    # Two extra frame rows under the frames hold the score popups (three 8 px lines).
    sheet = pygame.Surface((_SHEET_COLUMNS * _FRAME, (rows + 3) * _FRAME), pygame.SRCALPHA)
    pellet_top = (rows + 2) * _FRAME
    draw_pellets(sheet, pellet_top)
    points = _draw_points(sheet, rows * _FRAME, _GHOST_POINTS, _GHOST_POINTS_COLOR)
    for line, values in enumerate(_BONUS_POINTS, start=1):
        points |= _draw_points(sheet, rows * _FRAME + line * 8, values, _BONUS_POINTS_COLOR)
    animations = {}
    index = 0
    for clip in clips:
        coordinates = []
        for frame in clip.frames:
            row, col = divmod(index, _SHEET_COLUMNS)
            sheet.blit(frame, (col * _FRAME, row * _FRAME))
            coordinates.append((col, row))
            index += 1
        animations[clip.key] = AnimationManifest(
            tuple(coordinates), clip.ticks_per_frame, clip.loop
        )
    pygame.image.save(sheet, folder / "sprites.png")
    return animations, points, pellet_top


def write_wall_art(folder: Path) -> None:
    """Write ``maze.png``: the generated wall outlines of the classic maze."""
    art = render_wall_art(Maze.classic(), _rgb(_COLORS["wall"]))
    pygame.image.save(art, folder / "maze.png")


def write_sounds(folder: Path) -> None:
    """Write one short whole-cycle tone per sound key as 16-bit mono ``<key>.wav``."""
    for index, key in enumerate(SOUND_KEYS):
        frames = round(0.05 * _SAMPLE_RATE)
        cycles = 4 + index  # a whole number of cycles: loops join without a click
        samples = array(
            "h",
            (round(_PEAK * math.sin(2 * math.pi * cycles * i / frames)) for i in range(frames)),
        )
        with wave.open(str(folder / f"{key}.wav"), "wb") as sound:
            sound.setparams((1, 2, _SAMPLE_RATE, 0, "NONE", "not compressed"))
            sound.writeframes(samples.tobytes())


def synthetic_manifest(
    pellet_top: int,
    animations: dict[str, AnimationManifest],
    points: dict[str, tuple[int, int, int, int]],
) -> dict[str, object]:
    """Return the manifest dictionary of the synthetic theme."""
    return {
        "name": SYNTHETIC_THEME_TITLE,
        "version": 1,
        "sprite_sheet": {"file": "sprites.png", "frame_size": [_FRAME, _FRAME]},
        "animations": {key: asdict(animation) for key, animation in animations.items()},
        "font": {"file": "font.png", "glyph_size": [_GLYPH, _GLYPH], "charset": "".join(_GLYPHS)},
        "points": {value: list(rect) for value, rect in points.items()},
        "pellet_sprites": pellet_sprites(pellet_top),
        "attract": {
            "header": "CHARACTER / NICKNAME",
            "ghosts": [
                {
                    "animation": f"ghost.{ghost.name.lower()}.move.right",
                    "color": _GHOST_ART[ghost][0],
                    "lines": [list(line) for line in _ATTRACT_LINES[ghost]],
                }
                for ghost in GhostId
            ],
        },
        "colors": _COLORS,
        "sounds": {key: f"{key}.wav" for key in SOUND_KEYS},
    }


def build_synthetic_theme(folder: Path) -> Path:
    """Write a complete, valid theme into ``folder`` (created if needed) and return it."""
    folder.mkdir(parents=True, exist_ok=True)
    animations, points, pellet_top = write_sprites(folder, clips())
    font = pygame.Surface((_GLYPH * len(_GLYPHS), _GLYPH), pygame.SRCALPHA)
    for index, char in enumerate(_GLYPHS):
        _draw_glyph(font, char, (index * _GLYPH + 1, 0), _WHITE)
    pygame.image.save(font, folder / "font.png")
    write_sounds(folder)
    write_wall_art(folder)
    manifest = json.dumps(synthetic_manifest(pellet_top, animations, points), indent=2) + "\n"
    ThemeManifest.from_dict(json.loads(manifest), folder)
    (folder / "manifest.json").write_text(manifest, encoding="utf-8", newline="\n")
    return folder
