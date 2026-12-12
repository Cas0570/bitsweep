from dataclasses import replace
from itertools import pairwise

import pytest

from pacman.config.constants import (
    EYES_SPEED_PCT,
    EYES_TARGET_TILE,
    HOUSE_BOUNCE_PX,
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SLOT_LEFT,
    HOUSE_SLOT_RIGHT,
    HOUSE_SPEED_PCT,
    TUNNEL_ROW,
)
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.factory import create_ghosts
from pacman.domain.actors.ghosts.flanker import FlankerGhost
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.actors.ghosts.shy import ShyGhost
from pacman.domain.actors.ghosts.states import (
    EnteringHouse,
    Eyes,
    Frightened,
    GhostState,
    LeavingHouse,
    Roaming,
    WaitingInHouse,
)
from pacman.domain.context import TickContext
from pacman.domain.enums import GhostId, GhostMode
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze
from tests.domain.actors.ghosts.fakes import FixedRng

MAZE = Maze.classic()
MAX_TICKS = 2000
TUNNEL_TILE = TilePos(2, TUNNEL_ROW)  # tunnel tiles: cols 0-5 and 22-27 of row 17
OPEN_TILE = TilePos(6, 5)  # a corridor tile away from the tunnel


def make_ctx(level: int = 1, mode: GhostMode = GhostMode.SCATTER) -> TickContext:
    return TickContext(
        maze=MAZE,
        level=level_spec(level),
        global_mode=mode,
        fright_active=False,
        player_tile=TilePos(13, 26),
        player_direction=Direction.LEFT,
        chaser_tile=HOUSE_EXIT.tile,
        pellets_remaining=244,
        rng=GameRng(1),
    )


def waiting(start: PixelPos = HOUSE_SLOT_LEFT, facing: Direction = Direction.UP) -> Ghost:
    return FlankerGhost(start, facing, WaitingInHouse())


def exit_trail(ghost: Ghost, ctx: TickContext) -> list[tuple[PixelPos, Direction]]:
    """Tick until the ghost has left the house and return its pose after every pixel moved."""
    trail = []
    for _ in range(MAX_TICKS):
        before = ghost.position
        ghost.tick(ctx)
        if ghost.position != before:
            trail.append((ghost.position, ghost.direction))
        if not isinstance(ghost.state, LeavingHouse):
            return trail
    pytest.fail("ghost never left the house")


# --------------------------------------------------------------- start states


def test_chaser_starts_roaming_and_the_others_wait_in_their_slots() -> None:
    ghosts = create_ghosts()

    poses = {gid: (g.position, g.direction, type(g.state)) for gid, g in ghosts.items()}

    assert poses == {
        GhostId.CHASER: (HOUSE_EXIT, Direction.LEFT, Roaming),
        GhostId.AMBUSHER: (HOUSE_SLOT_CENTER, Direction.DOWN, WaitingInHouse),
        GhostId.FLANKER: (HOUSE_SLOT_LEFT, Direction.UP, WaitingInHouse),
        GhostId.SHY: (HOUSE_SLOT_RIGHT, Direction.UP, WaitingInHouse),
    }
    assert [g.is_waiting for g in ghosts.values()] == [False, True, True, True]


def test_a_ghost_roams_by_default() -> None:
    # A ghost created without a start state roams the maze.
    assert isinstance(ShyGhost(HOUSE_EXIT, Direction.LEFT).state, Roaming)


# ---------------------------------------------------------------- waiting


@pytest.mark.parametrize("facing", [Direction.UP, Direction.DOWN])
def test_waiting_ghost_bounces_around_the_slot_row(facing: Direction) -> None:
    # Waiting ghosts bounce around y = 140 (+-4 px, estimated) until released.
    ghost = waiting(HOUSE_SLOT_CENTER, facing)
    ctx = make_ctx()
    ys = []
    for _ in range(200):
        ghost.tick(ctx)
        assert ghost.position.x == HOUSE_SLOT_CENTER.x
        assert ghost.direction in (Direction.UP, Direction.DOWN)
        ys.append(ghost.position.y)

    low, high = HOUSE_SLOT_CENTER.y - HOUSE_BOUNCE_PX, HOUSE_SLOT_CENTER.y + HOUSE_BOUNCE_PX
    assert (min(ys), max(ys)) == (low, high)
    assert ghost.is_waiting


def test_waiting_ghost_ignores_a_mode_change() -> None:
    # Ghosts inside the house do not reverse on a mode change.
    ghost = waiting()
    ghost.on_mode_change()

    assert (ghost.reversal_pending, ghost.direction) == (False, Direction.UP)


# ---------------------------------------------------------------- leaving


def test_release_moves_sideways_then_up_and_roams_facing_left() -> None:
    ghost = waiting(HOUSE_SLOT_LEFT)
    ghost.release()
    assert isinstance(ghost.state, LeavingHouse)
    assert not ghost.is_waiting

    trail = exit_trail(ghost, make_ctx())

    on_center_line = next(i for i, (pos, _) in enumerate(trail) if pos.x == HOUSE_EXIT.x)
    sideways, upward = trail[: on_center_line + 1], trail[on_center_line + 1 : -1]
    assert sideways[-1] == (PixelPos(HOUSE_EXIT.x, HOUSE_SLOT_LEFT.y), Direction.RIGHT)
    assert all(pos.y == HOUSE_SLOT_LEFT.y and d is Direction.RIGHT for pos, d in sideways)
    assert upward
    assert all(pos.x == HOUSE_EXIT.x and d is Direction.UP for pos, d in upward)
    assert trail[-1] == (HOUSE_EXIT, Direction.LEFT)
    assert not ghost.reversal_pending


def test_right_slot_ghost_moves_left_to_the_center_line() -> None:
    ghost = waiting(HOUSE_SLOT_RIGHT)
    ghost.release()

    trail = exit_trail(ghost, make_ctx())

    assert trail[0] == (PixelPos(HOUSE_SLOT_RIGHT.x - 1, HOUSE_SLOT_RIGHT.y), Direction.LEFT)
    assert trail[-1] == (HOUSE_EXIT, Direction.LEFT)


def test_center_ghost_goes_straight_up() -> None:
    # Already on x = 111 (the house's center line), so no sideways leg.
    ghost = waiting(HOUSE_SLOT_CENTER, Direction.DOWN)
    ghost.release()

    trail = exit_trail(ghost, make_ctx())

    assert all(pos.x == HOUSE_EXIT.x for pos, _ in trail)
    assert trail[-1] == (HOUSE_EXIT, Direction.LEFT)


def test_mode_change_while_waiting_makes_the_ghost_exit_facing_right() -> None:
    # Instead of reversing, a ghost in the house remembers a scatter/chase change.
    ghost = waiting()
    ghost.on_mode_change()
    ghost.release()

    trail = exit_trail(ghost, make_ctx())

    assert trail[-1] == (HOUSE_EXIT, Direction.RIGHT)
    assert not ghost.reversal_pending


def test_mode_change_while_leaving_makes_the_ghost_exit_facing_right() -> None:
    # "While inside the house" includes the path out of it.
    ghost = waiting()
    ghost.release()
    ctx = make_ctx()
    for _ in range(10):
        ghost.tick(ctx)
    ghost.on_mode_change()

    trail = exit_trail(ghost, ctx)

    assert trail[-1] == (HOUSE_EXIT, Direction.RIGHT)


@pytest.mark.parametrize(
    ("state", "facing", "after"),
    [
        (LeavingHouse(), Direction.LEFT, Roaming),
        (LeavingHouse(mode_changed=True), Direction.RIGHT, Roaming),
        (LeavingHouse(frightened=True), Direction.LEFT, Frightened),
    ],
)
def test_leaving_ghost_already_on_the_exit_leaves_without_moving(
    state: LeavingHouse, facing: Direction, after: type[GhostState]
) -> None:
    ghost = FlankerGhost(HOUSE_EXIT, Direction.UP, state)

    state.step_pixel(ghost, make_ctx())

    assert (ghost.position, ghost.direction) == (HOUSE_EXIT, facing)
    assert isinstance(ghost.state, after)


def test_ghost_facing_right_heads_right_after_the_exit() -> None:
    # After the exit it navigates in the current mode.
    ghost = waiting()
    ghost.on_mode_change()
    ghost.release()
    ctx = make_ctx()
    exit_trail(ghost, ctx)

    for _ in range(4):
        ghost.tick(ctx)

    assert ghost.position.x > HOUSE_EXIT.x
    assert ghost.position.y == HOUSE_EXIT.y


def test_release_of_a_roaming_ghost_changes_nothing() -> None:
    # Only waiting ghosts are released.
    ghost = FlankerGhost(HOUSE_EXIT, Direction.LEFT)
    state = ghost.state
    ghost.release()

    assert ghost.state is state


def test_roaming_ghost_reverses_on_a_mode_change() -> None:
    ghost = FlankerGhost(HOUSE_EXIT, Direction.LEFT)
    ghost.on_mode_change()

    assert ghost.reversal_pending


# ------------------------------------------------------------------ speed

# Ghost speed priority, first match wins: eyes > in or leaving the house > tunnel tile >
# frightened > chaser in Elroy > the level's normal ghost speed.


def test_roaming_ghost_uses_normal_speed() -> None:
    # No higher-priority rule applies, so the level's normal ghost speed.
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT)
    ctx = make_ctx()

    assert ghost.speed_pct(ctx) == ctx.level.ghost_speed_pct


def test_roaming_ghost_on_a_tunnel_tile_uses_tunnel_speed() -> None:
    # Tunnel speed beats normal speed.
    ghost = FlankerGhost(TUNNEL_TILE.center, Direction.LEFT)
    ctx = make_ctx()

    assert ctx.level.ghost_tunnel_speed_pct != ctx.level.ghost_speed_pct
    assert ghost.speed_pct(ctx) == ctx.level.ghost_tunnel_speed_pct


@pytest.mark.parametrize("state", [WaitingInHouse(), LeavingHouse()])
def test_house_speed_beats_tunnel_speed(state: GhostState) -> None:
    # House speed beats tunnel speed (a house state on a tunnel tile).
    ghost = FlankerGhost(TUNNEL_TILE.center, Direction.LEFT, state)

    assert ghost.speed_pct(make_ctx()) == HOUSE_SPEED_PCT


def test_house_speed_in_the_slot_and_normal_speed_after_the_exit() -> None:
    # 50 % in the house and on the way out, then the level speed.
    ghost = waiting()
    ctx = make_ctx(level=5)
    in_house = ghost.speed_pct(ctx)
    ghost.release()
    leaving = ghost.speed_pct(ctx)
    exit_trail(ghost, ctx)

    assert (in_house, leaving, ghost.speed_pct(ctx)) == (
        HOUSE_SPEED_PCT,
        HOUSE_SPEED_PCT,
        ctx.level.ghost_speed_pct,
    )


@pytest.mark.parametrize("state", [Eyes(), EnteringHouse()])
def test_eyes_speed_beats_every_other_rule(state: GhostState) -> None:
    # Eyes speed beats every other speed, also for eyes entering the house (before house speed).
    ghost = FlankerGhost(TUNNEL_TILE.center, Direction.LEFT, state)

    assert ghost.speed_pct(make_ctx()) == EYES_SPEED_PCT


def test_frightened_speed_and_tunnel_priority() -> None:
    # Frightened speed off the tunnel; tunnel speed beats frightened speed.
    ctx = make_ctx(level=1)
    ctx = replace(ctx, level=replace(ctx.level, fright_ghost_speed_pct=55))
    open_ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, Frightened())
    tunnel_ghost = FlankerGhost(TUNNEL_TILE.center, Direction.LEFT, Frightened())

    assert (open_ghost.speed_pct(ctx), tunnel_ghost.speed_pct(ctx)) == (
        55,
        ctx.level.ghost_tunnel_speed_pct,
    )


# ------------------------------------------------------------------ flags


def test_state_flags() -> None:
    # Each state's flags: frightened, lethal (kills the player), edible.
    def flags(state: GhostState) -> tuple[bool, bool, bool]:
        return (state.is_frightened, state.is_lethal, state.is_edible)

    assert flags(WaitingInHouse()) == (False, True, False)
    assert flags(LeavingHouse()) == (False, True, False)
    assert flags(Roaming()) == (False, True, False)
    assert flags(Frightened()) == (True, False, True)
    assert flags(Eyes()) == (False, False, False)
    assert flags(EnteringHouse()) == (False, False, False)


def test_eyes_target_the_house_exit_tile() -> None:
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, Eyes())

    assert ghost.target_tile(make_ctx(mode=GhostMode.CHASE)) == EYES_TARGET_TILE


# ---------------------------------------------------------------- frightened


def test_energizer_reverses_a_roaming_ghost_and_frightens_it() -> None:
    # An energizer frightens a ghost in scatter/chase and forces it to reverse.
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT)

    ghost.on_energizer(frightens=True)

    assert isinstance(ghost.state, Frightened)
    assert (ghost.is_frightened, ghost.reversal_pending) == (True, True)


def test_energizer_without_fright_only_reverses() -> None:
    # Levels with no fright: the energizer only reverses the ghosts.
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT)

    ghost.on_energizer(frightens=False)

    assert isinstance(ghost.state, Roaming)
    assert (ghost.is_frightened, ghost.reversal_pending) == (False, True)


def test_energizer_during_a_fright_does_not_reverse_a_frightened_ghost() -> None:
    # Only ghosts in scatter/chase reverse.
    state = Frightened()
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, state)

    ghost.on_energizer(frightens=True)

    assert (ghost.state is state, ghost.reversal_pending) == (True, False)


@pytest.mark.parametrize("state", [Eyes(), EnteringHouse()])
def test_energizer_leaves_eyes_unaffected(state: GhostState) -> None:
    ghost = FlankerGhost(HOUSE_EXIT, Direction.DOWN, state)

    ghost.on_energizer(frightens=True)

    assert (ghost.state is state, ghost.is_frightened, ghost.reversal_pending) == (
        True,
        False,
        False,
    )


def test_waiting_ghost_turns_frightened_but_stays_inside() -> None:
    # Ghosts in the house become frightened (edible, harmless) but stay inside.
    ghost = waiting()
    ctx = make_ctx()

    ghost.on_energizer(frightens=True)
    for _ in range(60):
        ghost.tick(ctx)

    assert (ghost.is_waiting, ghost.is_frightened, ghost.reversal_pending) == (True, True, False)
    assert (ghost.state.is_lethal, ghost.state.is_edible) == (False, True)
    assert ghost.speed_pct(ctx) == HOUSE_SPEED_PCT


def test_energizer_without_fright_leaves_a_waiting_ghost_unchanged() -> None:
    # Levels with no fright: a ghost in the house neither turns frightened nor reverses.
    ghost = waiting()
    ctx = make_ctx()

    ghost.on_energizer(frightens=False)
    for _ in range(60):
        ghost.tick(ctx)

    assert (ghost.is_waiting, ghost.is_frightened, ghost.reversal_pending) == (True, False, False)
    assert (ghost.state.is_lethal, ghost.state.is_edible) == (True, False)
    ghost.release()
    exit_trail(ghost, ctx)
    assert isinstance(ghost.state, Roaming)


def test_energizer_inside_is_not_a_mode_change() -> None:
    # Only a scatter/chase change makes the ghost exit facing right.
    ghost = waiting()
    ghost.on_energizer(frightens=True)
    ghost.release()

    trail = exit_trail(ghost, make_ctx())

    assert trail[-1] == (HOUSE_EXIT, Direction.LEFT)


def test_ghost_released_during_a_fright_leaves_frightened() -> None:
    ghost = waiting()
    ghost.on_energizer(frightens=True)
    ghost.release()
    assert ghost.is_frightened

    exit_trail(ghost, make_ctx())

    assert isinstance(ghost.state, Frightened)


def test_fright_end_while_inside_restores_the_normal_look() -> None:
    ghost = waiting()
    ghost.on_energizer(frightens=True)
    ghost.release()

    ghost.on_fright_end()
    exit_trail(ghost, make_ctx())

    assert (ghost.is_frightened, ghost.state.is_lethal) == (False, True)


def test_fright_end_returns_to_scatter_chase_without_reversing() -> None:
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, Frightened())

    ghost.on_fright_end()

    assert isinstance(ghost.state, Roaming)
    assert (ghost.is_frightened, ghost.reversal_pending) == (False, False)


def test_fright_end_does_not_touch_other_states() -> None:
    state = Roaming()
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, state)

    ghost.on_fright_end()

    assert ghost.state is state


def test_frightened_plan_ignores_no_up_tiles() -> None:
    # Frightened ghosts ignore no-up tiles; roaming ghosts obey them.
    no_up = TilePos(12, 14)
    ctx = replace(make_ctx(), rng=FixedRng(0))
    ghost = FlankerGhost(no_up.center, Direction.LEFT)

    frightened = Frightened().plan(ghost, no_up, Direction.LEFT, ctx)
    roaming = Roaming().plan(ghost, no_up, Direction.LEFT, ctx)

    assert (frightened, roaming is Direction.UP) == (Direction.UP, False)


def test_eyes_plan_ignores_no_up_tiles() -> None:
    # Eyes may choose UP on a no-up tile. From (12, 14) the
    # tile above, (12, 13), is closest to the eyes target (13, 14).
    no_up = TilePos(12, 14)
    ghost = FlankerGhost(no_up.center, Direction.LEFT, Eyes())

    planned = Eyes().plan(ghost, no_up, Direction.LEFT, make_ctx())

    assert (MAZE.is_no_up(no_up), planned) == (True, Direction.UP)


def frightened_trail(seed: int) -> list[PixelPos]:
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, Frightened())
    ctx = replace(make_ctx(), rng=GameRng(seed))
    trail = []
    for _ in range(600):
        ghost.tick(ctx)
        trail.append(ghost.position)
    return trail


def test_frightened_wandering_is_reproducible_with_a_seeded_rng() -> None:
    # The same seed gives the same path; another seed another path.
    assert frightened_trail(1980) == frightened_trail(1980)
    assert frightened_trail(1980) != frightened_trail(7)


def test_frightened_ghost_never_turns_back_on_its_own() -> None:
    ghost = FlankerGhost(OPEN_TILE.center, Direction.LEFT, Frightened())
    ctx = replace(make_ctx(), rng=GameRng(3))
    directions = []
    for _ in range(600):
        ghost.tick(ctx)
        directions.append(ghost.direction)

    reversals = [a for a, b in pairwise(directions) if b is a.opposite]
    assert reversals == []
