from enum import Enum


class TileType(Enum):
    """The tile markers used in maze layout files."""

    WALL = "#"
    DOT = "."
    ENERGIZER = "o"
    CORRIDOR = " "
    TUNNEL = "T"
    DOOR = "-"
    HOUSE = "H"
