from collections.abc import Callable

import pytest

from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.context import TickContext
from pacman.domain.enums import GhostMode
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze

MAX_TICKS = 2000


class TargetGhost(Ghost):
    """A ghost whose chase target the test moves around."""

    def __init__(self, start: PixelPos, facing: Direction, target: TilePos) -> None:
        super().__init__(start, facing)
        self.target = target

    @property
    def scatter_target(self) -> TilePos:
        return TilePos(-5, -5)

    def chase_target(self, ctx: TickContext) -> TilePos:
        return self.target


def make_ctx(maze: Maze, mode: GhostMode = GhostMode.CHASE) -> TickContext:
    return TickContext(
        maze=maze,
        level=level_spec(1),
        global_mode=mode,
        fright_active=False,
        player_tile=TilePos(0, 0),
        player_direction=Direction.RIGHT,
        chaser_tile=TilePos(0, 0),
        pellets_remaining=0,
        rng=GameRng(1),
    )


def tick_until(ghost: Ghost, ctx: TickContext, done: Callable[[], bool]) -> None:
    for _ in range(MAX_TICKS):
        if done():
            return
        ghost.tick(ctx)
    pytest.fail("condition not reached")


# Corridor on row 2 with side exits up and down at column 4.
JUNCTION_MAZE = Maze.from_rows(
    ["#######", "#### ##", "#     #", "#### ##", "#######"], row_offset=0
)
JUNCTION = TilePos(4, 2)


def test_target_tile_uses_scatter_target_in_scatter_and_chase_target_in_chase() -> None:
    ghost = TargetGhost(TilePos(1, 2).center, Direction.RIGHT, TilePos(9, 9))
    assert ghost.target_tile(make_ctx(JUNCTION_MAZE, GhostMode.SCATTER)) == TilePos(-5, -5)
    assert ghost.target_tile(make_ctx(JUNCTION_MAZE, GhostMode.CHASE)) == TilePos(9, 9)


def test_plans_on_entering_the_previous_tile_and_turns_at_the_center() -> None:
    # A ghost plans its turn one tile ahead: on entering a tile it decides what to do
    # at the center of the next one.
    ctx = make_ctx(JUNCTION_MAZE)
    ghost = TargetGhost(TilePos(1, 2).center, Direction.RIGHT, TilePos(4, -9))

    tick_until(ghost, ctx, lambda: ghost.tile == TilePos(3, 2))
    assert ghost.planned_direction is Direction.UP

    # The target flips below, but the plan for the junction was already made.
    ghost.target = TilePos(4, 30)
    tick_until(ghost, ctx, lambda: ghost.direction is not Direction.RIGHT)

    center = JUNCTION.center
    assert (ghost.direction, ghost.position) == (Direction.UP, PixelPos(center.x, center.y - 1))


def test_uses_the_new_target_for_the_next_plan() -> None:
    ctx = make_ctx(JUNCTION_MAZE)
    ghost = TargetGhost(TilePos(1, 2).center, Direction.RIGHT, TilePos(4, -9))

    tick_until(ghost, ctx, lambda: ghost.tile == TilePos(2, 2))
    ghost.target = TilePos(4, 30)
    tick_until(ghost, ctx, lambda: ghost.direction is not Direction.RIGHT)

    assert ghost.direction is Direction.DOWN


def test_never_reverses_on_its_own() -> None:
    # The target sits behind the ghost on a ring corridor.
    maze = Maze.from_rows(["#####", "#   #", "# # #", "#   #", "#####"], row_offset=0)
    ctx = make_ctx(maze)
    ghost = TargetGhost(TilePos(1, 1).center, Direction.RIGHT, TilePos(0, 1))

    previous = ghost.direction
    for _ in range(MAX_TICKS):
        ghost.tick(ctx)
        assert ghost.direction is not previous.opposite
        assert maze.is_passable_for_ghost(ghost.tile)
        previous = ghost.direction


def test_no_up_tile_blocks_the_upward_turn() -> None:
    # (12, 14) is a no-up tile: a ghost in scatter/chase may not choose UP there.
    rows = ["#" * 12 + " " + "#" * 4, "#" + " " * 15 + "#", "#" * 17]
    ctx = make_ctx(Maze.from_rows(rows, row_offset=13))
    ghost = TargetGhost(TilePos(9, 14).center, Direction.RIGHT, TilePos(12, 0))

    tick_until(ghost, ctx, lambda: ghost.tile == TilePos(13, 14))

    assert ghost.direction is Direction.RIGHT


def test_same_junction_without_no_up_turns_up() -> None:
    # Control case for the no-up test, one row lower.
    rows = ["#" * 12 + " " + "#" * 4, "#" + " " * 15 + "#", "#" * 17]
    ctx = make_ctx(Maze.from_rows(rows, row_offset=12))
    ghost = TargetGhost(TilePos(9, 13).center, Direction.RIGHT, TilePos(12, 0))

    tick_until(ghost, ctx, lambda: ghost.direction is not Direction.RIGHT)

    assert (ghost.direction, ghost.tile) == (Direction.UP, TilePos(12, 13))


def test_reversal_waits_for_the_next_tile() -> None:
    # A forced reversal takes effect when the ghost enters its next tile.
    maze = Maze.from_rows(["#########", "#       #", "#########"], row_offset=0)
    ctx = make_ctx(maze)
    ghost = TargetGhost(TilePos(2, 1).center, Direction.RIGHT, TilePos(20, 1))
    ghost.tick(ctx)
    ghost.request_reversal()
    assert ghost.reversal_pending

    trail: list[tuple[PixelPos, Direction]] = []
    tick_until(ghost, ctx, lambda: ghost.tile == TilePos(3, 1))
    while ghost.tile == TilePos(3, 1):
        trail.append((ghost.position, ghost.direction))
        ghost.tick(ctx)

    first_px_of_next_tile = PixelPos(TilePos(3, 1).col * 8, TilePos(3, 1).center.y)
    assert trail == [(first_px_of_next_tile, Direction.LEFT)]
    assert (ghost.tile, ghost.direction, ghost.reversal_pending) == (
        TilePos(2, 1),
        Direction.LEFT,
        False,
    )


def test_after_a_reversal_the_ghost_replans_with_the_reversed_direction() -> None:
    # Back at the junction it turns toward the target, not onward.
    ctx = make_ctx(JUNCTION_MAZE)
    ghost = TargetGhost(TilePos(4, 2).center, Direction.RIGHT, TilePos(4, 30))
    ghost.tick(ctx)
    ghost.request_reversal()

    tick_until(ghost, ctx, lambda: ghost.direction is Direction.LEFT)
    tick_until(ghost, ctx, lambda: ghost.direction is not Direction.LEFT)

    center = JUNCTION.center
    assert (ghost.direction, ghost.position) == (Direction.DOWN, PixelPos(center.x, center.y + 1))


def test_reset_clears_a_pending_reversal() -> None:
    ghost = TargetGhost(TilePos(2, 2).center, Direction.RIGHT, TilePos(0, 0))
    ghost.request_reversal()
    ghost.reset(TilePos(2, 2).center, Direction.LEFT)

    assert (ghost.reversal_pending, ghost.direction) == (False, Direction.LEFT)


def test_moves_at_the_level_ghost_speed() -> None:
    # A roaming ghost off the tunnel, not in Elroy, moves at the level's normal ghost speed.
    ctx = make_ctx(JUNCTION_MAZE)
    ghost = TargetGhost(TilePos(1, 2).center, Direction.RIGHT, TilePos(0, 0))
    assert ghost.speed_pct(ctx) == ctx.level.ghost_speed_pct
