from dataclasses import replace
from math import floor

import pytest

from pacman.config.constants import (
    BASE_SPEED_PX_PER_TICK,
    DOT_PAUSE_TICKS,
    ENERGIZER_PAUSE_TICKS,
    SCREEN_COLS,
    TUNNEL_ROW,
    TUNNEL_WRAP_MAX_X,
    TUNNEL_WRAP_MIN_X,
)
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.player import Player
from pacman.domain.context import TickContext
from pacman.domain.enums import GhostMode
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze


@pytest.fixture
def ctx() -> TickContext:
    return TickContext(
        maze=Maze.from_rows(["## ##", "#   #", "#####"], row_offset=0),
        level=level_spec(1),
        global_mode=GhostMode.SCATTER,
        fright_active=False,
        player_tile=TilePos(1, 1),
        player_direction=Direction.RIGHT,
        chaser_tile=TilePos(3, 1),
        pellets_remaining=0,
        rng=GameRng(1),
    )


def test_buffers_input_until_the_adjacent_tile_opens(ctx: TickContext) -> None:
    # The latest direction pressed stays buffered until it can be taken.
    start = TilePos(1, 1).center
    player = Player(start, Direction.RIGHT)
    player.set_desired(Direction.UP)

    for _ in range(5):
        player.tick(ctx)
    assert (player.position, player.direction) == (PixelPos(16, start.y), Direction.RIGHT)

    player.tick(ctx)
    assert (player.position, player.direction) == (PixelPos(17, start.y - 1), Direction.UP)


def test_latest_input_replaces_the_buffered_turn(ctx: TickContext) -> None:
    player = Player(TilePos(1, 1).center, Direction.RIGHT)
    player.set_desired(Direction.UP)
    player.set_desired(Direction.DOWN)

    for _ in range(20):
        player.tick(ctx)

    assert (player.position, player.direction) == (TilePos(3, 1).center, Direction.RIGHT)


def test_stops_at_tile_center_until_a_passable_turn_is_requested(ctx: TickContext) -> None:
    stop = TilePos(2, 1).center
    maze = Maze.from_rows(["## ##", "#  ##", "#####"], row_offset=0)
    ctx = replace(ctx, maze=maze)
    player = Player(TilePos(1, 1).center, Direction.RIGHT)

    for _ in range(12):
        player.tick(ctx)
    assert (player.position, player.direction) == (stop, Direction.RIGHT)

    player.set_desired(Direction.UP)
    player.tick(ctx)
    assert (player.position, player.direction) == (PixelPos(stop.x, stop.y - 1), Direction.UP)


def test_reverses_off_center_on_the_next_tick(ctx: TickContext) -> None:
    # Reversing is allowed at any pixel, not only at tile centers.
    start = TilePos(1, 1).center
    player = Player(start, Direction.RIGHT)
    player.tick(ctx)
    assert (player.position, player.direction) == (PixelPos(start.x + 1, start.y), Direction.RIGHT)

    player.set_desired(Direction.LEFT)
    player.tick(ctx)
    assert (player.position, player.direction) == (start, Direction.LEFT)


def test_reverses_even_when_no_whole_pixel_is_available(ctx: TickContext) -> None:
    ctx = replace(ctx, level=replace(ctx.level, player_speed_pct=50))
    start = TilePos(2, 1).center
    player = Player(start, Direction.RIGHT)
    player.set_desired(Direction.LEFT)

    player.tick(ctx)

    assert (player.position, player.direction) == (start, Direction.LEFT)


@pytest.mark.parametrize(
    ("incoming", "pre_turn", "post_turn"),
    [(Direction.RIGHT, 3, 4), (Direction.LEFT, 4, 3)],
)
def test_corner_aligns_from_both_entry_edges(
    ctx: TickContext, incoming: Direction, pre_turn: int, post_turn: int
) -> None:
    # The player cuts corners: after an early turn he moves diagonally until back on the
    # tile's center line. The center sits at (3, 4) inside the 8x8 tile, so entering from
    # the left gives 3 pre-turn and 4 post-turn pixels, from the right 4 and 3.
    center = TilePos(2, 1).center
    early_start = PixelPos(center.x - pre_turn * incoming.dx, center.y)
    late_start = PixelPos(center.x + post_turn * incoming.dx, center.y)
    for start, offset, correction in (
        (early_start, pre_turn, incoming.dx),
        (late_start, post_turn, -incoming.dx),
    ):
        player = Player(start, incoming)
        player.set_desired(Direction.UP)
        for step in range(1, offset + 1):
            player.tick(ctx)
            assert (player.position, player.direction) == (
                PixelPos(start.x + step * correction, start.y - step),
                Direction.UP,
            )

        player.tick(ctx)
        assert player.position == PixelPos(center.x, start.y - offset - 1)


def test_corner_from_a_vertical_approach(ctx: TickContext) -> None:
    center = TilePos(2, 1).center
    player = Player(PixelPos(center.x, center.y - 4), Direction.DOWN)
    player.set_desired(Direction.RIGHT)

    for step in range(1, 5):
        player.tick(ctx)
        assert (player.position, player.direction) == (
            PixelPos(center.x + step, center.y - 4 + step),
            Direction.RIGHT,
        )


@pytest.mark.parametrize("pause", [DOT_PAUSE_TICKS, ENERGIZER_PAUSE_TICKS])
def test_eating_pause_preserves_fractional_movement(ctx: TickContext, pause: int) -> None:
    # The player skips movement for the pause ticks without losing his sub-pixel progress.
    ctx = replace(ctx, level=replace(ctx.level, player_speed_pct=50))
    start = TilePos(1, 1).center
    player = Player(start, Direction.RIGHT)
    player.tick(ctx)
    player.start_eating_pause(pause)

    for _ in range(pause):
        player.tick(ctx)
        assert player.position == start

    player.tick(ctx)
    assert player.position == PixelPos(start.x + 1, start.y)


@pytest.mark.parametrize("fright_active", [False, True])
def test_uses_the_current_level_speed(ctx: TickContext, fright_active: bool) -> None:
    # The player uses the level's fright speed while a fright is active.
    level = level_spec(2)
    maze = Maze.from_rows([" " * 7], row_offset=0)
    ctx = replace(ctx, level=level, maze=maze, fright_active=fright_active)
    start = TilePos(1, 0).center
    player = Player(start, Direction.RIGHT)

    for _ in range(24):
        player.tick(ctx)

    speed = level.fright_player_speed_pct if fright_active else level.player_speed_pct
    distance = floor(24 * speed / 100 * BASE_SPEED_PX_PER_TICK)
    assert player.position == PixelPos(start.x + distance, start.y)


def test_player_is_not_slowed_on_tunnel_tiles(ctx: TickContext) -> None:
    # Only ghosts use tunnel speed; the player keeps his level speed.
    level = level_spec(1)
    maze = Maze.from_rows(["T" * 12], row_offset=TUNNEL_ROW)
    ctx = replace(ctx, level=level, maze=maze)
    start = TilePos(1, TUNNEL_ROW).center
    player = Player(start, Direction.RIGHT)

    for _ in range(48):
        player.tick(ctx)

    distance = floor(48 * level.player_speed_pct / 100 * BASE_SPEED_PX_PER_TICK)
    assert distance > floor(48 * level.ghost_tunnel_speed_pct / 100 * BASE_SPEED_PX_PER_TICK)
    assert player.position == PixelPos(start.x + distance, start.y)


@pytest.mark.parametrize(
    ("start_x", "direction", "expected_x"),
    [
        (TUNNEL_WRAP_MIN_X, Direction.LEFT, TUNNEL_WRAP_MAX_X - 1),
        (TUNNEL_WRAP_MAX_X - 1, Direction.RIGHT, TUNNEL_WRAP_MIN_X),
    ],
)
def test_player_can_pass_the_outer_tunnel_centers(
    ctx: TickContext, start_x: int, direction: Direction, expected_x: int
) -> None:
    # The outer tunnel tiles are passable, so the player does not stop there before the wrap.
    maze = Maze.from_rows(["T" + " " * (SCREEN_COLS - 2) + "T"], row_offset=TUNNEL_ROW)
    ctx = replace(ctx, maze=maze)
    y = TilePos(0, TUNNEL_ROW).center.y
    player = Player(PixelPos(start_x - direction.dx * 4, y), direction)

    for _ in range(5):
        player.tick(ctx)

    assert player.position == PixelPos(expected_x, y)


def test_reset_clears_the_pause_and_buffered_turn(ctx: TickContext) -> None:
    start = TilePos(2, 1).center
    player = Player(start, Direction.RIGHT)
    player.set_desired(Direction.UP)
    player.start_eating_pause(ENERGIZER_PAUSE_TICKS)

    player.reset(start, Direction.LEFT)
    player.tick(ctx)

    assert (player.position, player.direction) == (PixelPos(start.x - 1, start.y), Direction.LEFT)
