"""Per-level rules: the level table, scatter/chase schedules and ghost-house limits.

Every level from 21 on uses the ``21+`` row; the level counter itself is
unbounded.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, NamedTuple

from bitsweep.core.timer import seconds_to_ticks
from bitsweep.domain.enums import BonusKind, GhostId, GhostMode


@dataclass(frozen=True, slots=True)
class LevelSpec:
    """Everything that changes from level to level.

    Speeds are percentages of the base speed. On levels without a fright
    (``fright_ticks == 0``) the fright speeds equal the normal speeds, so code
    that reads them changes nothing; energizers then only force a reversal.
    """

    player_speed_pct: int
    ghost_speed_pct: int
    ghost_tunnel_speed_pct: int
    elroy1_dots: int
    elroy1_speed_pct: int
    elroy2_dots: int
    elroy2_speed_pct: int
    fright_player_speed_pct: int
    fright_ghost_speed_pct: int
    fright_ticks: int
    fright_flashes: int
    bonus_kind: BonusKind
    bonus_points: int

    @property
    def has_fright(self) -> bool:
        """Whether energizers frighten ghosts on this level."""
        return self.fright_ticks > 0


class ModePhase(NamedTuple):
    """One phase of the scatter/chase schedule."""

    mode: GhostMode
    duration_ticks: int | None  # None = lasts forever


# --------------------------------------------------------------------------
# Bonus items: (first level, kind, points), ascending.
# --------------------------------------------------------------------------
_BONUS_TABLE: Final = (
    (1, BonusKind.CHERRY, 100),
    (2, BonusKind.STRAWBERRY, 300),
    (3, BonusKind.PEACH, 500),
    (5, BonusKind.APPLE, 700),
    (7, BonusKind.GRAPES, 1000),
    (9, BonusKind.STARSHIP, 2000),
    (11, BonusKind.BELL, 3000),
    (13, BonusKind.KEY, 5000),
)


def _bonus_for(level: int) -> tuple[BonusKind, int]:
    kind, points = _BONUS_TABLE[0][1], _BONUS_TABLE[0][2]
    for first_level, row_kind, row_points in _BONUS_TABLE:
        if level >= first_level:
            kind, points = row_kind, row_points
    return kind, points


_NO_FRIGHT: Final = None


def _spec(
    level: int,
    speeds: tuple[int, int, int],
    elroy: tuple[int, int, int, int],
    fright: tuple[int, int, int, int] | None,
) -> LevelSpec:
    """Build one table row.

    Args:
        level: first level the row applies to (for the bonus lookup).
        speeds: player, ghost, ghost tunnel speed in %.
        elroy: Elroy 1 dots, Elroy 1 %, Elroy 2 dots, Elroy 2 %.
        fright: player %, ghost %, seconds, flashes; ``None`` = no fright.
    """
    player, ghost, tunnel = speeds
    bonus_kind, bonus_points = _bonus_for(level)
    if fright is None:
        fright_player, fright_ghost, fright_ticks, flashes = player, ghost, 0, 0
    else:
        fright_player, fright_ghost, seconds, flashes = fright
        fright_ticks = seconds_to_ticks(seconds)
    return LevelSpec(
        player_speed_pct=player,
        ghost_speed_pct=ghost,
        ghost_tunnel_speed_pct=tunnel,
        elroy1_dots=elroy[0],
        elroy1_speed_pct=elroy[1],
        elroy2_dots=elroy[2],
        elroy2_speed_pct=elroy[3],
        fright_player_speed_pct=fright_player,
        fright_ghost_speed_pct=fright_ghost,
        fright_ticks=fright_ticks,
        fright_flashes=flashes,
        bonus_kind=bonus_kind,
        bonus_points=bonus_points,
    )


# --------------------------------------------------------------------------
# Level table. Index 0 = level 1, last row = levels 21+.
# --------------------------------------------------------------------------
_SLOW: Final = (90, 85, 45)  # levels 2-4
_FAST: Final = (100, 95, 50)  # levels 5-20
_FRIGHT_SLOW: Final = (95, 55)  # levels 2-4
_FRIGHT_FAST: Final = (100, 60)  # levels 5+

_LEVEL_TABLE: Final[tuple[LevelSpec, ...]] = (
    _spec(1, (80, 75, 40), (20, 80, 10, 85), (90, 50, 6, 5)),
    _spec(2, _SLOW, (30, 90, 15, 95), (*_FRIGHT_SLOW, 5, 5)),
    _spec(3, _SLOW, (40, 90, 20, 95), (*_FRIGHT_SLOW, 4, 5)),
    _spec(4, _SLOW, (40, 90, 20, 95), (*_FRIGHT_SLOW, 3, 5)),
    _spec(5, _FAST, (40, 100, 20, 105), (*_FRIGHT_FAST, 2, 5)),
    _spec(6, _FAST, (50, 100, 25, 105), (*_FRIGHT_FAST, 5, 5)),
    _spec(7, _FAST, (50, 100, 25, 105), (*_FRIGHT_FAST, 2, 5)),
    _spec(8, _FAST, (50, 100, 25, 105), (*_FRIGHT_FAST, 2, 5)),
    _spec(9, _FAST, (60, 100, 30, 105), (*_FRIGHT_FAST, 1, 3)),
    _spec(10, _FAST, (60, 100, 30, 105), (*_FRIGHT_FAST, 5, 5)),
    _spec(11, _FAST, (60, 100, 30, 105), (*_FRIGHT_FAST, 2, 5)),
    _spec(12, _FAST, (80, 100, 40, 105), (*_FRIGHT_FAST, 1, 3)),
    _spec(13, _FAST, (80, 100, 40, 105), (*_FRIGHT_FAST, 1, 3)),
    _spec(14, _FAST, (80, 100, 40, 105), (*_FRIGHT_FAST, 3, 5)),
    _spec(15, _FAST, (100, 100, 50, 105), (*_FRIGHT_FAST, 1, 3)),
    _spec(16, _FAST, (100, 100, 50, 105), (*_FRIGHT_FAST, 1, 3)),
    _spec(17, _FAST, (100, 100, 50, 105), _NO_FRIGHT),
    _spec(18, _FAST, (100, 100, 50, 105), (*_FRIGHT_FAST, 1, 3)),
    _spec(19, _FAST, (120, 100, 60, 105), _NO_FRIGHT),
    _spec(20, _FAST, (120, 100, 60, 105), _NO_FRIGHT),
    _spec(21, (90, 95, 50), (120, 100, 60, 105), _NO_FRIGHT),
)


def level_spec(level: int) -> LevelSpec:
    """Return the spec for ``level`` (1-based, unbounded; 21+ share the last row).

    Raises:
        ValueError: if ``level`` is below 1.
    """
    if level < 1:
        raise ValueError(f"level must be >= 1, got {level}")
    return _LEVEL_TABLE[min(level, len(_LEVEL_TABLE)) - 1]


# --------------------------------------------------------------------------
# Scatter/chase schedule
# --------------------------------------------------------------------------
_ONE_TICK: Final = 1  # the 1/60 s scatter on levels 2+
_FIRST_MIDDLE_LEVEL: Final = 2
_FIRST_LATE_LEVEL: Final = 5


def _schedule(
    early_scatter_s: float, third_chase_s: float, last_scatter_ticks: int
) -> tuple[ModePhase, ...]:
    """Build a schedule; only these three values differ between level groups."""
    scatter, chase = GhostMode.SCATTER, GhostMode.CHASE
    return (
        ModePhase(scatter, seconds_to_ticks(early_scatter_s)),
        ModePhase(chase, seconds_to_ticks(20)),
        ModePhase(scatter, seconds_to_ticks(early_scatter_s)),
        ModePhase(chase, seconds_to_ticks(20)),
        ModePhase(scatter, seconds_to_ticks(5)),
        ModePhase(chase, seconds_to_ticks(third_chase_s)),
        ModePhase(scatter, last_scatter_ticks),
        ModePhase(chase, None),
    )


_SCHEDULE_LEVEL_1: Final = _schedule(7, 20, seconds_to_ticks(5))
_SCHEDULE_LEVELS_2_TO_4: Final = _schedule(7, 1033, _ONE_TICK)
_SCHEDULE_LEVELS_5_UP: Final = _schedule(5, 1037, _ONE_TICK)


def mode_schedule(level: int) -> tuple[ModePhase, ...]:
    """Return the scatter/chase phases for ``level``, starting with scatter."""
    level_spec(level)  # validates the level
    if level < _FIRST_MIDDLE_LEVEL:
        return _SCHEDULE_LEVEL_1
    if level < _FIRST_LATE_LEVEL:
        return _SCHEDULE_LEVELS_2_TO_4
    return _SCHEDULE_LEVELS_5_UP


# --------------------------------------------------------------------------
# Ghost house: personal counters, global counter after a lost life, idle timer
# --------------------------------------------------------------------------
RELEASE_ORDER: Final = (GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY)

# Personal dot limits for level 1, level 2, levels 3+.
_PERSONAL_DOT_LIMITS: Final[Mapping[GhostId, tuple[int, int, int]]] = MappingProxyType(
    {
        GhostId.CHASER: (0, 0, 0),
        GhostId.AMBUSHER: (0, 0, 0),
        GhostId.FLANKER: (30, 0, 0),
        GhostId.SHY: (60, 50, 0),
    }
)

# Global counter values that release each ghost after a life is lost.
GLOBAL_RELEASE_AT: Final[Mapping[GhostId, int]] = MappingProxyType(
    {GhostId.AMBUSHER: 7, GhostId.FLANKER: 17, GhostId.SHY: 32}
)
GLOBAL_COUNTER_OFF_AT: Final = 32  # switched off here regardless (deliberate arcade bug fix)

_IDLE_LIMIT_EARLY_TICKS: Final = seconds_to_ticks(4)  # levels 1-4
_IDLE_LIMIT_LATE_TICKS: Final = seconds_to_ticks(3)  # levels 5+


def house_dot_limit(ghost: GhostId, level: int) -> int:
    """Pellets the ghost's personal counter must reach before release."""
    level_spec(level)  # validates the level
    limits = _PERSONAL_DOT_LIMITS[ghost]
    return limits[min(level, len(limits)) - 1]


def house_idle_limit_ticks(level: int) -> int:
    """Ticks without a pellet eaten before a waiting ghost is forced out."""
    level_spec(level)  # validates the level
    return _IDLE_LIMIT_EARLY_TICKS if level < _FIRST_LATE_LEVEL else _IDLE_LIMIT_LATE_TICKS
