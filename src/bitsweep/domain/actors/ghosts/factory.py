"""Build the four ghosts at their start positions and put them back there."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from bitsweep.config.constants import (
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SLOT_LEFT,
    HOUSE_SLOT_RIGHT,
)
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos
from bitsweep.domain.actors.ghosts.ambusher import AmbusherGhost
from bitsweep.domain.actors.ghosts.chaser import ChaserGhost
from bitsweep.domain.actors.ghosts.flanker import FlankerGhost
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.actors.ghosts.shy import ShyGhost
from bitsweep.domain.actors.ghosts.states import GhostState, Roaming, WaitingInHouse
from bitsweep.domain.enums import GhostId


@dataclass(frozen=True, slots=True)
class _Spawn:
    """Where and how a ghost starts a level or a new life, and where its eyes revive."""

    kind: type[Ghost]
    start: PixelPos
    facing: Direction
    house_slot: PixelPos
    waits_in_house: bool


# The chaser roams from the exit point; the others wait in their slots. Eaten ghosts revive in
# their own slot: the chaser and the ambusher in the center one. Listed in GhostId order.
_SPAWNS: Mapping[GhostId, _Spawn] = MappingProxyType(
    {
        GhostId.CHASER: _Spawn(
            ChaserGhost, HOUSE_EXIT, Direction.LEFT, HOUSE_SLOT_CENTER, waits_in_house=False
        ),
        GhostId.AMBUSHER: _Spawn(
            AmbusherGhost, HOUSE_SLOT_CENTER, Direction.DOWN, HOUSE_SLOT_CENTER, waits_in_house=True
        ),
        GhostId.FLANKER: _Spawn(
            FlankerGhost, HOUSE_SLOT_LEFT, Direction.UP, HOUSE_SLOT_LEFT, waits_in_house=True
        ),
        GhostId.SHY: _Spawn(
            ShyGhost, HOUSE_SLOT_RIGHT, Direction.UP, HOUSE_SLOT_RIGHT, waits_in_house=True
        ),
    }
)


def _start_state(spawn: _Spawn) -> GhostState:
    """Return a fresh state for a ghost starting at ``spawn``."""
    return WaitingInHouse() if spawn.waits_in_house else Roaming()


def create_ghosts() -> dict[GhostId, Ghost]:
    """Create one ghost per personality at its start pose and state.

    The chaser roams from the exit point; the others wait in their house
    slots until released. Eaten ghosts revive in their own slot: the chaser
    and the ambusher in the center one.

    Returns:
        A new ghost for every ``GhostId``, in ``GhostId`` (processing) order.
    """
    return {
        ghost_id: spawn.kind(
            spawn.start, spawn.facing, _start_state(spawn), house_slot=spawn.house_slot
        )
        for ghost_id, spawn in _SPAWNS.items()
    }


def reset_ghosts(ghosts: Mapping[GhostId, Ghost]) -> None:
    """Put every ghost back at its start pose and state (new life or new level).

    Args:
        ghosts: The ghosts by id, as ``create_ghosts`` built them.
    """
    for ghost_id, ghost in ghosts.items():
        spawn = _SPAWNS[ghost_id]
        ghost.reset(spawn.start, spawn.facing, _start_state(spawn))
