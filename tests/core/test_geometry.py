import pytest

from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos, TilePos


# A tile's center is pixel (8 * col + 3, 8 * row + 4).
@pytest.mark.parametrize(
    ("tile", "center"),
    [
        ((0, 0), (3, 4)),
        ((13, 26), (107, 212)),
        ((-2, 17), (-13, 140)),
    ],
)
def test_tile_center(tile: tuple[int, int], center: tuple[int, int]) -> None:
    position = TilePos(*tile)
    assert position.center == PixelPos(*center)
    assert position.center.tile == position


def test_pixel_tile_uses_floor_division() -> None:
    assert PixelPos(-13, 143).tile == TilePos(-2, 17)
    assert PixelPos(-8, -1).tile == TilePos(-1, -1)


def test_step() -> None:
    origin = TilePos(0, 17)
    assert origin.step(Direction.LEFT) == TilePos(-1, 17)
    assert origin.step(Direction.DOWN, 3) == TilePos(0, 20)


def test_distance_sq() -> None:
    assert TilePos(-2, 17).distance_sq(TilePos(1, 21)) == 25
