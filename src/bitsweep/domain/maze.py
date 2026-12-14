from __future__ import annotations

from collections.abc import Iterable, Iterator
from importlib.resources import files
from types import MappingProxyType
from typing import Final

from bitsweep.config.constants import (
    MAZE_ROW_OFFSET,
    NO_UP_TILES,
    SCREEN_COLS,
    TUNNEL_HIDDEN_TILES,
    TUNNEL_ROW,
    TUNNEL_WRAP_MAX_X,
    TUNNEL_WRAP_MIN_X,
)
from bitsweep.core.geometry import TilePos
from bitsweep.domain.enums import PelletKind
from bitsweep.domain.tile import TileType

_PELLET_KINDS: Final = MappingProxyType(
    {TileType.DOT: PelletKind.DOT, TileType.ENERGIZER: PelletKind.ENERGIZER}
)
_CORRIDORS: Final = frozenset(
    {TileType.DOT, TileType.ENERGIZER, TileType.CORRIDOR, TileType.TUNNEL}
)


class MazeFormatError(ValueError):
    """A maze layout contains an invalid tile marker."""


class Maze:
    """A fixed maze layout indexed by screen tile coordinates.

    Coordinates are screen tiles (column, row), not rows of the layout file:
    ``row_offset`` is the screen row of the file's first row (``MAZE_ROW_OFFSET``
    for the classic maze, which leaves room for the score lines above it). Outside
    the layout every tile is a wall, except ``TUNNEL_HIDDEN_TILES`` hidden tunnel
    tiles beyond each screen edge of the tunnel row.
    """

    def __init__(self, rows: tuple[tuple[TileType, ...], ...], row_offset: int) -> None:
        """Store parsed rows with their first screen row."""
        self._rows = rows
        self._row_offset = row_offset

    @property
    def rows(self) -> tuple[tuple[TileType, ...], ...]:
        """Return the parsed layout rows, top to bottom."""
        return self._rows

    @property
    def row_offset(self) -> int:
        """Return the screen row of the layout's first row."""
        return self._row_offset

    @classmethod
    def classic(cls) -> Maze:
        """Load the packaged classic maze layout."""
        layout = files("bitsweep.data").joinpath("maze_classic.txt").read_text(encoding="utf-8")
        return cls.from_rows(layout.splitlines())

    @classmethod
    def from_rows(cls, rows: Iterable[str], row_offset: int = MAZE_ROW_OFFSET) -> Maze:
        """Parse rows beginning at the given screen row.

        Raises:
            MazeFormatError: A tile marker is unknown.
        """
        parsed = []
        for row, markers in enumerate(rows, start=row_offset):
            tiles = []
            for col, marker in enumerate(markers):
                try:
                    tiles.append(TileType(marker))
                except ValueError as exc:
                    raise MazeFormatError(
                        f"Unknown tile {marker!r} at row {row}, column {col}"
                    ) from exc
            parsed.append(tuple(tiles))
        return cls(tuple(parsed), row_offset)

    def tile_type(self, tile: TilePos) -> TileType:
        """Return the tile type, treating space outside the layout as walls."""
        row_index = tile.row - self._row_offset
        if not 0 <= row_index < len(self._rows):
            return TileType.WALL

        row = self._rows[row_index]
        col = tile.col
        if 0 <= col < len(row):
            return row[col]

        # The tunnel row continues TUNNEL_HIDDEN_TILES tiles past each screen edge, off
        # screen; those tiles are tunnel too so actors can wrap around.
        if tile.row == TUNNEL_ROW and len(row) == SCREEN_COLS:
            if -TUNNEL_HIDDEN_TILES <= col < 0 and row[0] is TileType.TUNNEL:
                return TileType.TUNNEL
            if (
                SCREEN_COLS <= col < SCREEN_COLS + TUNNEL_HIDDEN_TILES
                and row[-1] is TileType.TUNNEL
            ):
                return TileType.TUNNEL
        return TileType.WALL

    def is_passable_for_player(self, tile: TilePos) -> bool:
        """Return whether the player can enter the tile."""
        return self.tile_type(tile) in _CORRIDORS

    def is_passable_for_ghost(self, tile: TilePos) -> bool:
        """Return whether a roaming ghost can enter the tile with the door closed."""
        return self.tile_type(tile) in _CORRIDORS

    def is_tunnel(self, tile: TilePos) -> bool:
        """Return whether the tile belongs to the tunnel."""
        return self.tile_type(tile) is TileType.TUNNEL

    def is_no_up(self, tile: TilePos) -> bool:
        """Return whether a roaming ghost is barred from choosing up here."""
        return tile in NO_UP_TILES and self.is_passable_for_ghost(tile)

    def pellet_tiles(self) -> Iterator[tuple[TilePos, PelletKind]]:
        """Yield initial pellet positions and kinds in row order."""
        for row, tiles in enumerate(self._rows, start=self._row_offset):
            for col, tile_type in enumerate(tiles):
                kind = _PELLET_KINDS.get(tile_type)
                if kind is not None:
                    yield TilePos(col, row), kind

    @staticmethod
    def wrap_x(x: int) -> int:
        """Wrap an x pixel coordinate into the virtual tunnel interval.

        The tunnel row acts as a ring of pixels that includes the hidden tiles
        beyond both screen edges, so x is wrapped into
        ``[TUNNEL_WRAP_MIN_X, TUNNEL_WRAP_MAX_X)``.
        """
        width = TUNNEL_WRAP_MAX_X - TUNNEL_WRAP_MIN_X
        return (x - TUNNEL_WRAP_MIN_X) % width + TUNNEL_WRAP_MIN_X
