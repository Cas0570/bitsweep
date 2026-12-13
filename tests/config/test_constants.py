"""Consistency checks for config/constants.py against the gameplay spec.

Covers the screen size, key positions, the tunnel, scatter targets, scoring and the
table of estimated values.
"""

import importlib
import re
from pathlib import Path

from pacman.config import constants as c
from pacman.core.geometry import TilePos


def test_screen_size() -> None:
    assert (c.SCREEN_WIDTH, c.SCREEN_HEIGHT) == (224, 288)
    # 3 score rows, the 31 maze rows, then 2 rows for lives and bonus icons.
    assert c.MAZE_ROW_OFFSET + 31 + 2 == c.SCREEN_ROWS


def test_base_speed_per_tick() -> None:
    assert abs(c.BASE_SPEED_PX_PER_TICK - 1.2626262708) < 1e-9


# Start, house and bonus positions sit on the tiles the spec names.
def test_key_locations_are_on_their_tiles() -> None:
    assert c.PLAYER_START.tile == TilePos(13, 26)
    assert c.HOUSE_EXIT.tile == TilePos(13, 14)
    assert c.HOUSE_SLOT_CENTER.tile == TilePos(13, 17)
    assert c.HOUSE_SLOT_LEFT.tile == TilePos(11, 17)
    assert c.HOUSE_SLOT_RIGHT.tile == TilePos(15, 17)
    assert c.BONUS_POSITION.tile == c.BONUS_TILE
    assert c.BONUS_TILE.row == c.MESSAGE_ROW


# "Between tiles 13 and 14" means halfway between the two tile centers.
def test_centered_positions_sit_between_tiles_13_and_14() -> None:
    halfway = (TilePos(13, 0).center.x + TilePos(14, 0).center.x) // 2
    for pos in (c.PLAYER_START, c.HOUSE_EXIT, c.HOUSE_SLOT_CENTER, c.BONUS_POSITION):
        assert pos.x == halfway
    assert c.HOUSE_EXIT.y == c.EYES_TARGET_TILE.center.y
    assert halfway == c.HOUSE_ENTRY_X


def test_house_slots_are_two_tiles_apart() -> None:
    step = 2 * c.TILE_SIZE
    assert c.HOUSE_SLOT_CENTER.x - c.HOUSE_SLOT_LEFT.x == step
    assert c.HOUSE_SLOT_RIGHT.x - c.HOUSE_SLOT_CENTER.x == step


# The tunnel wraps actors through tiles hidden off both screen edges; ghosts may not
# turn up on four tiles.
def test_tunnel_wrap_covers_hidden_tiles() -> None:
    hidden_px = c.TUNNEL_HIDDEN_TILES * c.TILE_SIZE
    assert -hidden_px == c.TUNNEL_WRAP_MIN_X
    assert c.SCREEN_WIDTH + hidden_px == c.TUNNEL_WRAP_MAX_X
    assert len(c.NO_UP_TILES) == 4


# Scatter targets lie near the four screen corners, outside the maze.
def test_scatter_targets() -> None:
    assert TilePos(25, 0) == c.CHASER_SCATTER_TARGET
    assert TilePos(2, 0) == c.AMBUSHER_SCATTER_TARGET
    assert TilePos(27, 35) == c.FLANKER_SCATTER_TARGET
    assert TilePos(0, 35) == c.SHY_SCATTER_TARGET


def test_scoring_values() -> None:
    assert c.GHOST_POINTS == (200, 400, 800, 1600)
    assert c.BONUS_SPAWN_PELLETS == (70, 170)
    assert c.EXTRA_LIFE_SCORE == 10_000


_MECHANICS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "MECHANICS.md"


def _section_14_tables() -> list[list[list[str]]]:
    """Return the body rows (as cell lists) of each table in the spec's estimated-values section."""
    text = _MECHANICS.read_text(encoding="utf-8")
    section = text.split("## 14 ", 1)[1]
    tables: list[list[list[str]]] = []
    in_table = False
    for line in section.splitlines():
        if not line.startswith("|"):
            in_table = False
            continue
        if not in_table:
            tables.append([])
            in_table = True
        if line.startswith("| `"):
            tables[-1].append([cell.strip() for cell in line.strip("|").split("|")])
    return tables


def _section_14_rows() -> list[tuple[list[str], list[str]]]:
    """Return (constant names, values) for each row of the main estimated-values table."""
    rows = []
    for cells in _section_14_tables()[0]:
        names = re.findall(r"`(\w+)`", cells[0])
        values = [value.strip() for value in cells[1].split("/")]
        rows.append((names, values))
    return rows


# Every estimated constant in the spec's table of estimates exists with the documented value.
def test_estimated_values_table_matches_the_constants() -> None:
    rows = _section_14_rows()
    checked = 0
    for names, values in rows:
        for name, value in zip(names, values, strict=True):
            actual = getattr(c, name)
            number = re.match(r"\d+", value)
            if number is None:  # "any fixed int"
                assert isinstance(actual, int)
            else:
                assert actual == int(number.group()), name
            checked += 1
    assert checked == 16


# The presentation-only estimated values match the modules that own them.
def test_estimated_presentation_values_match_their_modules() -> None:
    rows = _section_14_tables()[1]
    for cells in rows:
        name = re.findall(r"`(\w+)`", cells[0])[0]
        module_path = re.findall(r"`([\w/]+)\.py`", cells[2])[0]
        module = importlib.import_module("pacman." + module_path.replace("/", "."))
        documented = [int(number) for number in re.findall(r"\d+", cells[1].split("(")[0])]
        actual = getattr(module, name)
        assert _flatten(actual) == documented, name
    assert [re.findall(r"`(\w+)`", cells[0])[0] for cells in rows] == [
        "SIREN_LEVEL_LIMITS",
        "PROMPT_BLINK_TICKS",
    ]


def _flatten(value: object) -> list[int]:
    """Return the ints of a nested tuple of ints in order."""
    if isinstance(value, int):
        return [value]
    assert isinstance(value, tuple)
    return [number for item in value for number in _flatten(item)]
