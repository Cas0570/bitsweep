"""Validate a theme's manifest.json, collecting every problem before failing."""

import re
import struct
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib.resources.abc import Traversable
from pathlib import PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Final, TypeGuard, cast

from pacman.config.constants import GHOST_POINTS, SPRITE_SIZE, TILE_SIZE
from pacman.core.direction import Direction

_COORDINATE_LENGTH = 2
_TILE = TILE_SIZE  # pixels per maze tile
# Exclusive upper bound: the door bar may move down 0 to 6 px from its default row.
_DOOR_OFFSET_LIMIT = 7
_FRAME_SIZE = (SPRITE_SIZE, SPRITE_SIZE)
_GLYPH_SIZE = (TILE_SIZE, TILE_SIZE)
_CHARSET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!-./:" '
_DIRECTIONS = tuple(direction.name.lower() for direction in Direction)
_GHOSTS = ("chaser", "ambusher", "flanker", "shy")
_BONUSES = ("cherry", "strawberry", "peach", "apple", "grapes", "starship", "bell", "key")
_ANIMATIONS = (
    "player.death",
    "ghost.frightened",
    "ghost.flashing",
    *(f"player.move.{direction}" for direction in _DIRECTIONS),
    *(f"ghost.eyes.{direction}" for direction in _DIRECTIONS),
    *(f"ghost.{ghost}.move.{direction}" for ghost in _GHOSTS for direction in _DIRECTIONS),
    *(f"bonus.{bonus}" for bonus in _BONUSES),
)
_COLORS = ("background", "wall", "door", "pellet", "text", "text_accent", "wall_flash")
# Every sound a theme must provide, by the key the game plays it under.
SOUND_KEYS: Final = (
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
# Score popups a theme may draw: the ghost points, then the bonus item points.
_POINT_VALUES = (
    *(str(points) for points in GHOST_POINTS),
    "100",
    "300",
    "500",
    "700",
    "1000",
    "2000",
    "3000",
    "5000",
)
_RECT_LENGTH = 4
_SCHEMA_VERSION = 1  # the only manifest format this loader reads
_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


class ThemeError(ValueError):
    """Describe the problems found while validating or loading a theme."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("Invalid theme:\n" + "\n".join(f"- {problem}" for problem in problems))


@dataclass(frozen=True, slots=True)
class SpriteSheetManifest:
    """Describe the sprite sheet and its frame grid."""

    file: str
    frame_size: tuple[int, int]


@dataclass(frozen=True, slots=True)
class AnimationManifest:
    """Describe a sequence of grid coordinates and its playback timing."""

    frames: tuple[tuple[int, int], ...]
    ticks_per_frame: int
    loop: bool


@dataclass(frozen=True, slots=True)
class FontManifest:
    """Describe a font sheet with glyphs in row-major charset order.

    ``blocks`` is optional: it maps a ``#RRGGBB`` text colour to the glyph
    row where a pre-coloured copy of the charset starts. Drawing in exactly such
    a colour copies that block as it is; any other colour tints the first copy.
    Themes without blocks tint a single white-on-transparent set.
    """

    file: str
    glyph_size: tuple[int, int]
    charset: str
    blocks: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))


@dataclass(frozen=True, slots=True)
class PelletStyle:
    """Describe where and how a theme draws dots and energizers inside a tile.

    The defaults are a 2 px dot at offset (3, 3)
    and a circle energizer (``energizer_rows`` is ``None``). ``energizer_rows``
    lists the pixel width of each row, top to bottom; every row is centred
    horizontally and the block is centred vertically in the tile.
    """

    dot_size: int = 2
    dot_offset: tuple[int, int] = (3, 3)
    energizer_rows: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True)
class PelletSprite:
    """Place a pellet picture: its rect on the sprite sheet and its offset in the tile."""

    rect: tuple[int, int, int, int]
    offset: tuple[int, int] = (0, 0)


@dataclass(frozen=True, slots=True)
class PelletSprites:
    """Optional sprite-sheet pictures for dots and energizers.

    A missing picture falls back to the numeric ``PelletStyle``.
    """

    dot: PelletSprite | None = None
    energizer: PelletSprite | None = None


@dataclass(frozen=True, slots=True)
class AttractLine:
    """One language's name and nickname for a ghost in the title introduction.

    Both are plain text (no quotes or slashes); the scene lays the line out as
    ``NAME---"NICKNAME"``.
    """

    name: str
    nickname: str


@dataclass(frozen=True, slots=True)
class AttractGhost:
    """One ghost of the title introduction: sprite clip, text colour, text per language."""

    animation: str
    color: str
    lines: tuple[AttractLine, ...]


@dataclass(frozen=True, slots=True)
class AttractManifest:
    """Optional title introduction: a header and one entry per ghost.

    Every ghost has one line per language; the lines are shown in list order
    (the manifest decides which language comes first). All text uses charset
    characters only.
    """

    header: str
    ghosts: tuple[AttractGhost, ...]


@dataclass(frozen=True, slots=True)
class ThemeManifest:
    """Hold validated asset references and presentation settings.

    ``door_offset_y`` (optional manifest key) moves the ghost-house door bar down
    from the default position (tile centre minus one pixel) to match wall art.
    ``points`` (optional) maps a score popup value (``"200"`` ... ``"5000"``) to
    its ``(x, y, width, height)`` pixel rect on the sprite sheet; a missing value
    is drawn with the bitmap font instead. An optional ``player.round``
    animation is the full-circle frame shown while a round starts. ``pellets``
    (optional) is a ``PelletStyle`` read from ``dot_size``, ``dot_offset`` and
    ``energizer_rows``. ``pellet_sprites`` (optional) holds ``dot`` and
    ``energizer`` entries, each ``{"rect": [x, y, w, h], "offset": [x, y]}``: the
    picture on the sheet and where it is drawn inside the 8 px tile; it wins over
    ``pellets`` for the entries it has.
    """

    name: str
    version: int
    sprite_sheet: SpriteSheetManifest
    animations: Mapping[str, AnimationManifest]
    font: FontManifest
    colors: Mapping[str, str]
    sounds: Mapping[str, str]
    door_offset_y: int = 0
    points: Mapping[str, tuple[int, int, int, int]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    pellets: PelletStyle = field(default_factory=PelletStyle)
    pellet_sprites: PelletSprites = field(default_factory=PelletSprites)
    attract: AttractManifest | None = None

    @classmethod
    def from_dict(cls, data: object, base_path: Traversable) -> "ThemeManifest":  # ruff: ignore[too-many-locals]
        """Validate a JSON-compatible manifest and collect problems across its sections."""
        validator = _Validator(base_path)
        root = validator.table(data, "manifest")
        name = validator.name(root.get("name"))
        version = validator.version(root.get("version"))

        sheet = validator.table(root.get("sprite_sheet"), "sprite_sheet")
        sheet_file, sheet_size = validator.image(sheet.get("file"), "sprite_sheet.file")
        validator.grid(sheet.get("frame_size"), _FRAME_SIZE, "sprite_sheet.frame_size")
        animations = validator.animations(root.get("animations"), sheet_size)
        font = validator.font(root.get("font"))
        colors = validator.colors(root.get("colors"))
        door_offset_y = validator.door_offset(root.get("door_offset_y", 0))
        points = validator.points(root.get("points"), sheet_size)
        pellets = validator.pellets(root.get("pellets"))
        pellet_sprites = validator.pellet_sprites(root.get("pellet_sprites"), sheet_size)
        attract = validator.attract(root.get("attract"), set(animations), font.charset)
        sounds = {
            key: validator.asset(value, f"sounds.{key}")
            for key, value in validator.entries(root.get("sounds"), "sounds", SOUND_KEYS).items()
        }
        if validator.problems:
            raise ThemeError(validator.problems)
        return cls(
            name,
            version,
            SpriteSheetManifest(sheet_file, _FRAME_SIZE),
            MappingProxyType(animations),
            font,
            MappingProxyType(colors),
            MappingProxyType(sounds),
            door_offset_y,
            MappingProxyType(points),
            pellets,
            pellet_sprites,
            attract,
        )


def _int_list(value: object, length: int) -> list[int] | None:
    """Return ``value`` if it is a list of exactly ``length`` ints (``bool`` excluded)."""
    if isinstance(value, list) and len(value) == length and all(type(v) is int for v in value):
        return cast("list[int]", value)
    return None


def _pair(value: object) -> tuple[int, int] | None:
    pair = _int_list(value, _COORDINATE_LENGTH)
    return None if pair is None else (pair[0], pair[1])


def _is_hex_color(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and _HEX_COLOR.fullmatch(value) is not None


class _Validator:
    def __init__(self, base_path: Traversable) -> None:
        self.base_path = base_path
        self.problems: list[str] = []

    def name(self, value: object) -> str:
        if isinstance(value, str) and value.strip():
            return value
        self.problems.append("name: expected a non-empty string")
        return ""

    def version(self, value: object) -> int:
        if type(value) is int and value == _SCHEMA_VERSION:
            return value
        self.problems.append(f"version: expected schema version {_SCHEMA_VERSION}")
        return _SCHEMA_VERSION

    def door_offset(self, value: object) -> int:
        if type(value) is int and 0 <= value < _DOOR_OFFSET_LIMIT:
            return value
        self.problems.append(
            f"door_offset_y: expected an integer from 0 to {_DOOR_OFFSET_LIMIT - 1}"
        )
        return 0

    def table(self, value: object, label: str) -> dict[str, object]:
        if isinstance(value, dict):
            return cast("dict[str, object]", value)
        self.problems.append(f"{label}: expected an object")
        return {}

    def entries(self, value: object, label: str, required: tuple[str, ...]) -> dict[str, object]:
        table = self.table(value, label)
        self.problems.extend(f"{label}.{key}: missing key" for key in required if key not in table)
        return table

    def asset(self, value: object, label: str) -> str:
        if isinstance(value, str):
            path = PurePosixPath(value)
            if (
                path.parts  # ruff: ignore[too-many-boolean-expressions]
                and not path.is_absolute()
                and ".." not in path.parts
                and not PureWindowsPath(value).drive
                and "\\" not in value
                and "\0" not in value
            ):
                try:
                    if self.base_path.joinpath(value).is_file():
                        return value
                except OSError as exc:
                    self.problems.append(f"{label}: {exc}")
                    return ""
                self.problems.append(f"{label}: missing file {value!r}")
                return ""
        self.problems.append(f"{label}: expected a relative file path inside the theme")
        return ""

    def image(self, value: object, label: str) -> tuple[str, tuple[int, int] | None]:
        file = self.asset(value, label)
        if not file:
            return "", None
        try:
            # Reads only the PNG signature, the IHDR chunk header and the image width and
            # height (two big-endian u32), without decoding the image.
            with self.base_path.joinpath(file).open("rb") as stream:
                header = stream.read(len(_PNG_HEADER) + 8)
            if len(header) == len(_PNG_HEADER) + 8 and header.startswith(_PNG_HEADER):
                width, height = struct.unpack_from(">II", header, len(_PNG_HEADER))
                if width and height:
                    return file, (width, height)
        except OSError as exc:
            self.problems.append(f"{label}: {exc}")
            return file, None
        self.problems.append(f"{label}: {file!r} has an invalid PNG header")
        return file, None

    def grid(self, value: object, expected: tuple[int, int], label: str) -> None:
        if _pair(value) != expected:
            self.problems.append(f"{label}: expected [{expected[0]}, {expected[1]}]")

    def animations(
        self, value: object, sheet_size: tuple[int, int] | None
    ) -> dict[str, AnimationManifest]:
        return {
            key: self.animation(animation, f"animations.{key}", sheet_size)
            for key, animation in self.entries(value, "animations", _ANIMATIONS).items()
        }

    def animation(
        self, value: object, label: str, sheet_size: tuple[int, int] | None
    ) -> AnimationManifest:
        table = self.table(value, label)
        frames = table.get("frames")
        ticks = table.get("ticks_per_frame")
        loop = table.get("loop")
        if type(ticks) is not int or ticks < 1:
            self.problems.append(f"{label}.ticks_per_frame: expected a positive integer")
            ticks = 1
        if not isinstance(loop, bool):
            self.problems.append(f"{label}.loop: expected a boolean")
            loop = False
        if not isinstance(frames, list) or not frames:
            self.problems.append(f"{label}.frames: expected a non-empty list")
            frames = []
        coordinates: list[tuple[int, int]] = []
        for index, frame in enumerate(frames):
            coordinate = _pair(frame)
            frame_label = f"{label}.frames[{index}]"
            if coordinate is None:
                self.problems.append(f"{frame_label}: expected two integer coordinates")
                continue
            if not _frame_fits(coordinate, sheet_size):
                self.problems.append(f"{frame_label}: frame {coordinate} is outside the sheet")
            coordinates.append(coordinate)
        return AnimationManifest(tuple(coordinates), ticks, loop)

    def points(
        self, value: object, sheet_size: tuple[int, int] | None
    ) -> dict[str, tuple[int, int, int, int]]:
        if value is None:
            return {}
        rects: dict[str, tuple[int, int, int, int]] = {}
        for key, rect in self.table(value, "points").items():
            label = f"points.{key}"
            if key not in _POINT_VALUES:
                self.problems.append(f"{label}: unknown score value")
            elif (fitted := _sheet_rect(rect, sheet_size)) is None:
                self.problems.append(f"{label}: expected [x, y, width, height] inside the sheet")
            else:
                rects[key] = fitted
        return rects

    def pellets(self, value: object) -> PelletStyle:
        style = PelletStyle()
        if value is None:
            return style
        table = self.table(value, "pellets")
        size = self._dot_size(table.get("dot_size", style.dot_size), style.dot_size)
        offset = self._dot_offset(table, size, style.dot_offset)
        return PelletStyle(size, offset, self._energizer_rows(table.get("energizer_rows")))

    def _dot_size(self, value: object, default: int) -> int:
        if type(value) is int and 1 <= value <= _TILE:
            return value
        self.problems.append(f"pellets.dot_size: expected an integer from 1 to {_TILE}")
        return default

    def _dot_offset(
        self, table: dict[str, object], size: int, default: tuple[int, int]
    ) -> tuple[int, int]:
        offset = _pair(table["dot_offset"]) if "dot_offset" in table else default
        if offset is not None and all(0 <= axis <= _TILE - size for axis in offset):
            return offset
        self.problems.append("pellets.dot_offset: expected [x, y] keeping the dot inside a tile")
        return default

    def _energizer_rows(self, rows: object) -> tuple[int, ...] | None:
        if rows is None:
            return None
        if (
            isinstance(rows, list)
            and 1 <= len(rows) <= _TILE
            and all(type(row) is int and 1 <= row <= _TILE for row in rows)
        ):
            return tuple(cast("list[int]", rows))
        self.problems.append(
            f"pellets.energizer_rows: expected 1 to {_TILE} row widths from 1 to {_TILE}"
        )
        return None

    def pellet_sprites(self, value: object, sheet_size: tuple[int, int] | None) -> PelletSprites:
        if value is None:
            return PelletSprites()
        table = self.table(value, "pellet_sprites")
        for key in table:
            if key not in {"dot", "energizer"}:
                self.problems.append(f"pellet_sprites.{key}: unknown entry")
        return PelletSprites(
            self._pellet_sprite(table.get("dot"), "dot", sheet_size),
            self._pellet_sprite(table.get("energizer"), "energizer", sheet_size),
        )

    def _pellet_sprite(
        self, value: object, key: str, sheet_size: tuple[int, int] | None
    ) -> PelletSprite | None:
        if value is None:
            return None
        label = f"pellet_sprites.{key}"
        table = self.table(value, label)
        rect = _sheet_rect(table.get("rect"), sheet_size)
        if rect is None:
            self.problems.append(f"{label}.rect: expected [x, y, width, height] inside the sheet")
            return None
        _, _, width, height = rect
        offset = _pair(table["offset"]) if "offset" in table else (0, 0)
        if (
            offset is None
            or width > _TILE
            or height > _TILE
            or not 0 <= offset[0] <= _TILE - width
            or not 0 <= offset[1] <= _TILE - height
        ):
            self.problems.append(
                f"{label}: expected a rect up to {_TILE} px square and an [x, y] offset"
                " keeping it inside a tile"
            )
            return None
        return PelletSprite(rect, offset)

    def attract(
        self, value: object, animation_keys: set[str], charset: str
    ) -> AttractManifest | None:
        if value is None:
            return None
        table = self.table(value, "attract")
        header = self.text(table.get("header"), "attract.header", charset)
        # The title scene lines up each closing nickname quote under the header's last M.
        if "M" not in header:
            self.problems.append(
                "attract.header: needs an M (the nickname quotes line up under it)"
            )
        raw = table.get("ghosts")
        if not isinstance(raw, list) or not raw:
            self.problems.append("attract.ghosts: expected a non-empty list")
            raw = []
        ghosts = [
            self._attract_ghost(item, f"attract.ghosts[{index}]", animation_keys, charset)
            for index, item in enumerate(raw)
        ]
        if len({len(ghost.lines) for ghost in ghosts}) > 1:
            self.problems.append("attract.ghosts: every ghost needs the same number of lines")
        return AttractManifest(header, tuple(ghosts))

    def _attract_ghost(
        self, item: object, label: str, animation_keys: set[str], charset: str
    ) -> AttractGhost:
        entry = self.table(item, label)
        animation = entry.get("animation")
        if not isinstance(animation, str) or animation not in animation_keys:
            self.problems.append(f"{label}.animation: expected a known animation key")
            animation = ""
        color = entry.get("color")
        if not _is_hex_color(color):
            self.problems.append(f"{label}.color: expected a #RRGGBB color")
            color = "#FFFFFF"
        lines = self._attract_lines(entry.get("lines"), label, charset)
        return AttractGhost(animation, color.upper(), lines)

    def _attract_lines(self, raw: object, label: str, charset: str) -> tuple[AttractLine, ...]:
        if not isinstance(raw, list) or not raw:
            self.problems.append(f"{label}.lines: expected a non-empty list")
            return ()
        lines: list[AttractLine] = []
        for number, pair in enumerate(raw):
            where = f"{label}.lines[{number}]"
            if isinstance(pair, list) and len(pair) == _COORDINATE_LENGTH:
                lines.append(
                    AttractLine(
                        self.text(pair[0], f"{where}[0]", charset, plain=True),
                        self.text(pair[1], f"{where}[1]", charset, plain=True),
                    )
                )
            else:
                self.problems.append(f"{where}: expected [name, nickname]")
        return tuple(lines)

    def text(self, value: object, label: str, charset: str, plain: bool = False) -> str:
        if isinstance(value, str) and value and all(char in charset for char in value):
            if not plain or not any(char in value for char in '"/'):
                return value
            self.problems.append(f"{label}: plain text only, the scene adds quotes and dashes")
            return ""
        self.problems.append(f"{label}: expected a non-empty string of font characters")
        return ""

    def font(self, value: object) -> FontManifest:
        table = self.table(value, "font")
        file, size = self.image(table.get("file"), "font.file")
        self.grid(table.get("glyph_size"), _GLYPH_SIZE, "font.glyph_size")
        charset = table.get("charset")
        if not isinstance(charset, str):
            self.problems.append("font.charset: expected a string")
            charset = ""
        missing = [repr(char) for char in _CHARSET if char not in charset]
        if missing:
            self.problems.append(f"font.charset: missing characters {', '.join(missing)}")
        if len(charset) != len(set(charset)):
            self.problems.append("font.charset: duplicate characters")
        if size is not None:
            capacity = (size[0] // _GLYPH_SIZE[0]) * (size[1] // _GLYPH_SIZE[1])
            if capacity < len(charset):
                missing_glyphs = ", ".join(repr(char) for char in charset[capacity:])
                self.problems.append(f"font.charset: sheet has no glyph slots for {missing_glyphs}")
        blocks = self.font_blocks(table.get("blocks"), size, charset)
        return FontManifest(file, _GLYPH_SIZE, charset, MappingProxyType(blocks))

    def font_blocks(
        self, value: object, size: tuple[int, int] | None, charset: str
    ) -> dict[str, int]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.problems.append("font.blocks: expected an object of #RRGGBB to glyph row")
            return {}
        rows_needed, sheet_rows = _block_rows(size, charset)
        blocks: dict[str, int] = {}
        for key, row in value.items():
            problem = _font_block_problem(key, row, rows_needed, sheet_rows)
            if problem is None:
                blocks[key.upper()] = row
            else:
                self.problems.append(f"font.blocks.{key}: {problem}")
        return blocks

    def colors(self, value: object) -> dict[str, str]:
        colors: dict[str, str] = {}
        for key, color in self.entries(value, "colors", _COLORS).items():
            if _is_hex_color(color):
                colors[key] = color
            else:
                self.problems.append(f"colors.{key}: expected a #RRGGBB color")
        return colors


def _frame_fits(frame: tuple[int, int], sheet_size: tuple[int, int] | None) -> bool:
    # Frame coordinates are grid cells (units of _FRAME_SIZE); sheet_size is in pixels.
    x, y = frame
    if x < 0 or y < 0:
        return False
    if sheet_size is None:
        return True
    return (x + 1) * _FRAME_SIZE[0] <= sheet_size[0] and (y + 1) * _FRAME_SIZE[1] <= sheet_size[1]


def _sheet_rect(
    value: object, sheet_size: tuple[int, int] | None
) -> tuple[int, int, int, int] | None:
    """Return ``value`` as an ``(x, y, width, height)`` rect inside the sheet, else ``None``.

    The rect and ``sheet_size`` are both in sprite-sheet pixels; an unknown sheet size accepts
    any rect with a non-negative corner and a positive size.
    """
    rect = _int_list(value, _RECT_LENGTH)
    if rect is None:
        return None
    x, y, width, height = rect
    if x < 0 or y < 0 or width < 1 or height < 1:
        return None
    if sheet_size is not None and (x + width > sheet_size[0] or y + height > sheet_size[1]):
        return None
    return x, y, width, height


def _block_rows(size: tuple[int, int] | None, charset: str) -> tuple[int, int | None]:
    """Return the glyph rows one copy of ``charset`` fills and the rows the sheet holds.

    Both are ``0`` and ``None`` when the font sheet's size is unknown.
    """
    if size is None:
        return 0, None
    columns = size[0] // _GLYPH_SIZE[0]
    # Ceiling division: the glyph rows one copy of the charset fills.
    rows_needed = -(-len(charset) // columns) if columns else 0
    return rows_needed, size[1] // _GLYPH_SIZE[1]


def _font_block_problem(
    key: object, row: object, rows_needed: int, sheet_rows: int | None
) -> str | None:
    if not _is_hex_color(key):
        return "expected a #RRGGBB key"
    if type(row) is not int or row < 0:
        return "expected a glyph row of 0 or more"
    if sheet_rows is not None and row + rows_needed > sheet_rows:
        return "block runs past the end of the sheet"
    return None
