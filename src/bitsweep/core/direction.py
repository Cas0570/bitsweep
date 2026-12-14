from __future__ import annotations

from enum import Enum
from typing import Final


class Direction(Enum):
    """Cardinal directions as unit steps in screen coordinates.

    x grows to the right and y grows downwards, so UP is ``(0, -1)``.
    """

    UP = (0, -1)
    LEFT = (-1, 0)
    DOWN = (0, 1)
    RIGHT = (1, 0)

    @property
    def dx(self) -> int:
        """Return the horizontal component of a unit step."""
        return self.value[0]

    @property
    def dy(self) -> int:
        """Return the vertical component of a unit step."""
        return self.value[1]

    @property
    def opposite(self) -> Direction:
        """Return the direction of a reversed step."""
        return Direction((-self.dx, -self.dy))

    @property
    def is_horizontal(self) -> bool:
        """Return whether this direction changes the horizontal coordinate."""
        return self.dx != 0


# When two exits are equally close to a ghost's target, the earlier direction here wins,
# as in the arcade.
TIE_BREAK_ORDER: Final = (Direction.UP, Direction.LEFT, Direction.DOWN, Direction.RIGHT)
# A frightened ghost starts at a random index here and tries each direction clockwise until
# one is open and is not a reversal.
CLOCKWISE_ORDER: Final = (Direction.UP, Direction.RIGHT, Direction.DOWN, Direction.LEFT)
