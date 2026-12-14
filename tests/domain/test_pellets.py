from bitsweep.core.geometry import TilePos
from bitsweep.domain.enums import PelletKind
from bitsweep.domain.maze import Maze
from bitsweep.domain.pellets import PelletField


def test_classic_field_starts_full() -> None:
    maze = Maze.classic()
    field = PelletField.from_maze(maze)

    assert field.total == field.remaining == 244
    assert field.eaten_count == 0
    assert not field.is_cleared
    assert list(field) == list(maze.pellet_tiles())


def test_eating_returns_kind_and_updates_remaining_pellets() -> None:
    field = PelletField.from_maze(Maze.from_rows([".o "], row_offset=5))
    dot, energizer, empty = (TilePos(col, 5) for col in range(3))

    assert field.eat(empty) is None
    assert field.has_pellet(dot)
    assert field.eat(dot) is PelletKind.DOT
    assert not field.has_pellet(dot)
    assert field.eat(dot) is None
    assert field.total == 2
    assert (field.remaining, field.eaten_count, field.is_cleared) == (1, 1, False)
    assert list(field) == [(energizer, PelletKind.ENERGIZER)]

    assert field.eat(energizer) is PelletKind.ENERGIZER
    assert (field.remaining, field.eaten_count, field.is_cleared) == (0, 2, True)
    assert field.total == 2
    assert list(field) == []


def test_reset_restores_initial_pellets() -> None:
    maze = Maze.from_rows([".o"], row_offset=5)
    field = PelletField.from_maze(maze)
    field.eat(TilePos(0, 5))

    field.reset()

    assert list(field) == list(maze.pellet_tiles())
    assert field.total == field.remaining == 2
    assert field.eaten_count == 0
    assert not field.is_cleared
