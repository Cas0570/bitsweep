"""Build the four ghosts at their start positions and put them back there."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import NamedTuple

from pacman.config.constants import HOUSE_EXIT, HOUSE_SLOT_CENTER, HOUSE_SLOT_LEFT, HOUSE_SLOT_RIGHT
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos
from pacman.domain.actors.ghosts.ambusher import AmbusherGhost
from pacman.domain.actors.ghosts.chaser import ChaserGhost
from pacman.domain.actors.ghosts.flanker import FlankerGhost
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.actors.ghosts.shy import ShyGhost
from pacman.domain.actors.ghosts.states import GhostState, WaitingInHouse
from pacman.domain.enums import GhostId


class _Spawn(NamedTuple):
    """Where and how a ghost starts a level or a new life."""

    start: PixelPos
    facing: Direction
    waits_in_house: bool


# The chaser roams from the exit point; the others wait in their slots.
_SPAWNS: Mapping[GhostId, _Spawn] = MappingProxyType(
    {
        GhostId.CHASER: _Spawn(HOUSE_EXIT, Direction.LEFT, waits_in_house=False),
        GhostId.AMBUSHER: _Spawn(HOUSE_SLOT_CENTER, Direction.DOWN, waits_in_house=True),
        GhostId.FLANKER: _Spawn(HOUSE_SLOT_LEFT, Direction.UP, waits_in_house=True),
        GhostId.SHY: _Spawn(HOUSE_SLOT_RIGHT, Direction.UP, waits_in_house=True),
    }
)


def _start_state(spawn: _Spawn) -> GhostState | None:
    """Return the state a ghost starts in; ``None`` is the ghost's default (roaming)."""
    return WaitingInHouse() if spawn.waits_in_house else None


def create_ghosts() -> dict[GhostId, Ghost]:
    """Create one ghost per personality at its start pose and state.

    The chaser roams from the exit point; the others wait in their house
    slots until released. Eaten ghosts revive in their own slot: the chaser
    and the ambusher in the center one.

    Returns:
        A new ghost for every ``GhostId``, in ``GhostId`` (processing) order.
    """
    chaser, ambusher, flanker, shy = (_SPAWNS[ghost_id] for ghost_id in GhostId)
    return {
        GhostId.CHASER: ChaserGhost(
            chaser.start, chaser.facing, _start_state(chaser), house_slot=HOUSE_SLOT_CENTER
        ),
        GhostId.AMBUSHER: AmbusherGhost(
            ambusher.start, ambusher.facing, _start_state(ambusher), house_slot=HOUSE_SLOT_CENTER
        ),
        GhostId.FLANKER: FlankerGhost(
            flanker.start, flanker.facing, _start_state(flanker), house_slot=HOUSE_SLOT_LEFT
        ),
        GhostId.SHY: ShyGhost(
            shy.start, shy.facing, _start_state(shy), house_slot=HOUSE_SLOT_RIGHT
        ),
    }


def reset_ghosts(ghosts: Mapping[GhostId, Ghost]) -> None:
    """Put every ghost back at its start pose and state (new life or new level).

    Args:
        ghosts: The ghosts by id, as ``create_ghosts`` built them.
    """
    for ghost_id, ghost in ghosts.items():
        spawn = _SPAWNS[ghost_id]
        ghost.reset(spawn.start, spawn.facing, _start_state(spawn))
