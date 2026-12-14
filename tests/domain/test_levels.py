"""Tests for the level table, the scatter/chase schedules and the ghost-house limits."""

import pytest

from bitsweep.domain.enums import BonusKind, GhostId, GhostMode
from bitsweep.domain.levels import (
    GLOBAL_COUNTER_OFF_AT,
    GLOBAL_RELEASE_AT,
    RELEASE_ORDER,
    LevelSpec,
    house_dot_limit,
    house_idle_limit_ticks,
    level_spec,
    mode_schedule,
)


# Speeds in % of base speed: player, ghost, tunnel | Elroy 1 pellets remaining, Elroy 1 %,
# Elroy 2 pellets remaining, Elroy 2 % | fright player %,
# fright ghost %, fright ticks, flashes.
@pytest.mark.parametrize(
    ("level", "row"),
    [
        (1, (80, 75, 40, 20, 80, 10, 85, 90, 50, 360, 5)),
        (4, (90, 85, 45, 40, 90, 20, 95, 95, 55, 180, 5)),
        (9, (100, 95, 50, 60, 100, 30, 105, 100, 60, 60, 3)),
        (14, (100, 95, 50, 80, 100, 40, 105, 100, 60, 180, 5)),
        (18, (100, 95, 50, 100, 100, 50, 105, 100, 60, 60, 3)),
    ],
)
def test_level_rows(level: int, row: tuple[int, ...]) -> None:
    spec = level_spec(level)
    assert (
        spec.player_speed_pct,
        spec.ghost_speed_pct,
        spec.ghost_tunnel_speed_pct,
        spec.elroy1_dots,
        spec.elroy1_speed_pct,
        spec.elroy2_dots,
        spec.elroy2_speed_pct,
        spec.fright_player_speed_pct,
        spec.fright_ghost_speed_pct,
        spec.fright_ticks,
        spec.fright_flashes,
    ) == row
    assert spec.has_fright


# Some levels have no fright; their fright speeds fall back to the normal speeds.
@pytest.mark.parametrize("level", [17, 19, 20, 21, 256, 10_000])
def test_levels_without_fright(level: int) -> None:
    spec = level_spec(level)
    assert not spec.has_fright
    assert spec.fright_ticks == 0
    assert spec.fright_flashes == 0
    assert spec.fright_player_speed_pct == spec.player_speed_pct
    assert spec.fright_ghost_speed_pct == spec.ghost_speed_pct


# Level 21 and beyond share one row; the player slows to 90 %.
@pytest.mark.parametrize("level", [21, 256, 10_000])
def test_levels_21_and_up_share_the_last_row(level: int) -> None:
    spec = level_spec(level)
    assert spec == level_spec(21)
    assert spec.player_speed_pct == 90
    assert spec.ghost_speed_pct == 95
    assert (spec.elroy1_dots, spec.elroy2_dots) == (120, 60)


@pytest.mark.parametrize("level", [0, -1])
def test_invalid_levels_raise(level: int) -> None:
    with pytest.raises(ValueError):
        level_spec(level)


def test_level_spec_is_immutable() -> None:
    spec: LevelSpec = level_spec(1)
    with pytest.raises(AttributeError):
        spec.player_speed_pct = 100  # type: ignore[misc]


# Bonus item and its points per level.
@pytest.mark.parametrize(
    ("level", "kind", "points"),
    [
        (1, BonusKind.CHERRY, 100),
        (2, BonusKind.STRAWBERRY, 300),
        (3, BonusKind.PEACH, 500),
        (4, BonusKind.PEACH, 500),
        (5, BonusKind.APPLE, 700),
        (8, BonusKind.GRAPES, 1000),
        (9, BonusKind.STARSHIP, 2000),
        (12, BonusKind.BELL, 3000),
        (13, BonusKind.KEY, 5000),
        (256, BonusKind.KEY, 5000),
    ],
)
def test_bonus_items(level: int, kind: BonusKind, points: int) -> None:
    spec = level_spec(level)
    assert (spec.bonus_kind, spec.bonus_points) == (kind, points)


# Scatter/chase phase lengths in ticks, starting with scatter; None means forever.
@pytest.mark.parametrize(
    ("level", "durations"),
    [
        (1, [420, 1200, 420, 1200, 300, 1200, 300, None]),
        (2, [420, 1200, 420, 1200, 300, 61980, 1, None]),
        (4, [420, 1200, 420, 1200, 300, 61980, 1, None]),
        (5, [300, 1200, 300, 1200, 300, 62220, 1, None]),
        (300, [300, 1200, 300, 1200, 300, 62220, 1, None]),
    ],
)
def test_mode_schedule(level: int, durations: list[int | None]) -> None:
    schedule = mode_schedule(level)
    assert [phase.duration_ticks for phase in schedule] == durations
    assert [phase.mode for phase in schedule] == [GhostMode.SCATTER, GhostMode.CHASE] * 4


def test_mode_schedule_unpacks_as_pairs() -> None:
    mode, duration = mode_schedule(1)[0]
    assert (mode, duration) == (GhostMode.SCATTER, 420)


# Personal dot limits for leaving the house.
@pytest.mark.parametrize(
    ("ghost", "limits_for_levels_1_2_3_9"),
    [
        (GhostId.CHASER, (0, 0, 0, 0)),
        (GhostId.AMBUSHER, (0, 0, 0, 0)),
        (GhostId.FLANKER, (30, 0, 0, 0)),
        (GhostId.SHY, (60, 50, 0, 0)),
    ],
)
def test_house_dot_limits(ghost: GhostId, limits_for_levels_1_2_3_9: tuple[int, ...]) -> None:
    levels = (1, 2, 3, 9)
    assert tuple(house_dot_limit(ghost, lvl) for lvl in levels) == limits_for_levels_1_2_3_9


def test_release_order_is_ambusher_flanker_shy() -> None:
    assert RELEASE_ORDER == (GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY)


# Global counter after a lost life: release thresholds and switch-off point.
def test_global_release_values() -> None:
    assert dict(GLOBAL_RELEASE_AT) == {GhostId.AMBUSHER: 7, GhostId.FLANKER: 17, GhostId.SHY: 32}
    assert GLOBAL_COUNTER_OFF_AT == 32


# Idle-timer limit in ticks: 4 s on levels 1-4, 3 s from level 5.
@pytest.mark.parametrize(("level", "ticks"), [(1, 240), (4, 240), (5, 180), (100, 180)])
def test_house_idle_limit(level: int, ticks: int) -> None:
    assert house_idle_limit_ticks(level) == ticks


_TICKS_PER_SECOND = 60  # the game runs 60 ticks a second; fright lengths are in seconds

# Fright on a level: the player's and the ghosts' speed in % of the base speed, how long it
# lasts in seconds, and how many times the ghosts flash before it ends.
type _Fright = tuple[int, int, int, int]
# A row of the level table: the level; the player's, the ghosts' and the ghosts' tunnel speed
# in % of the base speed; for Elroy 1 and then Elroy 2, the pellets left that start it and its
# speed in %; then the fright, or None on a level without fright.
type _LevelRow = tuple[int, int, int, int, int, int, int, int, _Fright | None]

_LEVEL_TABLE_ROWS: tuple[_LevelRow, ...] = (
    (1, 80, 75, 40, 20, 80, 10, 85, (90, 50, 6, 5)),
    (2, 90, 85, 45, 30, 90, 15, 95, (95, 55, 5, 5)),
    (3, 90, 85, 45, 40, 90, 20, 95, (95, 55, 4, 5)),
    (4, 90, 85, 45, 40, 90, 20, 95, (95, 55, 3, 5)),
    (5, 100, 95, 50, 40, 100, 20, 105, (100, 60, 2, 5)),
    (6, 100, 95, 50, 50, 100, 25, 105, (100, 60, 5, 5)),
    (7, 100, 95, 50, 50, 100, 25, 105, (100, 60, 2, 5)),
    (8, 100, 95, 50, 50, 100, 25, 105, (100, 60, 2, 5)),
    (9, 100, 95, 50, 60, 100, 30, 105, (100, 60, 1, 3)),
    (10, 100, 95, 50, 60, 100, 30, 105, (100, 60, 5, 5)),
    (11, 100, 95, 50, 60, 100, 30, 105, (100, 60, 2, 5)),
    (12, 100, 95, 50, 80, 100, 40, 105, (100, 60, 1, 3)),
    (13, 100, 95, 50, 80, 100, 40, 105, (100, 60, 1, 3)),
    (14, 100, 95, 50, 80, 100, 40, 105, (100, 60, 3, 5)),
    (15, 100, 95, 50, 100, 100, 50, 105, (100, 60, 1, 3)),
    (16, 100, 95, 50, 100, 100, 50, 105, (100, 60, 1, 3)),
    (17, 100, 95, 50, 100, 100, 50, 105, None),
    (18, 100, 95, 50, 100, 100, 50, 105, (100, 60, 1, 3)),
    (19, 100, 95, 50, 120, 100, 60, 105, None),
    (20, 100, 95, 50, 120, 100, 60, 105, None),
    (21, 90, 95, 50, 120, 100, 60, 105, None),  # and every level after it
)

# A row of the bonus table: the first and the last level of its range (None: the range has
# no end), the bonus item and its points.
_BONUS_TABLE_ROWS: tuple[tuple[int, int | None, BonusKind, int], ...] = (
    (1, 1, BonusKind.CHERRY, 100),
    (2, 2, BonusKind.STRAWBERRY, 300),
    (3, 4, BonusKind.PEACH, 500),
    (5, 6, BonusKind.APPLE, 700),
    (7, 8, BonusKind.GRAPES, 1000),
    (9, 10, BonusKind.STARSHIP, 2000),
    (11, 12, BonusKind.BELL, 3000),
    (13, None, BonusKind.KEY, 5000),
)
# The last range, which has no end, is checked from its first level up to this one.
_OPEN_RANGE_CHECKED_UP_TO = 256


def _spec_row(spec: LevelSpec) -> tuple[int, ...]:
    """Return the values of ``spec`` in the order of a level-table row, fright in ticks."""
    return (
        spec.player_speed_pct,
        spec.ghost_speed_pct,
        spec.ghost_tunnel_speed_pct,
        spec.elroy1_dots,
        spec.elroy1_speed_pct,
        spec.elroy2_dots,
        spec.elroy2_speed_pct,
        spec.fright_player_speed_pct,
        spec.fright_ghost_speed_pct,
        spec.fright_ticks,
        spec.fright_flashes,
    )


# Every row of the level table, from level 1 to the row that level 21 and up share: the
# speeds, the Elroy thresholds and the fright. A level without fright has no fright time and
# no flashes, and its fright speeds are its normal speeds.
def test_every_row_of_the_level_table() -> None:
    for level, *speeds_and_elroy, fright in _LEVEL_TABLE_ROWS:
        player, ghost = speeds_and_elroy[:2]
        if fright is None:
            fright_values = (player, ghost, 0, 0)
        else:
            fright_player, fright_ghost, seconds, flashes = fright
            fright_values = (fright_player, fright_ghost, seconds * _TICKS_PER_SECOND, flashes)
        spec = level_spec(level)
        assert _spec_row(spec) == (*speeds_and_elroy, *fright_values), f"level {level}"
        assert spec.has_fright == (fright is not None), f"level {level}"
    # One row per level, from 1 to 21, in order.
    assert [level for level, *_ in _LEVEL_TABLE_ROWS] == list(range(1, 22))
    assert len(_LEVEL_TABLE_ROWS) == 21


# Every level in a row of the bonus table gets that row's bonus item and points; from level
# 13 on it is always the KEY for 5000.
def test_every_row_of_the_bonus_table() -> None:
    checked: list[int] = []
    for first, last, kind, points in _BONUS_TABLE_ROWS:
        end = _OPEN_RANGE_CHECKED_UP_TO if last is None else last
        for level in range(first, end + 1):
            spec = level_spec(level)
            assert (spec.bonus_kind, spec.bonus_points) == (kind, points), f"level {level}"
            checked.append(level)
    # The ranges follow each other from level 1, without gaps or overlaps.
    assert checked == list(range(1, _OPEN_RANGE_CHECKED_UP_TO + 1))
    assert len(_BONUS_TABLE_ROWS) == 8
