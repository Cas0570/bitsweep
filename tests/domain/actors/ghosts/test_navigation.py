import pytest

from bitsweep.config.constants import SCREEN_COLS, TUNNEL_HIDDEN_TILES, TUNNEL_ROW
from bitsweep.core.direction import CLOCKWISE_ORDER, Direction
from bitsweep.core.geometry import TilePos
from bitsweep.core.rng import GameRng
from bitsweep.domain.actors.actor import neighbor
from bitsweep.domain.actors.ghosts.navigation import choose_direction, choose_random_direction
from bitsweep.domain.maze import Maze
from tests.support.fakes import FixedRng

CROSS = Maze.from_rows(["#####", "## ##", "#   #", "## ##", "#####"], row_offset=0)
JUNCTION = TilePos(2, 2)


@pytest.mark.parametrize(
    ("current", "expected"),
    [
        (Direction.RIGHT, Direction.UP),
        (Direction.LEFT, Direction.UP),
        (Direction.UP, Direction.UP),
        (Direction.DOWN, Direction.LEFT),
    ],
)
def test_ties_follow_up_left_down_right(current: Direction, expected: Direction) -> None:
    # Every neighbour is at squared distance 1 from the junction itself.
    assert choose_direction(CROSS, JUNCTION, current, JUNCTION, block_up=False) is expected


def test_tie_between_down_and_right_prefers_down() -> None:
    choice = choose_direction(CROSS, JUNCTION, Direction.RIGHT, JUNCTION, block_up=True)
    assert choice is Direction.DOWN


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (TilePos(2, -9), Direction.UP),
        (TilePos(9, 2), Direction.RIGHT),
        (TilePos(2, 30), Direction.DOWN),
        (TilePos(3, 3), Direction.DOWN),
    ],
)
def test_picks_the_neighbour_closest_to_the_target(target: TilePos, expected: Direction) -> None:
    # Distance is the squared Euclidean distance between tile coordinates.
    assert choose_direction(CROSS, JUNCTION, Direction.RIGHT, target, block_up=False) is expected


def test_never_picks_the_reverse_even_when_the_target_is_behind() -> None:
    choice = choose_direction(CROSS, JUNCTION, Direction.RIGHT, TilePos(-20, 2), block_up=False)
    assert choice is Direction.UP


def test_skips_blocked_neighbours() -> None:
    maze = Maze.from_rows(["#####", "#####", "#   #", "## ##", "#####"], row_offset=0)
    choice = choose_direction(maze, JUNCTION, Direction.RIGHT, TilePos(2, -9), block_up=False)
    assert choice is Direction.RIGHT


def test_block_up_forbids_up_even_toward_an_up_target() -> None:
    choice = choose_direction(CROSS, JUNCTION, Direction.RIGHT, TilePos(2, -9), block_up=True)
    assert choice is Direction.RIGHT


def test_keeps_the_current_direction_when_nothing_qualifies() -> None:
    # A dead end never produces a voluntary reversal.
    maze = Maze.from_rows(["####", "#  #", "####"], row_offset=0)
    choice = choose_direction(maze, TilePos(2, 1), Direction.RIGHT, TilePos(0, 1), block_up=False)
    assert choice is Direction.RIGHT


def test_neighbor_wraps_through_the_tunnel() -> None:
    # The tunnel row is 32 tiles wide: 2 hidden tiles beyond each screen edge.
    left_edge = TilePos(-TUNNEL_HIDDEN_TILES, TUNNEL_ROW)
    right_edge = TilePos(SCREEN_COLS + TUNNEL_HIDDEN_TILES - 1, TUNNEL_ROW)
    assert neighbor(left_edge, Direction.LEFT) == right_edge
    assert neighbor(right_edge, Direction.RIGHT) == left_edge
    assert neighbor(TilePos(5, TUNNEL_ROW - 1), Direction.LEFT) == TilePos(4, TUNNEL_ROW - 1)


def test_tunnel_edge_stays_passable_through_the_wrap() -> None:
    maze = Maze.from_rows(["T" * SCREEN_COLS], row_offset=TUNNEL_ROW)
    left_edge = TilePos(-TUNNEL_HIDDEN_TILES, TUNNEL_ROW)
    choice = choose_direction(maze, left_edge, Direction.LEFT, TilePos(0, 0), block_up=False)
    assert choice is Direction.LEFT


@pytest.mark.parametrize(
    ("draw", "expected"),
    [
        (0, Direction.UP),
        (1, Direction.RIGHT),
        (2, Direction.LEFT),  # DOWN is the reverse: next clockwise is LEFT
        (3, Direction.LEFT),
    ],
)
def test_random_choice_starts_at_the_drawn_clockwise_direction(
    draw: int, expected: Direction
) -> None:
    # Frightened ghosts draw a start in the clockwise list UP, RIGHT, DOWN, LEFT and take
    # the first allowed direction from there; the reverse is skipped.
    choice = choose_random_direction(CROSS, JUNCTION, Direction.UP, FixedRng(draw))
    assert choice is expected


@pytest.mark.parametrize("draw", range(4))
def test_random_choice_skips_blocked_directions_clockwise(draw: int) -> None:
    # In a corridor heading RIGHT only RIGHT qualifies.
    corridor = Maze.from_rows(["#####", "#   #", "#####"], row_offset=0)
    choice = choose_random_direction(corridor, TilePos(2, 1), Direction.RIGHT, FixedRng(draw))
    assert choice is Direction.RIGHT


def test_random_choice_wraps_from_left_to_up() -> None:
    # LEFT is the last entry; the next one clockwise is UP.
    corner = Maze.from_rows(["## ##", "## ##", "##  #", "#####"], row_offset=0)
    choice = choose_random_direction(corner, TilePos(2, 2), Direction.LEFT, FixedRng(3))
    assert choice is Direction.UP


def test_random_choice_ignores_no_up_tiles() -> None:
    # No-up tiles are ignored while frightened.
    maze = Maze.classic()
    no_up = TilePos(12, 14)
    assert maze.is_no_up(no_up)

    choice = choose_random_direction(maze, no_up, Direction.LEFT, FixedRng(0))

    assert choice is Direction.UP


def test_random_choice_draws_once_per_decision_from_the_seeded_rng() -> None:
    # The seeded game RNG makes the choice reproducible.
    rng, mirror = GameRng(1980), GameRng(1980)

    choices = [choose_random_direction(CROSS, JUNCTION, Direction.UP, rng) for _ in range(20)]

    expected = []
    for _ in range(20):
        start = CLOCKWISE_ORDER[mirror.randrange(4)]
        expected.append(Direction.LEFT if start is Direction.DOWN else start)
    assert choices == expected
    assert set(choices) == {Direction.UP, Direction.RIGHT, Direction.LEFT}
