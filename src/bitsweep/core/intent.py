from __future__ import annotations

from dataclasses import dataclass

from bitsweep.core.direction import Direction


@dataclass(frozen=True, slots=True)
class Intent:
    """The player's input for one simulation tick.

    Attributes:
        direction: The requested direction, or ``None`` to keep the buffered one.
        pause: Whether pause was pressed since the previous tick.
        quit: Whether quit was pressed since the previous tick.
        debug_toggle: Whether the debug overlay toggle was pressed since the previous tick.
        invincible_toggle: Whether the invincibility toggle was pressed since the previous tick.
        mute_toggle: Whether the mute toggle was pressed since the previous tick.
    """

    direction: Direction | None = None
    pause: bool = False
    quit: bool = False
    debug_toggle: bool = False
    invincible_toggle: bool = False
    mute_toggle: bool = False
