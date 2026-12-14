from collections import Counter

import pytest

from bitsweep.core.geometry import TilePos
from bitsweep.domain.enums import PelletKind
from bitsweep.domain.maze import Maze, MazeFormatError
from bitsweep.domain.tile import TileType


def test_classic_pellets() -> None:
    maze = Maze.classic()
    pellets = dict(maze.pellet_tiles())
    assert Counter(pellets.values()) == {PelletKind.DOT: 240, PelletKind.ENERGIZER: 4}
    assert pellets[TilePos(1, 4)] is PelletKind.DOT


def test_closed_door_and_house() -> None:
    # Door and house tiles are closed to normal movement; leaving ghosts and returning eyes
    # cross them on fixed paths instead.
    maze = Maze.classic()
    for col in (13, 14):
        door = TilePos(col, 15)
        assert maze.tile_type(door) is TileType.DOOR
        assert not maze.is_passable_for_player(door)
        assert not maze.is_passable_for_ghost(door)

    house = TilePos(13, 17)
    assert maze.tile_type(house) is TileType.HOUSE
    assert not maze.is_passable_for_player(house)
    assert not maze.is_passable_for_ghost(house)


def test_tunnel_and_wrap() -> None:
    # Tunnel row 17: cols 0-5 and 22-27 plus 2 hidden tiles beyond each edge; x wraps
    # within [-16, 240), a 256 px wide virtual row.
    maze = Maze.classic()
    for col in (*range(-2, 6), *range(22, 30)):
        tile = TilePos(col, 17)
        assert maze.is_tunnel(tile)
        assert maze.is_passable_for_player(tile)
        assert maze.is_passable_for_ghost(tile)
    for col in (-3, 30):
        assert maze.tile_type(TilePos(col, 17)) is TileType.WALL
    assert maze.tile_type(TilePos(-1, 16)) is TileType.WALL
    assert maze.wrap_x(-17) == 239
    assert maze.wrap_x(-16) == -16
    assert maze.wrap_x(239) == 239
    assert maze.wrap_x(240) == -16
    assert maze.wrap_x(496) == -16


def test_classic_no_up_tiles() -> None:
    # Ghosts in scatter/chase may not choose UP on these tiles.
    maze = Maze.classic()
    assert {
        TilePos(col, row)
        for row in range(36)
        for col in range(28)
        if maze.is_no_up(TilePos(col, row))
    } == {TilePos(12, 14), TilePos(15, 14), TilePos(12, 26), TilePos(15, 26)}


def test_custom_maze_uses_screen_coordinates_and_preserves_spaces() -> None:
    # row_offset maps layout rows to screen rows; tiles outside the layout read as walls.
    maze = Maze.from_rows(["#.o "], row_offset=5)
    assert maze.tile_type(TilePos(3, 5)) is TileType.CORRIDOR
    assert maze.is_passable_for_player(TilePos(3, 5))
    assert maze.is_passable_for_ghost(TilePos(3, 5))
    assert tuple(maze.pellet_tiles()) == (
        (TilePos(1, 5), PelletKind.DOT),
        (TilePos(2, 5), PelletKind.ENERGIZER),
    )
    for tile in (TilePos(1, 4), TilePos(1, 6), TilePos(-1, 5), TilePos(4, 5)):
        assert maze.tile_type(tile) is TileType.WALL
    assert Maze.from_rows(["."]).tile_type(TilePos(0, 3)) is TileType.DOT


def test_classic_hud_rows_are_walls() -> None:
    # The classic layout fills screen rows 3-33; rows 0-2 and 34-35 hold the HUD.
    maze = Maze.classic()
    for row in (0, 1, 2, 34, 35):
        assert maze.tile_type(TilePos(13, row)) is TileType.WALL


def test_unknown_symbol_reports_screen_row_and_column() -> None:
    # Errors report screen rows (layout row + row_offset), not file rows.
    with pytest.raises(MazeFormatError, match="row 6, column 2"):
        Maze.from_rows(["###", "##?"], row_offset=5)
