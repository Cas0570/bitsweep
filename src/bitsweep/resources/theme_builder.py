"""Create a theme from one zip of art, font and sounds.

Usage:
    bitsweep-make-theme THEME.zip [--name NAME] [--force] [--dest DIR]

The zip (or a folder) holds, in any sub-folder:

- ``sprites.png`` (required): the sprite sheet.
- ``font.png`` (required): the bitmap font.
- ``maze.png`` (optional): wall artwork; without it the game draws its own walls.
- sound files (optional): ``.wav``, ``.mp3``, ``.ogg`` or ``.flac``; anything but
  16-bit ``.wav`` at the target rate needs ``ffmpeg`` on the PATH.
- ``manifest.json`` or ``manifest.template.json`` (optional): a filled-in copy
  of the fill-in manifest template (``theme_template/manifest.template.json`` in
  the project, also installed with the package). Without one the template's own
  values (its sprite layout) are used.

The manifest's optional ``build`` section says how to cut the sources (sheet
region, transparent colour, wall/door/pellet colours of a maze picture, font
colour blocks, which sound file and blip feeds which sound key); keys starting
with ``_`` are comments. Both are dropped from the written ``manifest.json``.
All arcade-specific names and layout values come from the user's zip, never from this module,
so the project stays original. The theme is written to the user's theme folder
(``~/.bitsweep/themes/<name>/``), where the game finds it next to the themes it
ships with; ``--dest`` writes it somewhere else.
"""

import argparse
import array
import fnmatch
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import wave
import zipfile
import zlib
from collections import Counter, deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import partial
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path, PurePosixPath
from typing import Any

import pygame

from bitsweep.config import settings
from bitsweep.config.constants import (
    DOOR_HEIGHT_PX,
    MAZE_ROW_OFFSET,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TILE_SIZE,
)
from bitsweep.core.geometry import TilePos
from bitsweep.resources.manifest import SOUND_KEYS, ThemeError, ThemeManifest
from bitsweep.resources.theme import ThemeLoader

type Json = dict[str, Any]
type Pixel = tuple[int, int]

TEMPLATE_NAME = "manifest.template.json"
# The installed package carries its own copy of the template, next to this module.
TEMPLATE_PACKAGE = "bitsweep.resources"
# A source checkout keeps the template (and its guide) in the project's theme_template folder.
SOURCE_TEMPLATE_DIR = Path(__file__).resolve().parents[3] / "theme_template"
MANIFEST_NAMES = ("manifest.json", TEMPLATE_NAME)
SPRITES = "sprites.png"
FONT = "font.png"
MAZE = "maze.png"
AUDIO_SUFFIXES = (".wav", ".mp3", ".ogg", ".flac")
NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
BLOCK_REFERENCE = re.compile(r"@font\.block\.(\d+)")

# Defaults; the template's guide lists the same values.
DEFAULT_SAMPLE_RATE = 44_100
DEFAULT_PEAK = 12_000  # about -8.7 dB of full scale
MIN_SAMPLE_RATE = 8_000  # Hz; the lowest sample rate a build accepts
MAX_PEAK = 32_767  # the largest 16-bit sample
SILENCE_THRESHOLD = 100  # amplitude (of 32768) below which a sample counts as silence
BLIP_GAP_SECONDS = 0.01  # a silent run this long separates two blips
MISSING_SOUND_SECONDS = 0.1  # a sound key without a file gets this much silence
MAZE_TOP = MAZE_ROW_OFFSET * TILE_SIZE  # a maze-only picture goes below the three top text rows
# Limits on what one zip or folder may hold; a real theme has about 20 files and a few MiB.
MAX_MEMBER_BYTES = 32 * 1024 * 1024
MAX_MEMBERS = 500
MAX_TOTAL_BYTES = 4 * MAX_MEMBER_BYTES
_ENCRYPTED_FLAG = 0x1  # bit 0 of a zip member's general-purpose flags
# What reading a damaged or unsupported zip member can raise, besides ``BadZipFile``.
_ZIP_READ_ERRORS = (zipfile.BadZipFile, NotImplementedError, zlib.error, EOFError)


class BuildError(Exception):
    """A source is missing or unusable; no theme folder was changed."""


# --- reading the zip --------------------------------------------------------------------------


type _Entry = tuple[str, int, Callable[[], bytes]]  # path inside the source, size, reader


def read_sources(source: Path) -> dict[str, bytes]:
    """Return every file of a zip or folder by its base name (folders inside are ignored)."""
    if source.is_dir():
        return _collect(_folder_entries(source), source.name)
    if not source.is_file():
        raise BuildError(f"{source} does not exist")
    try:
        with zipfile.ZipFile(source) as archive:
            return _collect(_zip_entries(archive), source.name)
    except _ZIP_READ_ERRORS as exc:
        raise BuildError(f"{source} is not a readable zip file: {exc}") from exc


def _folder_entries(folder: Path) -> Iterator[_Entry]:
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            yield path.relative_to(folder).as_posix(), path.stat().st_size, path.read_bytes


def _zip_entries(archive: zipfile.ZipFile) -> Iterator[_Entry]:
    for info in archive.infolist():
        if not info.is_dir():
            yield info.filename, info.file_size, partial(_read_member, archive, info)


def _collect(entries: Iterable[_Entry], source_name: str) -> dict[str, bytes]:
    """Read ``entries`` by base name, skipping hidden files and enforcing the size limits."""
    members: dict[str, bytes] = {}
    total = 0
    for name, size, read in entries:
        parts = PurePosixPath(name.replace("\\", "/")).parts
        if not parts or parts[0] == "__MACOSX" or parts[-1].startswith("."):
            continue
        base = parts[-1]
        if base in members:
            raise BuildError(f"{source_name} holds more than one {base}")
        if size > MAX_MEMBER_BYTES:
            raise BuildError(f"{name} is too large")
        if len(members) >= MAX_MEMBERS:
            raise BuildError(f"{source_name} holds more than {MAX_MEMBERS} files")
        total += size
        if total > MAX_TOTAL_BYTES:
            raise BuildError(f"{source_name} holds more than {MAX_TOTAL_BYTES} bytes")
        members[base] = read()
    return members


def _read_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    if info.flag_bits & _ENCRYPTED_FLAG:
        raise BuildError(f"{info.filename} is encrypted; use a zip without a password")
    return archive.read(info)


def strip_comments(value: Any) -> Any:
    """Drop every object key that starts with ``_`` (template comments), recursively."""
    if isinstance(value, dict):
        return {k: strip_comments(v) for k, v in value.items() if not k.startswith("_")}
    if isinstance(value, list):
        return [strip_comments(item) for item in value]
    return value


def template_file() -> Traversable:
    """Return the fill-in manifest template: the installed package's copy, else the checkout's."""
    packaged = files(TEMPLATE_PACKAGE).joinpath(TEMPLATE_NAME)
    return packaged if packaged.is_file() else SOURCE_TEMPLATE_DIR / TEMPLATE_NAME


def load_template() -> Json:
    """Return the template manifest with its comments removed."""
    text = template_file().read_text(encoding="utf-8")
    data: Json = strip_comments(json.loads(text))
    return data


def source_manifest(members: Mapping[str, bytes]) -> Json:
    """Return the zip's manifest (comments removed) or the template's values."""
    for name in MANIFEST_NAMES:
        if name in members:
            try:
                data = json.loads(members[name].decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise BuildError(f"{name} is not valid JSON: {exc}") from exc
            if not isinstance(data, dict):
                raise BuildError(f"{name} must hold a JSON object")
            result: Json = strip_comments(data)
            return result
    template = load_template()
    del template["name"]  # the theme name is the display name then
    return template


def _table(value: object, label: str) -> Json:
    """Return a JSON object option (``{}`` when left out) or raise a ``BuildError``."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise BuildError(f"{label}: expected an object")
    return value


def _image(members: Mapping[str, bytes], name: str) -> pygame.Surface:
    try:
        return pygame.image.load(io.BytesIO(members[name]), name)
    except pygame.error as exc:
        raise BuildError(f"{name} is not a readable image: {exc}") from exc


def _color(value: object, label: str) -> tuple[int, int, int] | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise BuildError(f"{label}: expected a #RRGGBB colour")
    color = pygame.Color(value)
    return color.r, color.g, color.b


def _rect(value: object, image: pygame.Surface, label: str) -> pygame.Rect:
    if value is None:
        return image.get_rect()
    if (
        not isinstance(value, list)
        or len(value) != 4  # noqa: PLR2004 - x, y, width, height
        or not all(type(item) is int for item in value)
    ):
        raise BuildError(f"{label}: expected [x, y, width, height]")
    rect = pygame.Rect(value)
    if rect.width < 1 or rect.height < 1 or not image.get_rect().contains(rect):
        raise BuildError(f"{label}: {value} is not inside the {image.get_size()} picture")
    return rect


def _hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


# --- sprite sheet, maze and pellets -----------------------------------------------------------


def cut_region(
    image: pygame.Surface,
    region: pygame.Rect,
    transparent: tuple[int, int, int] | None,
    extra_height: int = 0,
) -> pygame.Surface:
    """Copy ``region`` exactly (alpha included) onto a new transparent surface.

    Pixels of the ``transparent`` colour stay clear; ``extra_height`` adds empty
    rows at the bottom.
    """
    out = pygame.Surface((region.width, region.height + extra_height), pygame.SRCALPHA)
    if transparent is None:
        pixels = pygame.image.tobytes(image.subsurface(region), "RGBA")
        pixels += bytes(region.width * extra_height * 4)
        return pygame.image.frombytes(pixels, out.get_size(), "RGBA")
    for y in range(region.height):
        for x in range(region.width):
            color = image.get_at((region.x + x, region.y + y))
            if color[:3] != transparent:
                out.set_at((x, y), color)
    return out


def extract_walls(
    image: pygame.Surface,
    region: pygame.Rect,
    wall: tuple[int, int, int],
    min_component: int,
    top: int,
) -> pygame.Surface:
    """Return a screen-sized picture holding only the wall-coloured pixels of ``region``.

    Groups of touching wall pixels smaller than ``min_component`` are dropped.
    """
    pixels = {
        (x, y)
        for y in range(region.height)
        for x in range(region.width)
        if image.get_at((region.x + x, region.y + y))[:3] == wall
    }
    out = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    seen: set[Pixel] = set()
    for start in sorted(pixels):
        if start in seen:
            continue
        component = [start]
        queue = deque([start])
        seen.add(start)
        while queue:
            x, y = queue.popleft()
            # 8-neighbour groups: diagonal pixels at rounded corners belong to the same wall line.
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nxt = (x + dx, y + dy)
                    if nxt in pixels and nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
                        component.append(nxt)
        if len(component) >= min_component:
            for x, y in component:
                out.set_at((x, y + top), (*wall, 255))
    return out


def place_maze(
    image: pygame.Surface,
    region: pygame.Rect,
    transparent: tuple[int, int, int] | None,
    top: int,
) -> pygame.Surface:
    """Return a screen-sized picture with ``region`` copied exactly ``top`` pixels down."""
    part = pygame.image.tobytes(cut_region(image, region, transparent), "RGBA")
    row = SCREEN_WIDTH * 4
    pixels = bytearray(row * SCREEN_HEIGHT)
    width = region.width * 4
    for y in range(region.height):
        start = (top + y) * row
        pixels[start : start + width] = part[y * width : (y + 1) * width]
    return pygame.image.frombytes(bytes(pixels), (SCREEN_WIDTH, SCREEN_HEIGHT), "RGBA")


def door_offset(
    image: pygame.Surface, region: pygame.Rect, door: tuple[int, int, int], top: int
) -> int:
    """Return how many pixels below the default door bar the picture draws its door."""
    rows = [
        y
        for y in range(region.height)
        for x in range(region.width)
        if image.get_at((region.x + x, region.y + y))[:3] == door
    ]
    if not rows:
        raise BuildError(f"build.maze.door_color {_hex(door)} is not in the maze picture")
    first = min(rows) + top
    # The game draws the door bar centred on the tile centre, so its top row is
    # ``center.y - DOOR_HEIGHT_PX // 2``; the offset is measured from that row.
    return first - (TilePos(0, first // TILE_SIZE).center.y - DOOR_HEIGHT_PX // 2)


def _pellet_groups(
    image: pygame.Surface, region: pygame.Rect, pellet: tuple[int, int, int]
) -> list[list[Pixel]]:
    pixels = {
        (x, y)
        for y in range(region.height)
        for x in range(region.width)
        if image.get_at((region.x + x, region.y + y))[:3] == pellet
    }
    groups: list[list[Pixel]] = []
    while pixels:
        start = pixels.pop()
        group = [start]
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nxt in pixels:
                    pixels.remove(nxt)
                    group.append(nxt)
                    queue.append(nxt)
        groups.append(group)
    return groups


def cut_pellets(
    image: pygame.Surface,
    region: pygame.Rect,
    pellet: tuple[int, int, int],
    sheet: pygame.Surface,
    *,
    top: int,
    cell: int,
) -> Json:
    """Copy the smallest and largest pellet-coloured groups to sheet row ``top``.

    Each picture keeps its place inside its 8 px tile, so the manifest offset is
    ``[0, 0]``; the dot goes to x = 0, the energizer to x = ``cell``.
    """
    groups = _pellet_groups(image, region, pellet)
    if not groups:
        raise BuildError(f"build.maze.pellet_color {_hex(pellet)} is not in the maze picture")
    entries: Json = {}
    for key, group, left in (
        ("dot", min(groups, key=len), 0),
        ("energizer", max(groups, key=len), cell),
    ):
        # Snap to the 8 px tile grid of the region (not of the source image), so the region
        # must start on a tile boundary for the copied pellet to line up with its tile.
        box_x = min(x for x, _ in group) // TILE_SIZE * TILE_SIZE
        box_y = min(y for _, y in group) // TILE_SIZE * TILE_SIZE
        for x, y in group:
            color = image.get_at((region.x + x, region.y + y))
            sheet.set_at((left + x - box_x, top + y - box_y), color)
        entries[key] = {"rect": [left, top, TILE_SIZE, TILE_SIZE], "offset": [0, 0]}
    return entries


def used_rects(manifest: Json) -> list[pygame.Rect]:
    """Return every sheet rect the manifest references (frames, popups, pellets)."""
    width, height = manifest["sprite_sheet"]["frame_size"]
    rects = [
        pygame.Rect(col * width, row * height, width, height)
        for clip in manifest["animations"].values()
        for col, row in clip["frames"]
    ]
    rects += [pygame.Rect(rect) for rect in manifest.get("points", {}).values()]
    rects += [pygame.Rect(entry["rect"]) for entry in manifest.get("pellet_sprites", {}).values()]
    return rects


def blank_unused(sheet: pygame.Surface, rects: list[pygame.Rect]) -> None:
    """Make every pixel of ``sheet`` outside ``rects`` fully transparent.

    Nothing is moved, so the manifest's frame and sprite rects stay valid.
    """
    keep = pygame.Surface(sheet.get_size(), pygame.SRCALPHA)
    for rect in rects:
        keep.blit(sheet, rect.topleft, rect)
    sheet.fill((0, 0, 0, 0))
    sheet.blit(keep, (0, 0))


# --- font -------------------------------------------------------------------------------------


def _glyph_size(font: Json) -> tuple[int, int]:
    value = font.get("glyph_size", [8, 8])
    if (
        not isinstance(value, list)
        or len(value) != 2  # noqa: PLR2004 - width, height
        or not all(type(item) is int and item > 0 for item in value)
    ):
        raise BuildError("font.glyph_size: expected [width, height] in pixels, both from 1")
    return value[0], value[1]


def cut_font(image: pygame.Surface, font: Json, options: Json) -> tuple[pygame.Surface, Json]:
    """Return the cleaned font sheet and the manifest ``font`` entry.

    ``options`` (``build.font``): ``transparent`` colour, ``keep`` (only the cells
    of these characters are copied; default every cell) and ``block_rows`` (the
    sheet repeats the charset every ``block_rows`` glyph rows in another colour;
    each block's most common colour becomes a ``font.blocks`` entry that maps the colour
    to the block's first glyph row, so the game can draw text in that exact colour
    untinted).
    """
    glyph = _glyph_size(font)
    charset = font.get("charset")
    if not isinstance(charset, str) or not charset:
        raise BuildError("font.charset: expected a string")
    transparent = _color(options.get("transparent"), "build.font.transparent")
    keep = options.get("keep")
    block_rows = options.get("block_rows")
    entry = {**font, "file": FONT}
    if keep is None and block_rows is None:
        return cut_region(image, image.get_rect(), transparent), entry
    cells = _glyph_cells(
        charset, set(charset if keep is None else keep), image.get_width() // glyph[0]
    )
    sheet = _FontSheet(image, pygame.Surface(image.get_size(), pygame.SRCALPHA), glyph, transparent)
    if block_rows:
        entry["blocks"] = _copy_blocks(sheet, cells, block_rows)
    else:
        _copy_cells(sheet, cells, 0)
    return sheet.out, entry


@dataclass(frozen=True, slots=True)
class _FontSheet:
    """The source font sheet, the sheet being written, the glyph size and the clear colour."""

    image: pygame.Surface
    out: pygame.Surface
    glyph: tuple[int, int]
    transparent: tuple[int, int, int] | None


def _glyph_cells(charset: str, kept: set[str], columns: int) -> list[Pixel]:
    """Return the (column, glyph row) cell of every kept character, in charset order."""
    return [
        (index % columns, index // columns) for index, char in enumerate(charset) if char in kept
    ]


def _copy_blocks(sheet: _FontSheet, cells: list[Pixel], block_rows: object) -> dict[str, int]:
    """Copy the kept cells of every colour block; return ``font.blocks`` (colour -> first row).

    ``block_rows`` and the returned first rows count glyph rows, not pixels. A value that is not
    a positive int is read as one block covering the whole sheet.
    """
    height = sheet.image.get_height()
    rows = block_rows if isinstance(block_rows, int) and block_rows > 0 else height
    blocks: dict[str, int] = {}
    for block in range(max(1, height // sheet.glyph[1] // rows)):
        first_row = block * rows
        colors = _copy_cells(sheet, cells, first_row)
        if not colors:
            raise BuildError(f"font block {block} holds no glyph pixels")
        key = _hex(colors.most_common(1)[0][0])
        if key in blocks:
            raise BuildError(f"font blocks {blocks[key] // rows} and {block} share {key}")
        blocks[key] = first_row
    return blocks


def _copy_cells(
    sheet: _FontSheet, cells: list[Pixel], first_row: int
) -> Counter[tuple[int, int, int]]:
    """Copy the visible pixels of ``cells`` (glyph rows from ``first_row``) and count their colours.

    Pixels are visited in cell, row, column order; that order breaks ties between equally
    common colours.
    """
    width, height = sheet.glyph
    colors: Counter[tuple[int, int, int]] = Counter()
    for col, row in cells:
        left, top = col * width, (first_row + row) * height
        for y in range(top, top + height):
            for x in range(left, left + width):
                pixel = sheet.image.get_at((x, y))
                if pixel.a and pixel[:3] != sheet.transparent:
                    sheet.out.set_at((x, y), pixel)
                    colors[(pixel.r, pixel.g, pixel.b)] += 1
    return colors


def resolve_block_colors(manifest: Json) -> None:
    """Replace ``@font.block.N`` colour values with the N-th font block's colour."""
    blocks = list(manifest.get("font", {}).get("blocks", {}))

    def resolve(value: object, label: str) -> object:
        if not isinstance(value, str):
            return value
        match = BLOCK_REFERENCE.fullmatch(value)
        if match is None:
            return value
        index = int(match.group(1))
        if index >= len(blocks):
            raise BuildError(f"{label}: {value} but the font has {len(blocks)} colour blocks")
        return blocks[index]

    colors = manifest.get("colors", {})
    for key, value in colors.items():
        colors[key] = resolve(value, f"colors.{key}")
    attract = manifest.get("attract")
    if isinstance(attract, dict):
        for index, ghost in enumerate(attract.get("ghosts", [])):
            if isinstance(ghost, dict):
                ghost["color"] = resolve(ghost.get("color"), f"attract.ghosts[{index}].color")


# --- sounds -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SoundSource:
    """Which file feeds a sound key and how it is cut."""

    pattern: str
    blip: int | None = None
    trim: bool = True
    normalize: bool = True


def sound_sources(options: Json) -> dict[str, SoundSource]:
    """Return the source of every sound key (default: a file named like the key)."""
    table = _table(options.get("sounds"), "build.sounds")
    sources: dict[str, SoundSource] = {}
    for key in SOUND_KEYS:
        value = table.get(key, f"{key}.*")
        if isinstance(value, str):
            sources[key] = SoundSource(value)
        elif isinstance(value, dict) and isinstance(value.get("file"), str):
            blip = value.get("blip")
            if blip is not None and (type(blip) is not int or blip < 0):
                raise BuildError(f"build.sounds.{key}.blip: expected a number from 0")
            sources[key] = SoundSource(
                value["file"],
                blip,
                bool(value.get("trim", True)),
                bool(value.get("normalize", True)),
            )
        else:
            raise BuildError(f"build.sounds.{key}: expected a file pattern or {{'file': ...}}")
    unknown = sorted(set(table) - set(SOUND_KEYS))
    if unknown:
        raise BuildError(f"build.sounds: unknown sound keys {', '.join(unknown)}")
    return sources


def find_audio(members: Mapping[str, bytes], pattern: str) -> str | None:
    """Return the one audio file whose name matches ``pattern`` (``None`` when there is none)."""
    found = [
        name
        for name in sorted(members)
        if name.lower().endswith(AUDIO_SUFFIXES) and fnmatch.fnmatchcase(name, pattern)
    ]
    if len(found) > 1:
        raise BuildError(f"sound pattern {pattern!r} matches {', '.join(found)}")
    return found[0] if found else None


def decode(name: str, data: bytes, rate: int) -> array.array[int]:
    """Decode audio to mono 16-bit samples at ``rate`` (ffmpeg, or plain WAV without it)."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is not None:
        command = [ffmpeg, "-v", "error", "-i", "-", "-ac", "1", "-ar", str(rate), "-f", "s16le"]
        result = subprocess.run([*command, "-"], input=data, capture_output=True, check=False)
        if result.returncode != 0:
            raise BuildError(f"{name}: {result.stderr.decode(errors='replace').strip()}")
        samples = array.array("h")
        # Drop a trailing odd byte: ffmpeg output may end mid-sample, which array("h") rejects.
        samples.frombytes(result.stdout[: len(result.stdout) // 2 * 2])
        if sys.byteorder == "big":
            samples.byteswap()
        return samples
    if not name.lower().endswith(".wav"):
        raise BuildError(f"{name}: install ffmpeg to convert this file")
    return _read_wav(name, data, rate)


def _read_wav(name: str, data: bytes, rate: int) -> array.array[int]:
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            channels, width, frame_rate = (
                source.getnchannels(),
                source.getsampwidth(),
                source.getframerate(),
            )
            frames = source.readframes(source.getnframes())
    except (wave.Error, EOFError) as exc:
        raise BuildError(f"{name}: {exc}") from exc
    if width != 2 or frame_rate != rate:  # noqa: PLR2004 - 16-bit samples
        raise BuildError(f"{name}: needs 16-bit {rate} Hz audio, or ffmpeg to convert it")
    samples = array.array("h")
    samples.frombytes(frames)
    if sys.byteorder == "big":
        samples.byteswap()
    if channels == 1:
        return samples
    return array.array(
        "h",
        (
            round(sum(samples[i : i + channels]) / channels)
            for i in range(0, len(samples), channels)
        ),
    )


def trim(samples: array.array[int]) -> array.array[int]:
    """Drop the silence before the first and after the last audible sample."""
    loud = [i for i, value in enumerate(samples) if abs(value) >= SILENCE_THRESHOLD]
    if not loud:
        return array.array("h")
    return samples[loud[0] : loud[-1] + 1]


def blips(samples: array.array[int], rate: int) -> list[array.array[int]]:
    """Split a clip into its audible runs, separated by ``BLIP_GAP_SECONDS`` of silence."""
    gap = round(rate * BLIP_GAP_SECONDS)
    runs: list[array.array[int]] = []
    start: int | None = None
    last_loud = 0
    for i, value in enumerate(samples):
        if abs(value) >= SILENCE_THRESHOLD:
            if start is None:
                start = i
            last_loud = i
        elif start is not None and i - last_loud >= gap:
            runs.append(samples[start : last_loud + 1])
            start = None
    if start is not None:
        runs.append(samples[start : last_loud + 1])
    return runs


def normalize(samples: array.array[int], peak: int) -> array.array[int]:
    """Scale a clip so its largest sample is ``peak``."""
    top = max((abs(value) for value in samples), default=0)
    if top == 0:
        return samples
    return array.array("h", (round(value * peak / top) for value in samples))


def write_wav(path: Path, samples: array.array[int], rate: int) -> None:
    """Write mono 16-bit samples as a WAV file."""
    data = array.array("h", samples)
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data.tobytes())


def _audio_settings(options: Json) -> tuple[int, int]:
    """Return the checked ``build.audio`` sample rate (Hz) and normalising peak."""
    audio = _table(options.get("audio"), "build.audio")
    rate = audio.get("sample_rate", DEFAULT_SAMPLE_RATE)
    peak = audio.get("peak", DEFAULT_PEAK)
    if (
        type(rate) is not int
        or rate < MIN_SAMPLE_RATE
        or type(peak) is not int
        or not 1 <= peak <= MAX_PEAK
    ):
        raise BuildError(
            f"build.audio: expected sample_rate >= {MIN_SAMPLE_RATE} and peak 1..{MAX_PEAK}"
        )
    return rate, peak


def _cut_clip(name: str, data: bytes, source: SoundSource, rate: int) -> array.array[int]:
    """Decode one sound file and trim it or pick its blip as ``source`` says."""
    clip = decode(name, data, rate)
    if source.trim:
        clip = trim(clip)
    if source.blip is not None:
        parts = blips(clip, rate)
        if len(parts) <= source.blip:
            raise BuildError(f"{name}: has {len(parts)} blips, needs blip {source.blip}")
        clip = parts[source.blip]
    if len(clip) == 0:
        raise BuildError(f"{name}: silent")
    return clip


def build_sounds(members: Mapping[str, bytes], options: Json, folder: Path) -> list[str]:
    """Write ``<key>.wav`` for every sound key; return the keys that got silence."""
    rate, peak = _audio_settings(options)
    silent: list[str] = []
    for key, source in sound_sources(options).items():
        name = find_audio(members, source.pattern)
        if name is None:
            silent.append(key)
            clip = array.array("h", [0] * round(rate * MISSING_SOUND_SECONDS))
        else:
            clip = _cut_clip(name, members[name], source, rate)
            if source.normalize:
                clip = normalize(clip, peak)
        write_wav(folder / f"{key}.wav", clip, rate)
    return silent


# --- the whole theme --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BuildReport:
    """What a build did: the theme folder and the sound keys that got silence."""

    folder: Path
    silent_sounds: tuple[str, ...]


def check_required(members: Mapping[str, bytes], build: Json) -> None:
    """Raise one ``BuildError`` that lists every missing required file."""
    required = [SPRITES, FONT]
    maze_source = _table(build.get("maze"), "build.maze").get("source")
    if isinstance(maze_source, str):
        required.append(maze_source)
    missing = sorted({name for name in required if name not in members})
    if missing:
        raise BuildError(f"the zip is missing {', '.join(missing)}")


def _maze_picture(
    members: Mapping[str, bytes], options: Json
) -> tuple[pygame.Surface, pygame.Rect, int] | None:
    source = options.get("source", MAZE if MAZE in members else None)
    if source is None:
        return None
    if not isinstance(source, str):
        raise BuildError("build.maze.source: expected a file name")
    image = _image(members, source)
    region = _rect(options.get("region"), image, "build.maze.region")
    default_top = 0 if region.height == SCREEN_HEIGHT else MAZE_TOP
    top = options.get("top", default_top)
    if type(top) is not int or top < 0 or top + region.height > SCREEN_HEIGHT:
        raise BuildError("build.maze.top: the maze picture must fit on the screen")
    if region.width > SCREEN_WIDTH:
        raise BuildError(f"build.maze.region: wider than the {SCREEN_WIDTH} px screen")
    return image, region, top


def _maze_art(
    image: pygame.Surface, region: pygame.Rect, options: Json, top: int
) -> pygame.Surface:
    """Return the screen-sized wall picture: walls of one colour, or the whole region."""
    wall = _color(options.get("wall_color"), "build.maze.wall_color")
    if wall is None:
        transparent = _color(options.get("transparent"), "build.maze.transparent")
        return place_maze(image, region, transparent, top)
    min_component = options.get("min_component", 0)
    if type(min_component) is not int or min_component < 0:
        raise BuildError("build.maze.min_component: expected a number from 0")
    return extract_walls(image, region, wall, min_component, top)


def _build_maze(
    members: Mapping[str, bytes],
    options: Json,
    manifest: Json,
    folder: Path,
    *,
    sheet: pygame.Surface,
    sheet_height: int,
    frame: int,
) -> None:
    """Write ``maze.png`` and measure the door and pellets into ``manifest``, if there is a maze.

    Pellet sprites are cut into a new row of ``sheet`` below its first ``sheet_height`` pixels,
    in cells of ``frame`` pixels.
    """
    pellet_color = _color(options.get("pellet_color"), "build.maze.pellet_color")
    maze = _maze_picture(members, options)
    if maze is None:
        if pellet_color is not None or "door_color" in options:
            raise BuildError("build.maze needs maze.png or build.maze.source to measure colours")
        return
    image, region, top = maze
    pygame.image.save(_maze_art(image, region, options, top), str(folder / MAZE))
    door = _color(options.get("door_color"), "build.maze.door_color")
    if door is not None:
        manifest["door_offset_y"] = door_offset(image, region, door, top)
    if pellet_color is not None:
        manifest.pop("pellets", None)
        manifest["pellet_sprites"] = cut_pellets(
            image, region, pellet_color, sheet, top=sheet_height, cell=frame
        )


def build_into(members: Mapping[str, bytes], name: str, folder: Path) -> tuple[str, ...]:
    """Write a complete theme for ``members`` into the empty ``folder``; return silent keys."""
    manifest = source_manifest(members)
    build = _table(manifest.pop("build", None), "build")
    check_required(members, build)
    manifest.setdefault("name", name)
    sheet_options = _table(build.get("sprites"), "build.sprites")
    maze_options = _table(build.get("maze"), "build.maze")
    font_options = _table(build.get("font"), "build.font")
    frame = manifest.get("sprite_sheet", {}).get("frame_size", [16, 16])[1]

    sprites = _image(members, SPRITES)
    region = _rect(sheet_options.get("region"), sprites, "build.sprites.region")
    transparent = _color(sheet_options.get("transparent"), "build.sprites.transparent")
    pellet_color = _color(maze_options.get("pellet_color"), "build.maze.pellet_color")
    sheet = cut_region(sprites, region, transparent, frame if pellet_color else 0)

    _build_maze(
        members,
        maze_options,
        manifest,
        folder,
        sheet=sheet,
        sheet_height=region.height,
        frame=frame,
    )
    font_sheet, manifest["font"] = cut_font(
        _image(members, FONT), manifest.get("font", {}), font_options
    )
    resolve_block_colors(manifest)
    manifest["sprite_sheet"] = {**manifest.get("sprite_sheet", {}), "file": SPRITES}
    if sheet_options.get("blank_unused", False):
        try:
            blank_unused(sheet, used_rects(manifest))
        except (KeyError, TypeError, ValueError) as exc:
            raise BuildError(f"build.sprites.blank_unused: bad manifest rects ({exc})") from exc
    pygame.image.save(sheet, str(folder / SPRITES))
    pygame.image.save(font_sheet, str(folder / FONT))
    silent = build_sounds(members, build, folder)
    manifest["sounds"] = {key: f"{key}.wav" for key in SOUND_KEYS}
    try:
        ThemeManifest.from_dict(manifest, folder)
    except ThemeError as exc:
        raise BuildError(str(exc)) from exc
    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    (folder / "manifest.json").write_text(text, encoding="utf-8", newline="\n")
    return tuple(silent)


def check_name(name: str, themes_dir: Path, force: bool) -> str | None:
    """Return why ``name`` cannot be used for a new theme, or ``None`` when it can."""
    if not NAME_PATTERN.fullmatch(name):
        return "use letters, digits, '-' and '_' only"
    if (themes_dir / name).exists() and not force:
        return f"theme {name!r} already exists (use --force to replace it)"
    return None


def create_theme(source: Path, name: str, themes_dir: Path, force: bool = False) -> BuildReport:
    """Build theme ``name`` from ``source`` (zip or folder) into ``themes_dir/name``.

    The theme is built in a temporary folder and replaces the target only when
    the whole build succeeded.
    """
    problem = check_name(name, themes_dir, force)
    if problem is not None:
        raise BuildError(problem)
    members = read_sources(source)
    pygame.init()
    themes_dir.mkdir(parents=True, exist_ok=True)
    target = themes_dir / name
    work = Path(tempfile.mkdtemp(prefix=f".{name}-build-", dir=themes_dir))
    try:
        staged = work / "theme"
        staged.mkdir()
        silent = build_into(members, name, staged)
        backup = work / "previous"
        if target.exists():
            target.rename(backup)
        try:
            staged.rename(target)
        except OSError:
            if backup.exists():
                backup.rename(target)
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return BuildReport(target, silent)


def ask_name(themes_dir: Path, force: bool, ask: Callable[[str], str] = input) -> str:
    """Ask for a theme name until a usable one is given."""
    while True:
        name = ask("Theme name (letters, digits, - and _): ").strip()
        problem = check_name(name, themes_dir, force)
        if problem is None:
            return name
        sys.stderr.write(f"{problem}\n")


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and create a theme."""
    user_themes = settings.USER_THEMES_DIR
    parser = argparse.ArgumentParser(
        prog=settings.MAKE_THEME_COMMAND,
        description=(
            "Create a theme from one zip of art, font and sounds. "
            f"Guide and fill-in manifest: {settings.THEME_GUIDE_URL}"
        ),
    )
    parser.add_argument("zip", nargs="?", type=Path, help="zip (or folder) with the theme files")
    parser.add_argument("--name", help="theme folder name; asked for when left out")
    parser.add_argument("--force", action="store_true", help="replace an existing theme")
    parser.add_argument(
        "--dest",
        type=Path,
        default=user_themes,
        help="folder to create the theme in (default: %(default)s, where the game finds it)",
    )
    args = parser.parse_args(argv)
    if args.zip is None:
        parser.error("give a zip file")
    if args.name is None:
        if not sys.stdin.isatty():
            parser.error("--name is required when not run interactively")
        args.name = ask_name(args.dest, args.force)
    try:
        report = create_theme(args.zip, args.name, args.dest, args.force)
    except (BuildError, OSError) as exc:
        sys.stderr.write(f"{parser.prog}: {exc}\nNo theme was changed.\n")
        return 1
    sys.stdout.write(f"created {report.folder}\n")
    if report.silent_sounds:
        sys.stdout.write(f"no sound file for: {', '.join(report.silent_sounds)} (silent)\n")
    if ThemeLoader.searches(args.dest):
        play = f"{settings.GAME_COMMAND} --theme {args.name}"
        sys.stdout.write(f"play it with: {play} (or pick it in Settings)\n")
    else:
        sys.stdout.write(f"the game does not look in {args.dest}; move it to {user_themes}\n")
    return 0
