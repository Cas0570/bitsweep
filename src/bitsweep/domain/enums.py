from enum import Enum, auto


class GhostId(Enum):
    """Identify ghosts in their processing order."""

    CHASER = auto()
    AMBUSHER = auto()
    FLANKER = auto()
    SHY = auto()


class GhostMode(Enum):
    """The two scheduled modes for roaming ghosts."""

    SCATTER = auto()
    CHASE = auto()


class PelletKind(Enum):
    """The kinds of collectible pellets in the maze."""

    DOT = auto()
    ENERGIZER = auto()


class BonusKind(Enum):
    """Identify bonus items by tier."""

    # The value is the item's tier: the order in which the items first appear across levels.
    CHERRY = 1
    STRAWBERRY = 2
    PEACH = 3
    APPLE = 4
    GRAPES = 5
    STARSHIP = 6
    BELL = 7
    KEY = 8


class GamePhaseKind(Enum):
    """The phases of the game flow."""

    READY = auto()
    PLAYING = auto()
    GHOST_EATEN = auto()
    DYING = auto()
    LEVEL_CLEAR = auto()
    GAME_OVER = auto()
