"""Build ``TickContext`` values for actor tests."""

from typing import Final

from bitsweep.core.direction import Direction
from bitsweep.core.geometry import TilePos
from bitsweep.core.rng import GameRng
from bitsweep.domain.context import TickContext
from bitsweep.domain.enums import GhostMode
from bitsweep.domain.levels import level_spec
from bitsweep.domain.maze import Maze

FULL_MAZE_PELLETS: Final = 240 + 4  # dots + energizers; far above every Elroy threshold
_ORIGIN: Final = TilePos(0, 0)


def tick_context(
    maze: Maze,
    *,
    level: int = 1,
    mode: GhostMode = GhostMode.SCATTER,
    fright_active: bool = False,
    player_tile: TilePos = _ORIGIN,
    player_direction: Direction = Direction.LEFT,
    chaser_tile: TilePos = _ORIGIN,
    pellets_remaining: int = FULL_MAZE_PELLETS,
    seed: int = 1,
) -> TickContext:
    """Return a tick context on ``maze`` with the level's spec and a fresh ``GameRng(seed)``."""
    return TickContext(
        maze=maze,
        level=level_spec(level),
        global_mode=mode,
        fright_active=fright_active,
        player_tile=player_tile,
        player_direction=player_direction,
        chaser_tile=chaser_tile,
        pellets_remaining=pellets_remaining,
        rng=GameRng(seed),
    )
