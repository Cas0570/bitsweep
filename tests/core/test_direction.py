import pytest

from bitsweep.core.direction import CLOCKWISE_ORDER, TIE_BREAK_ORDER, Direction


# Screen y grows downwards, so UP is dy = -1.
@pytest.mark.parametrize(
    ("direction", "dx", "dy", "opposite", "horizontal"),
    [
        (Direction.UP, 0, -1, Direction.DOWN, False),
        (Direction.LEFT, -1, 0, Direction.RIGHT, True),
        (Direction.DOWN, 0, 1, Direction.UP, False),
        (Direction.RIGHT, 1, 0, Direction.LEFT, True),
    ],
)
def test_direction(
    direction: Direction, dx: int, dy: int, opposite: Direction, horizontal: bool
) -> None:
    assert (direction.dx, direction.dy) == (dx, dy)
    assert direction.opposite is opposite
    assert direction.is_horizontal is horizontal


def test_direction_orders() -> None:
    tie_break = (Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT)
    assert tuple(Direction) == tie_break
    assert tie_break == TIE_BREAK_ORDER
    assert CLOCKWISE_ORDER == (Direction.UP, Direction.RIGHT, Direction.DOWN, Direction.LEFT)
