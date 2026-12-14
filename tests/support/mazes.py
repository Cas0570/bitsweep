"""Small test mazes built around the player's start row.

The player starts between tiles 13 and 14 of row 26 facing left, so a one-row corridor placed
at row 26 (``row_offset=25`` with a wall row above it) puts the player in that corridor.
"""

from typing import Final

from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos, TilePos
from bitsweep.domain.enums import GhostId
from bitsweep.domain.maze import Maze
from bitsweep.domain.world import World

WALL_ROW: Final = "#" * 28
# The start row full of dots, with the two start tiles (13 and 14) left empty.
DOT_ROW: Final = "#" + "." * 12 + "  " + "." * 12 + "#"
# One dot left of the player's start tile (13, 26).
ONE_DOT_ROW: Final = "#" + " " * 11 + "." + "  " + " " * 12 + "#"
# From the start tile to the bottom-left energizer at (1, 26) of the classic maze.
ENERGIZER_ROUTE: Final = (
    (Direction.LEFT, TilePos(6, 26)),
    (Direction.DOWN, TilePos(6, 29)),
    (Direction.LEFT, TilePos(3, 29)),
    (Direction.UP, TilePos(3, 26)),
    (Direction.LEFT, TilePos(1, 26)),
)
_START_ROW_OFFSET: Final = 25  # the corridor row (below one wall row) becomes row 26


def corridor_maze(row: str) -> Maze:
    """Return a maze of ``row`` at the player's start row between two wall rows."""
    return Maze.from_rows((WALL_ROW, row, WALL_ROW), row_offset=_START_ROW_OFFSET)


def corridor_world(row: str, level: int = 1) -> World:
    """Return a world on ``corridor_maze(row)`` at ``level``."""
    return World(corridor_maze(row), level)


def ghost_poses(world: World) -> dict[GhostId, PixelPos]:
    """Return every ghost's pixel position."""
    return {ghost_id: ghost.position for ghost_id, ghost in world.ghosts.items()}
