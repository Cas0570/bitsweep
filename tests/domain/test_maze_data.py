"""Sanity checks for the classic maze layout file."""

from collections import deque
from importlib.resources import files

MAZE_COLS = 28
MAZE_ROWS = 31
WALKABLE_FOR_PLAYER = set(" .oT")
PLAYER_START_MAZE_TILE = (13, 23)
NO_UP_MAZE_TILES = [(12, 11), (15, 11), (12, 23), (15, 23)]


def _rows() -> list[str]:
    text = files("bitsweep.data").joinpath("maze_classic.txt").read_text(encoding="utf-8")
    return text.splitlines()


def test_dimensions() -> None:
    rows = _rows()
    assert len(rows) == MAZE_ROWS
    assert all(len(row) == MAZE_COLS for row in rows)


def test_only_known_symbols() -> None:
    assert set("".join(_rows())) <= set("#.o -HT")


def test_pellet_counts() -> None:
    text = "".join(_rows())
    assert text.count(".") == 240
    assert text.count("o") == 4


def test_left_right_symmetric() -> None:
    assert all(row == row[::-1] for row in _rows())


def test_house_door_and_tunnel() -> None:
    rows = _rows()
    assert rows[12][13:15] == "--"
    assert rows[14][:6] == "TTTTTT"
    assert rows[14][22:] == "TTTTTT"


def test_every_pellet_reachable_from_player_start() -> None:
    rows = _rows()
    seen = {PLAYER_START_MAZE_TILE}
    queue = deque([PLAYER_START_MAZE_TILE])
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = (x + dx) % MAZE_COLS, y + dy
            if 0 <= ny < MAZE_ROWS and rows[ny][nx] in WALKABLE_FOR_PLAYER and (nx, ny) not in seen:
                seen.add((nx, ny))
                queue.append((nx, ny))
    pellets = {(x, y) for y, row in enumerate(rows) for x, ch in enumerate(row) if ch in ".o"}
    assert pellets <= seen


def test_no_up_tiles_are_open_corridor_with_open_tile_above() -> None:
    rows = _rows()
    for x, y in NO_UP_MAZE_TILES:
        assert rows[y][x] in " .", (x, y)
        assert rows[y - 1][x] in " .", (x, y)
