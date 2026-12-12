"""Tests for the level table, the scatter/chase schedules and the ghost-house limits."""

from itertools import takewhile
from pathlib import Path

import pytest

from pacman.domain.enums import BonusKind, GhostId, GhostMode
from pacman.domain.levels import (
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


_EN_DASH = "\N{EN DASH}"  # separates level ranges such as 3-4 in the spec's bonus table
_MECHANICS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "MECHANICS.md"


def _table_rows(heading: str) -> list[list[str]]:
    """Return the body rows of the first table under ``heading`` in the gameplay spec."""
    section = _MECHANICS.read_text(encoding="utf-8").split(heading, 1)[1].splitlines()
    start = next(i for i, line in enumerate(section) if line.startswith("|"))
    lines = list(takewhile(lambda line: line.startswith("|"), section[start:]))
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def _spec_row(spec: LevelSpec) -> tuple[int, ...]:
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


# Every row of the spec's level table, levels 1 to 21+.
def test_every_level_row_matches_the_spec_level_table() -> None:
    rows = _table_rows("### 3.1 ")
    for cells in rows:
        level = int(cells[0].rstrip("+"))
        player, ghost, tunnel, e1_dots, e1_pct, e2_dots, e2_pct = map(int, cells[1:8])
        if cells[8] == "—":
            fright = (player, ghost, 0, 0)
        else:
            fright_player, fright_ghost, seconds, flashes = map(int, cells[8:12])
            fright = (fright_player, fright_ghost, seconds * 60, flashes)
        expected = (player, ghost, tunnel, e1_dots, e1_pct, e2_dots, e2_pct, *fright)
        assert _spec_row(level_spec(level)) == expected, f"level {level}"
    assert len(rows) == 21


# Every level range in the spec's bonus table gets its item and points.
def test_every_bonus_row_matches_the_spec_bonus_table() -> None:
    rows = _table_rows("### 3.2 ")
    for levels, kind, points in rows:
        first, _, last = levels.rstrip("+").partition(_EN_DASH)
        for level in range(int(first), int(last or first) + 1):
            spec = level_spec(level)
            assert spec.bonus_kind.name == kind.split("`")[1], f"level {level}"
            assert spec.bonus_points == int(points), f"level {level}"
    assert len(rows) == 8
