"""Eaten ghosts: eyes return to the house at eyes speed and revive in their slot."""

import pytest

from pacman.config.constants import (
    BASE_SPEED_PX_PER_TICK,
    EYES_SPEED_PCT,
    HOUSE_BOUNCE_PX,
    HOUSE_ENTRY_X,
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SLOT_LEFT,
    HOUSE_SLOT_RIGHT,
    TUNNEL_ROW,
)
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.factory import create_ghosts
from pacman.domain.actors.ghosts.ghost import Ghost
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
from pacman.domain.tile import TileType

MAZE = Maze.classic()
ENTRY = PixelPos(HOUSE_ENTRY_X, HOUSE_EXIT.y)  # eyes enter the house here: row 14 at x = 111

# A bound on the trip home: the longest eyes route in the classic maze is well
# under 100 tiles, plus 24 px down and 16 px sideways in the house.
_MAX_TRIP_PX = 100 * 8 + 24 + 16
RETURN_TICK_LIMIT = int(_MAX_TRIP_PX / (EYES_SPEED_PCT / 100 * BASE_SPEED_PX_PER_TICK)) + 1
EXIT_TICK_LIMIT = 200

SLOTS = {
    GhostId.CHASER: HOUSE_SLOT_CENTER,
    GhostId.AMBUSHER: HOUSE_SLOT_CENTER,
    GhostId.FLANKER: HOUSE_SLOT_LEFT,
    GhostId.SHY: HOUSE_SLOT_RIGHT,
}

# Far corridor tiles with a direction that is open from them.
FAR_STARTS = [
    (TilePos(1, 4), Direction.DOWN),  # top-left corner
    (TilePos(26, 4), Direction.DOWN),  # top-right corner
    (TilePos(1, 32), Direction.UP),  # bottom-left corner
    (TilePos(26, 32), Direction.UP),  # bottom-right corner
    (TilePos(2, TUNNEL_ROW), Direction.LEFT),  # in the tunnel, heading away
    (TilePos(13, 26), Direction.LEFT),  # the player's start row
    (TilePos(21, 14), Direction.UP),  # beside the house
]


def make_ctx(mode: GhostMode = GhostMode.CHASE) -> TickContext:
    return TickContext(
        maze=MAZE,
        level=level_spec(1),
        global_mode=mode,
        fright_active=True,
        player_tile=TilePos(13, 26),
        player_direction=Direction.LEFT,
        chaser_tile=HOUSE_EXIT.tile,
        pellets_remaining=200,
        rng=GameRng(1),
    )


def eaten(ghost_id: GhostId, start: PixelPos, facing: Direction) -> Ghost:
    """Return the factory's ghost, frightened at ``start`` and then eaten."""
    ghost = create_ghosts()[ghost_id]
    ghost.reset(start, facing, Frightened())
    ghost.eat()
    return ghost


def trip_home(ghost: Ghost, ctx: TickContext) -> list[tuple[PixelPos, type[GhostState]]]:
    """Tick until the eyes revive; return the pose and state class after every tick."""
    trail: list[tuple[PixelPos, type[GhostState]]] = []
    for _ in range(RETURN_TICK_LIMIT):
        ghost.tick(ctx)
        trail.append((ghost.position, type(ghost.state)))
        if not isinstance(ghost.state, (Eyes, EnteringHouse)):
            return trail
    pytest.fail(f"eyes did not revive within {RETURN_TICK_LIMIT} ticks")


# ---------------------------------------------------------------------- eat


def test_eating_a_frightened_ghost_turns_it_into_eyes() -> None:
    ghost = eaten(GhostId.FLANKER, TilePos(6, 5).center, Direction.LEFT)

    assert isinstance(ghost.state, Eyes)
    assert (ghost.is_frightened, ghost.state.is_lethal, ghost.state.is_edible) == (
        False,
        False,
        False,
    )


@pytest.mark.parametrize("state", [Roaming(), WaitingInHouse(), Eyes(), EnteringHouse()])
def test_only_a_frightened_ghost_can_be_eaten(state: GhostState) -> None:
    # Touching a frightened ghost eats it; ghosts in other states are not edible.
    ghost = create_ghosts()[GhostId.FLANKER]
    ghost.reset(TilePos(6, 5).center, Direction.LEFT, state)

    with pytest.raises(ValueError, match="frightened"):
        ghost.eat()


# ----------------------------------------------------------------- the trip


def test_factory_gives_every_ghost_its_own_slot() -> None:
    # Chaser and ambusher use the center slot, flanker the left, shy the right.
    assert {gid: ghost.house_slot for gid, ghost in create_ghosts().items()} == SLOTS


@pytest.mark.parametrize("ghost_id", list(GhostId))
@pytest.mark.parametrize(("tile", "facing"), FAR_STARTS)
def test_eyes_reach_their_slot_from_far_tiles_and_revive(
    ghost_id: GhostId, tile: TilePos, facing: Direction
) -> None:
    # Navigate to tile (13, 14), enter at x = 111, down to y = 140,
    # sideways to the own slot, revive as a waiting ghost (the house decides
    # when it leaves; see the world tests).
    slot = SLOTS[ghost_id]
    ghost = eaten(ghost_id, tile.center, facing)

    trail = trip_home(ghost, make_ctx())

    # The pixels left in the revival tick already bounce in the slot.
    assert (ghost.position.x, type(ghost.state), ghost.is_frightened) == (
        slot.x,
        WaitingInHouse,
        False,
    )
    assert abs(ghost.position.y - slot.y) <= HOUSE_BOUNCE_PX
    outside = [position.tile for position, state in trail if state is Eyes]
    assert not any(MAZE.tile_type(t) in (TileType.HOUSE, TileType.DOOR) for t in outside)
    inside = [position for position, state in trail if state is EnteringHouse]
    descent = [p for p in inside if p.y != slot.y]
    assert all(p.x == HOUSE_ENTRY_X for p in descent)
    assert [p.y for p in descent] == sorted(p.y for p in descent)
    sideways = [p for p in inside if p.y == slot.y]
    assert all(abs(p.x - HOUSE_ENTRY_X) <= abs(slot.x - HOUSE_ENTRY_X) for p in sideways)


def test_eyes_turn_down_exactly_at_the_entry_point() -> None:
    # On row 14 at x = 111 the eyes enter the house.
    ghost = eaten(GhostId.FLANKER, TilePos(9, 14).center, Direction.RIGHT)
    ctx = make_ctx()
    for _ in range(RETURN_TICK_LIMIT):
        ghost.tick(ctx)
        if isinstance(ghost.state, EnteringHouse):
            break

    assert ghost.position.x == HOUSE_ENTRY_X
    assert HOUSE_EXIT.y <= ghost.position.y < HOUSE_SLOT_CENTER.y


@pytest.mark.parametrize("start", [ENTRY, PixelPos(HOUSE_ENTRY_X, HOUSE_EXIT.y + 2)])
def test_eyes_eaten_on_the_entry_go_straight_down(start: PixelPos) -> None:
    # Already on row 14 at x = 111 (e.g. eaten while leaving).
    ghost = eaten(GhostId.SHY, start, Direction.UP)

    ghost.tick(make_ctx())

    assert isinstance(ghost.state, EnteringHouse)
    assert (ghost.position.x, ghost.direction) == (HOUSE_ENTRY_X, Direction.DOWN)
    assert ghost.position.y > start.y


def test_eyes_already_on_their_slot_revive_without_moving() -> None:
    state = EnteringHouse()
    ghost = create_ghosts()[GhostId.FLANKER]
    ghost.reset(HOUSE_SLOT_LEFT, Direction.DOWN, state)

    state.step_pixel(ghost, make_ctx())

    assert ghost.position == HOUSE_SLOT_LEFT
    assert isinstance(ghost.state, WaitingInHouse)
    assert (ghost.is_waiting, ghost.is_frightened, ghost.is_eyes) == (True, False, False)


def test_eyes_move_at_eyes_speed_all_the_way_into_the_house() -> None:
    # Eyes speed beats house speed, also inside the house.
    ghost = eaten(GhostId.FLANKER, TilePos(1, 4).center, Direction.DOWN)
    ctx = make_ctx()
    speeds = set()
    for _ in range(RETURN_TICK_LIMIT):
        speeds.add(ghost.speed_pct(ctx))
        ghost.tick(ctx)
        if not isinstance(ghost.state, (Eyes, EnteringHouse)):
            break

    assert speeds == {EYES_SPEED_PCT}


def test_ghost_shows_as_eyes_until_it_revives() -> None:
    # Eyes all the way into the slot, a normal ghost after reviving.
    ghost = eaten(GhostId.FLANKER, TilePos(1, 4).center, Direction.DOWN)
    ctx = make_ctx()
    seen: set[tuple[type[GhostState], bool]] = {(type(ghost.state), ghost.is_eyes)}
    for _ in range(RETURN_TICK_LIMIT):
        ghost.tick(ctx)
        seen.add((type(ghost.state), ghost.is_eyes))
        if ghost.is_waiting:
            break

    assert seen == {(Eyes, True), (EnteringHouse, True), (WaitingInHouse, False)}


# ----------------------------------------------------------------- revival


def test_revived_ghost_is_not_frightened_even_after_an_energizer_on_the_way() -> None:
    # Eyes ignore energizers; the revived ghost is normal
    # and leaves roaming, not frightened.
    ghost = eaten(GhostId.FLANKER, TilePos(1, 4).center, Direction.DOWN)
    ctx = make_ctx()
    for _ in range(RETURN_TICK_LIMIT):
        ghost.on_energizer(frightens=True)
        ghost.tick(ctx)
        if not isinstance(ghost.state, (Eyes, EnteringHouse)):
            break
    revived_frightened = ghost.is_frightened
    ghost.release()
    for _ in range(EXIT_TICK_LIMIT):
        if not isinstance(ghost.state, LeavingHouse):
            break
        ghost.tick(ctx)

    assert (revived_frightened, ghost.is_frightened, type(ghost.state)) == (False, False, Roaming)


def test_mode_change_while_entering_counts_as_inside() -> None:
    # A scatter/chase change while inside makes the ghost exit facing RIGHT.
    ghost = eaten(GhostId.AMBUSHER, ENTRY, Direction.LEFT)
    ctx = make_ctx()
    ghost.tick(ctx)
    assert isinstance(ghost.state, EnteringHouse)
    ghost.on_mode_change()
    for _ in range(RETURN_TICK_LIMIT):
        if ghost.is_waiting:
            break
        ghost.tick(ctx)
    ghost.release()
    for _ in range(EXIT_TICK_LIMIT):
        if not isinstance(ghost.state, LeavingHouse):
            break
        ghost.tick(ctx)

    assert (ghost.position, ghost.direction, ghost.reversal_pending) == (
        HOUSE_EXIT,
        Direction.RIGHT,
        False,
    )
