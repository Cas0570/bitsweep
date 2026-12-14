"""Read-only views of game state that the replay hash covers.

Each view only reads: it shows the value that decides later ticks and offers no way to change it.
"""

import pytest

from bitsweep.config.constants import (
    BASE_SPEED_PX_PER_TICK,
    BONUS_POINTS_DISPLAY_TICKS,
    BONUS_SPAWN_PELLETS,
    BONUS_TILE,
    MAZE_ROW_OFFSET,
    PLAYER_START,
    RNG_SEED,
)
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import TilePos
from bitsweep.core.intent import Intent
from bitsweep.core.rng import GameRng
from bitsweep.domain.actors.ghosts.factory import create_ghosts
from bitsweep.domain.actors.ghosts.states import LeavingHouse
from bitsweep.domain.actors.player import Player
from bitsweep.domain.bonus import BonusItem
from bitsweep.domain.enums import GhostId
from bitsweep.domain.events import EnergizerEaten
from bitsweep.domain.ghost_house import GhostHouse, GhostHouseSnapshot
from bitsweep.domain.levels import RELEASE_ORDER, house_idle_limit_ticks, level_spec, mode_schedule
from bitsweep.domain.maze import Maze
from bitsweep.domain.mode_controller import ModeController, ModeTimerSnapshot
from bitsweep.domain.world import World
from tests.support.contexts import tick_context
from tests.support.intents import NO_INTENT
from tests.support.mazes import ENERGIZER_ROUTE, ONE_DOT_ROW, WALL_ROW, corridor_maze

_EMPTY_ROW = "#" + " " * 26 + "#"
_ELSEWHERE = TilePos(1, 1)
_TICK_LIMIT = 2000
_OTHER_GHOSTS = (GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY)


# --- player and actors ------------------------------------------------------------------------


def test_movement_below_a_whole_pixel_is_carried_over_to_the_next_tick() -> None:
    player = Player(PLAYER_START, Direction.LEFT)
    ctx = tick_context(corridor_maze(_EMPTY_ROW))
    per_tick = level_spec(1).player_speed_pct / 100 * BASE_SPEED_PX_PER_TICK
    ticks = 10
    for _ in range(ticks):
        player.tick(ctx)
    moved = PLAYER_START.x - player.position.x
    assert 0 < player.subpixel < 1
    assert moved + player.subpixel == pytest.approx(ticks * per_tick)
    player.reset(PLAYER_START, Direction.LEFT)
    assert player.subpixel == 0


def test_a_buffered_turn_waits_until_the_maze_allows_it_and_a_reset_clears_it() -> None:
    player = Player(PLAYER_START, Direction.LEFT)
    assert player.desired_direction is Direction.LEFT
    player.set_desired(Direction.UP)
    player.tick(tick_context(corridor_maze(_EMPTY_ROW)))  # a wall above: no way up yet
    assert (player.desired_direction, player.direction) == (Direction.UP, Direction.LEFT)
    player.reset(PLAYER_START, Direction.LEFT)
    assert player.desired_direction is Direction.LEFT


def test_the_eating_pause_counts_down_the_ticks_left_without_moving() -> None:
    player = Player(PLAYER_START, Direction.LEFT)
    assert player.eating_pause_ticks == 0
    player.start_eating_pause(3)
    player.tick(tick_context(corridor_maze(_EMPTY_ROW)))
    assert (player.eating_pause_ticks, player.position) == (2, PLAYER_START)
    player.reset(PLAYER_START, Direction.LEFT)
    assert player.eating_pause_ticks == 0


# --- ghosts -----------------------------------------------------------------------------------


def test_a_ghost_plans_from_its_tile_once_and_again_after_a_restart() -> None:
    ghost = create_ghosts()[GhostId.CHASER]  # roaming from the house exit, facing left
    assert (ghost.turn_direction, ghost.needs_plan) == (Direction.LEFT, True)
    ctx = tick_context(Maze.classic())
    start = ghost.position
    for _ in range(10):
        ghost.tick(ctx)
        if ghost.position != start:
            break
    assert (ghost.position != start, ghost.needs_plan) == (True, False)
    ghost.restart_navigation(Direction.RIGHT)
    assert (ghost.turn_direction, ghost.needs_plan) == (Direction.RIGHT, True)


def test_a_ghost_in_the_house_remembers_a_mode_change_until_it_leaves() -> None:
    ghost = create_ghosts()[GhostId.FLANKER]
    remembered = [ghost.state.remembers_mode_change]
    ghost.on_mode_change()
    remembered.append(ghost.state.remembers_mode_change)
    ghost.release()
    remembered.append(ghost.state.remembers_mode_change)
    assert remembered == [False, True, True]
    assert isinstance(ghost.state, LeavingHouse)


def test_a_ghost_outside_the_house_reverses_instead_of_remembering() -> None:
    ghost = create_ghosts()[GhostId.CHASER]
    ghost.on_mode_change()
    assert (ghost.state.remembers_mode_change, ghost.reversal_pending) == (False, True)


@pytest.mark.parametrize("ghost_id", _OTHER_GHOSTS)
def test_only_the_chaser_has_elroy_to_suspend(ghost_id: GhostId) -> None:
    ghost = create_ghosts()[ghost_id]
    ghost.suspend_elroy()
    assert not ghost.elroy_suspended


def test_the_chaser_shows_elroy_suspended_until_it_resumes() -> None:
    chaser = create_ghosts()[GhostId.CHASER]
    states = [chaser.elroy_suspended]
    chaser.suspend_elroy()
    states.append(chaser.elroy_suspended)
    chaser.resume_elroy()
    states.append(chaser.elroy_suspended)
    assert states == [False, True, False]


# --- bonus item -------------------------------------------------------------------------------


def test_the_bonus_lists_the_pellet_counts_it_appeared_at_in_ascending_order() -> None:
    bonus = BonusItem(1)
    spawned = [bonus.spawned_at]
    first, second = BONUS_SPAWN_PELLETS
    bonus.on_pellets_eaten(second, GameRng(RNG_SEED))
    bonus.on_pellets_eaten(first, GameRng(RNG_SEED))
    spawned.append(bonus.spawned_at)
    bonus.reset(2)
    spawned.append(bonus.spawned_at)
    assert spawned == [(), (first, second), ()]


def test_the_points_of_a_picked_up_bonus_stay_shown_for_a_countdown() -> None:
    bonus = BonusItem(1)
    assert bonus.points_display_ticks == 0
    bonus.on_pellets_eaten(BONUS_SPAWN_PELLETS[0], GameRng(RNG_SEED))
    bonus.tick(BONUS_TILE)
    shown = [bonus.points_display_ticks]
    bonus.tick(_ELSEWHERE)
    shown.append(bonus.points_display_ticks)
    bonus.remove()
    shown.append(bonus.points_display_ticks)
    assert shown == [BONUS_POINTS_DISPLAY_TICKS, BONUS_POINTS_DISPLAY_TICKS - 1, 0]


# --- maze -------------------------------------------------------------------------------------


def test_the_maze_gives_back_its_layout_and_the_screen_row_it_starts_on() -> None:
    rows = (WALL_ROW, ONE_DOT_ROW, WALL_ROW)
    maze = Maze.from_rows(rows, row_offset=25)
    assert maze.row_offset == 25
    assert tuple("".join(tile.value for tile in row) for row in maze.rows) == rows
    assert maze.rows[1][12] is maze.tile_type(TilePos(12, 26))
    assert Maze.classic().row_offset == MAZE_ROW_OFFSET


# --- scatter/chase timer and ghost house ------------------------------------------------------


def test_the_mode_timer_snapshot_shows_the_progress_through_the_schedule() -> None:
    modes = ModeController(1)
    schedule = mode_schedule(1)
    assert modes.snapshot() == ModeTimerSnapshot(schedule, 0, 0, False)
    modes.tick()
    modes.pause()
    modes.tick()  # a paused tick does not count
    assert modes.snapshot() == ModeTimerSnapshot(schedule, 0, 1, True)
    modes.resume()
    first_phase = schedule[0].duration_ticks
    assert first_phase is not None
    for _ in range(first_phase - 1):
        modes.tick()
    assert modes.snapshot() == ModeTimerSnapshot(schedule, 1, 0, False)
    assert modes.mode is schedule[1].mode


def test_the_house_snapshot_starts_with_every_ghost_waiting_and_counters_at_zero() -> None:
    assert GhostHouse(1).snapshot() == GhostHouseSnapshot(
        level=1,
        idle_limit_ticks=house_idle_limit_ticks(1),
        waiting=RELEASE_ORDER,
        personal_counters=tuple((ghost, 0) for ghost in RELEASE_ORDER),
        global_counter=None,
        idle_ticks=0,
    )


def test_the_house_snapshot_matches_the_house_and_keeps_its_values() -> None:
    house = GhostHouse(1)
    house.tick()
    house.on_pellet_eaten()
    house.tick()
    snapshot = house.snapshot()
    assert snapshot.waiting == house.waiting
    assert dict(snapshot.personal_counters) == dict(house.personal_counters)
    assert tuple(ghost for ghost, _ in snapshot.personal_counters) == RELEASE_ORDER
    assert (snapshot.global_counter, snapshot.idle_ticks) == (house.global_counter, 1)
    house.on_life_lost()
    assert (house.snapshot().global_counter, snapshot.global_counter) == (0, None)
    house.restart_level(5)
    later = house.snapshot()
    assert (later.level, later.idle_limit_ticks) == (5, house_idle_limit_ticks(5))


# --- world ------------------------------------------------------------------------------------


def test_the_world_shows_its_mode_timer_ghost_house_and_rng() -> None:
    rng = GameRng(7)
    world = World(Maze.classic(), rng=rng)
    assert world.rng_snapshot() == GameRng(7).snapshot()
    assert world.mode_timer_snapshot() == ModeController(1).snapshot()
    assert world.ghost_house_snapshot() == GhostHouse(1).snapshot()
    for _ in range(3):
        world.step(NO_INTENT)
    modes = world.mode_timer_snapshot()
    assert (modes.phase_index, modes.elapsed_ticks, modes.paused) == (0, 3, False)
    waiting = tuple(ghost for ghost in RELEASE_ORDER if world.ghosts[ghost].is_waiting)
    assert world.ghost_house_snapshot().waiting == waiting
    rng.randrange(4)  # the world draws from the generator it was given
    assert world.rng_snapshot() == rng.snapshot() != GameRng(7).snapshot()


def _eat_first_energizer(world: World) -> None:
    for direction, tile in ENERGIZER_ROUTE:
        for _ in range(_TICK_LIMIT):
            if world.player.tile == tile:
                break
            events = world.step(Intent(direction=direction))
            if any(isinstance(event, EnergizerEaten) for event in events):
                return
    raise AssertionError("the route missed the energizer")


def test_the_ghost_combo_counts_the_ghosts_eaten_since_the_energizer() -> None:
    world = World(Maze.classic())
    assert world.ghosts_eaten_since_energizer == 0
    _eat_first_energizer(world)
    assert world.ghosts_eaten_since_energizer == 0
    for _ in range(world.level.fright_ticks):
        world.step(NO_INTENT)
        if world.eaten_ghosts:
            break
    assert world.eaten_ghosts
    assert world.ghosts_eaten_since_energizer == len(world.eaten_ghosts)
