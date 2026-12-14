from __future__ import annotations

from collections.abc import Iterable, Iterator

from bitsweep.core.geometry import TilePos
from bitsweep.domain.enums import PelletKind
from bitsweep.domain.maze import Maze


class PelletField:
    """Track the pellets remaining in a maze."""

    def __init__(self, pellets: Iterable[tuple[TilePos, PelletKind]]) -> None:
        """Store the initial pellets and start with a full field."""
        self._initial = dict(pellets)
        self._remaining = self._initial.copy()

    @classmethod
    def from_maze(cls, maze: Maze) -> PelletField:
        """Create a full field from the maze's pellet tiles."""
        return cls(maze.pellet_tiles())

    @property
    def total(self) -> int:
        """Return the initial number of pellets."""
        return len(self._initial)

    @property
    def remaining(self) -> int:
        """Return the number of pellets still in the field."""
        return len(self._remaining)

    @property
    def eaten_count(self) -> int:
        """Return the number of pellets eaten since the field was filled."""
        return self.total - self.remaining

    @property
    def is_cleared(self) -> bool:
        """Return whether all pellets have been eaten."""
        return not self._remaining

    def has_pellet(self, tile: TilePos) -> bool:
        """Return whether a pellet remains at the tile."""
        return tile in self._remaining

    def eat(self, tile: TilePos) -> PelletKind | None:
        """Remove and return the pellet kind at the tile, if present."""
        return self._remaining.pop(tile, None)

    def reset(self) -> None:
        """Restore the initial pellets."""
        self._remaining = self._initial.copy()

    def __iter__(self) -> Iterator[tuple[TilePos, PelletKind]]:
        """Iterate over remaining positions and kinds in their initial order."""
        return iter(self._remaining.items())
