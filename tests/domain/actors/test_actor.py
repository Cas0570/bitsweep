from math import floor

import pytest

from pacman.config.constants import (
    BASE_SPEED_PX_PER_TICK,
    SCREEN_COLS,
    TUNNEL_ROW,
    TUNNEL_WRAP_MAX_X,
    TUNNEL_WRAP_MIN_X,
)
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.actor import Actor
from pacman.domain.context import TickContext
from pacman.domain.enums import GhostMode
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze


class StraightActor(Actor):
    def speed_pct(self, ctx: TickContext) -> int:
        return 80

    def _step_pixel(self, ctx: TickContext) -> None:
        self._move_px(self.direction)

    def turn_at_center(self, direction: Direction) -> None:
        if self._is_at_tile_center():
            self._set_direction(direction)


@pytest.fixture
def ctx() -> TickContext:
    maze = Maze.from_rows(["T" + " " * (SCREEN_COLS - 2) + "T"], row_offset=TUNNEL_ROW)
    return TickContext(
        maze=maze,
        level=level_spec(1),
        global_mode=GhostMode.SCATTER,
        fright_active=False,
        player_tile=TilePos(0, TUNNEL_ROW),
        player_direction=Direction.RIGHT,
        chaser_tile=TilePos(SCREEN_COLS - 1, TUNNEL_ROW),
        pellets_remaining=0,
        rng=GameRng(1),
    )


def test_tick_accumulates_fractional_pixels(ctx: TickContext) -> None:
    # Speed is fractional pixels per tick; the actor moves only in whole 1-px steps.
    start = TilePos(1, 0).center
    actor = StraightActor(start, Direction.RIGHT)

    for ticks in range(1, 301):
        actor.tick(ctx)
        distance = floor(ticks * (0.8 * BASE_SPEED_PX_PER_TICK))
        assert actor.position == PixelPos(start.x + distance, start.y)


@pytest.mark.parametrize(
    ("x", "direction", "expected_x"),
    [
        (TUNNEL_WRAP_MIN_X, Direction.LEFT, TUNNEL_WRAP_MAX_X - 1),
        (TUNNEL_WRAP_MAX_X - 1, Direction.RIGHT, TUNNEL_WRAP_MIN_X),
    ],
)
def test_tick_wraps_in_both_directions(
    ctx: TickContext, x: int, direction: Direction, expected_x: int
) -> None:
    # On the tunnel row x wraps within [TUNNEL_WRAP_MIN_X, TUNNEL_WRAP_MAX_X).
    y = TilePos(0, TUNNEL_ROW).center.y
    actor = StraightActor(PixelPos(x, y), direction)

    actor.tick(ctx)

    assert actor.position == PixelPos(expected_x, y)


def test_horizontal_step_on_another_row_does_not_wrap(ctx: TickContext) -> None:
    y = TilePos(0, TUNNEL_ROW - 1).center.y
    actor = StraightActor(PixelPos(TUNNEL_WRAP_MIN_X, y), Direction.LEFT)

    actor.tick(ctx)

    assert actor.position == PixelPos(TUNNEL_WRAP_MIN_X - 1, y)


def test_turn_at_tile_center(ctx: TickContext) -> None:
    # A turn takes effect only on the tile's center pixel.
    tile = TilePos(1, 1)
    start = PixelPos(tile.center.x - 1, tile.center.y)
    actor = StraightActor(start, Direction.RIGHT)

    actor.turn_at_center(Direction.DOWN)
    assert (actor.position, actor.tile, actor.direction) == (
        start,
        tile,
        Direction.RIGHT,
    )

    actor.tick(ctx)
    actor.turn_at_center(Direction.DOWN)
    actor.tick(ctx)

    assert (actor.position, actor.tile, actor.direction) == (
        PixelPos(tile.center.x, tile.center.y + 1),
        tile,
        Direction.DOWN,
    )


def test_reset_restores_position_direction_and_fraction(ctx: TickContext) -> None:
    actor = StraightActor(TilePos(0, 0).center, Direction.RIGHT)
    for _ in range(75):
        actor.tick(ctx)

    tile = TilePos(2, 2)
    actor.reset(tile.center, Direction.UP)
    assert (actor.position, actor.tile, actor.direction) == (tile.center, tile, Direction.UP)

    for _ in range(75):
        actor.tick(ctx)

    assert actor.position == PixelPos(tile.center.x, tile.center.y - 75)
