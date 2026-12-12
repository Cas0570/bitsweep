from collections.abc import Callable

from pacman.config.constants import (
    CHASER_SCATTER_TARGET,
    DOT_POINTS,
    ENERGIZER_PAUSE_TICKS,
    ENERGIZER_POINTS,
    EXTRA_LIFE_SCORE,
    FRIGHT_FLASH_TICKS_PER_FLASH,
    GHOST_POINTS,
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SLOT_LEFT,
    HOUSE_SLOT_RIGHT,
    PLAYER_START,
    SCREEN_WIDTH,
    STARTING_LIVES,
    TICKS_PER_SECOND,
    TILE_SIZE,
    TUNNEL_HIDDEN_TILES,
    TUNNEL_ROW,
)
from pacman.core.direction import TIE_BREAK_ORDER, Direction
from pacman.core.geometry import TilePos
from pacman.core.intent import Intent
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.states import (
    EnteringHouse,
    Eyes,
    Frightened,
    LeavingHouse,
    Roaming,
)
from pacman.domain.enums import GhostId, GhostMode, PelletKind
from pacman.domain.events import (
    DomainEvent,
    EnergizerEaten,
    ExtraLifeAwarded,
    FrightEnded,
    FrightFlashing,
    FrightStarted,
    GhostEaten,
    ModeChanged,
    PelletEaten,
    PlayerDied,
)
from pacman.domain.levels import RELEASE_ORDER, house_dot_limit
from pacman.domain.maze import Maze
from pacman.domain.scoring import ScoreKeeper
from pacman.domain.world import World
from tests.support.intents import NO_INTENT

# The player starts on tile (13, 26) facing left.
_ROW_ABOVE = "#" * 28
_DOT_ROW = "#" + "." * 12 + "  " + "." * 12 + "#"
_ENERGIZER_ROW = "#" + "." * 11 + "o" + "  " + "." * 12 + "#"
_WRAP_OFFSET_COLS = TUNNEL_HIDDEN_TILES
_WRAP_COLS = SCREEN_WIDTH // TILE_SIZE + 2 * TUNNEL_HIDDEN_TILES
_TICK_LIMIT = 20_000
_TUNNEL_CROSSING_TICKS = 40  # about 40 px at 80 % speed: through the wrap


def _world(row: str) -> World:
    return World(Maze.from_rows((_ROW_ABOVE, row, _ROW_ABOVE), row_offset=25))


def _step_until_event(world: World, intent: Intent = NO_INTENT) -> list[DomainEvent]:
    for _ in range(20):
        events = world.step(intent)
        if events:
            return events
    raise AssertionError("no event within 20 ticks")


def test_step_eats_a_dot_and_emits_pellet_eaten() -> None:
    world = _world(_DOT_ROW)
    remaining = world.pellets.remaining

    events = _step_until_event(world)

    assert events == [PelletEaten(PelletKind.DOT, DOT_POINTS, world.player.position)]
    assert world.player.tile == TilePos(12, 26)
    assert world.score == DOT_POINTS
    assert world.pellets.remaining == remaining - 1


def test_dot_starts_a_one_tick_eating_pause() -> None:
    # The player skips movement for 1 tick after a dot.
    world = _world(_DOT_ROW)
    _step_until_event(world)
    eaten_at = world.player.position

    world.step(NO_INTENT)
    paused_at = world.player.position
    world.step(NO_INTENT)

    assert (paused_at, world.player.position.x < eaten_at.x) == (eaten_at, True)


def test_energizer_scores_fifty_and_pauses_three_ticks() -> None:
    world = _world(_ENERGIZER_ROW)

    events = _step_until_event(world)
    eaten_at = world.player.position
    paused = []
    for _ in range(ENERGIZER_PAUSE_TICKS):
        world.step(NO_INTENT)
        paused.append(world.player.position)
    world.step(NO_INTENT)

    assert events == [
        PelletEaten(PelletKind.ENERGIZER, ENERGIZER_POINTS, eaten_at),
        EnergizerEaten(eaten_at),
        FrightStarted(duration_ticks=6 * TICKS_PER_SECOND),
    ]
    assert world.score == ENERGIZER_POINTS
    assert paused == [eaten_at] * ENERGIZER_PAUSE_TICKS
    assert world.player.position != eaten_at


def test_ghosts_keep_moving_during_the_eating_pause() -> None:
    # Only the player skips movement after eating.
    world = World(Maze.classic())
    _step_until_event(world)
    eaten_at = world.player.position
    before = [ghost.position for ghost in world.ghosts.values()]

    world.step(NO_INTENT)

    after = [ghost.position for ghost in world.ghosts.values()]
    assert world.player.position == eaten_at
    assert any(a != b for a, b in zip(after, before, strict=True))


def test_score_keeps_running_over_several_pellets() -> None:
    world = _world(_DOT_ROW)

    _step_until_event(world)
    _step_until_event(world)

    assert world.score == 2 * DOT_POINTS


def test_intent_direction_steers_the_player() -> None:
    # Reversing is allowed at any time.
    world = _world(_DOT_ROW)

    world.step(Intent(direction=Direction.RIGHT))

    assert world.player.direction is Direction.RIGHT
    assert world.player.position.x > PLAYER_START.x


def test_empty_start_tiles_emit_no_events() -> None:
    # The player starts between two pellet-free tiles.
    world = World(Maze.classic())

    assert world.step(NO_INTENT) == []


def _first_step(world: World, is_goal: Callable[[TilePos], bool]) -> Direction:
    """Return the first step of a breadth-first path to the nearest goal tile."""
    start = world.player.tile
    first_steps: dict[TilePos, Direction | None] = {start: None}
    frontier = [start]
    while frontier:
        next_frontier = []
        for tile in frontier:
            step = first_steps[tile]
            if step is not None and is_goal(tile):
                return step
            for direction in TIE_BREAK_ORDER:
                neighbor = tile.step(direction)
                if neighbor.row == TUNNEL_ROW:
                    col = (neighbor.col + _WRAP_OFFSET_COLS) % _WRAP_COLS - _WRAP_OFFSET_COLS
                    neighbor = TilePos(col, neighbor.row)
                if neighbor not in first_steps and world.maze.is_passable_for_player(neighbor):
                    first_steps[neighbor] = step or direction
                    next_frontier.append(neighbor)
        frontier = next_frontier
    raise AssertionError("no reachable goal")


def test_player_can_clear_every_pellet_of_the_classic_maze() -> None:
    # Steering reaches and eats every pellet once.
    world = World(Maze.classic())
    eaten = 0
    ghost_points = 0
    for _ in range(_TICK_LIMIT):
        if world.pellets.is_cleared:
            break
        direction = _first_step(world, world.pellets.has_pellet)
        events = world.step(Intent(direction=direction))
        eaten += sum(isinstance(event, PelletEaten) for event in events)
        ghost_points += sum(event.points for event in events if isinstance(event, GhostEaten))

    assert world.pellets.is_cleared
    # The maze holds 240 dots and 4 energizers.
    assert eaten == 240 + 4
    pellet_points = 240 * DOT_POINTS + 4 * ENERGIZER_POINTS
    assert world.score == pellet_points + ghost_points


def test_player_can_be_steered_through_the_tunnel() -> None:
    # Leaving on the left re-enters on the right.
    world = World(Maze.classic())
    tunnel_mouth = TilePos(1, TUNNEL_ROW)
    for _ in range(_TICK_LIMIT):
        if world.player.tile == tunnel_mouth:
            break
        world.step(Intent(direction=_first_step(world, tunnel_mouth.__eq__)))

    xs = []
    for _ in range(_TUNNEL_CROSSING_TICKS):
        world.step(Intent(direction=Direction.LEFT))
        xs.append(world.player.position.x)

    assert world.player.tile.row == TUNNEL_ROW
    assert min(xs) < 0
    assert xs[-1] > SCREEN_WIDTH - TILE_SIZE


# Ghosts roam the world under the mode controller.
_SCATTER_TICKS_L1 = 7 * 60  # first scatter phase on level 1
_IDLE_RELEASE_TICKS_L1 = 4 * TICKS_PER_SECOND  # idle-release timer on levels 1-4


def test_world_starts_the_ghosts_at_their_start_poses_in_personality_order() -> None:
    # Ghosts move in personality order: chaser, ambusher, flanker, shy.
    world = World(Maze.classic())

    poses = [(ghost.position, ghost.direction) for ghost in world.ghosts.values()]

    assert list(world.ghosts) == [GhostId.CHASER, GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY]
    assert poses == [
        (HOUSE_EXIT, Direction.LEFT),
        (HOUSE_SLOT_CENTER, Direction.DOWN),
        (HOUSE_SLOT_LEFT, Direction.UP),
        (HOUSE_SLOT_RIGHT, Direction.UP),
    ]
    assert [ghost.is_waiting for ghost in world.ghosts.values()] == [False, True, True, True]
    assert world.mode is GhostMode.SCATTER


def test_ghosts_move_every_tick_of_play() -> None:
    # The roaming chaser leaves the exit point, waiting ghosts bounce.
    world = World(Maze.classic())
    start = [ghost.position for ghost in world.ghosts.values()]

    for _ in range(TILE_SIZE * 4):
        world.step(NO_INTENT)

    assert all(g.position != s for g, s in zip(world.ghosts.values(), start, strict=True))


def _waiting_ids(world: World) -> list[GhostId]:
    return [ghost_id for ghost_id, ghost in world.ghosts.items() if ghost.is_waiting]


def test_house_releases_ambusher_at_once_and_the_rest_by_the_idle_timer() -> None:
    # The ambusher's level-1 dot limit is 0; with no pellet eaten
    # for 4 s the most-preferred waiting ghost is released.
    world = World(Maze.classic())
    world.step(NO_INTENT)
    assert _waiting_ids(world) == [GhostId.FLANKER, GhostId.SHY]

    since_pellet = 0
    for _ in range(_TICK_LIMIT):
        events = world.step(NO_INTENT)
        since_pellet = 0 if any(isinstance(e, PelletEaten) for e in events) else since_pellet + 1
        if not world.ghosts[GhostId.FLANKER].is_waiting:
            break

    assert since_pellet == _IDLE_RELEASE_TICKS_L1
    assert _waiting_ids(world) == [GhostId.SHY]


def test_steady_eating_releases_flanker_and_shy_by_their_personal_counters() -> None:
    # On level 1 the flanker leaves on its 30th pellet; the shy
    # ghost's counter only starts then, so it leaves 60 pellets later (90 in all).
    world = World(Maze.classic())
    eaten = 0
    released_at: dict[GhostId, int] = {}
    for _ in range(_TICK_LIMIT):
        if len(released_at) == len(RELEASE_ORDER):
            break
        events = world.step(Intent(direction=_first_step(world, world.pellets.has_pellet)))
        eaten += sum(isinstance(event, PelletEaten) for event in events)
        for ghost_id in RELEASE_ORDER:
            if ghost_id not in released_at and not world.ghosts[ghost_id].is_waiting:
                released_at[ghost_id] = eaten

    flanker_limit = house_dot_limit(GhostId.FLANKER, 1)
    assert released_at == {
        GhostId.AMBUSHER: 0,
        GhostId.FLANKER: flanker_limit,
        GhostId.SHY: flanker_limit + house_dot_limit(GhostId.SHY, 1),
    }


def test_released_ghost_leaves_the_house_and_roams() -> None:
    # The ambusher is released first and exits facing LEFT.
    world = World(Maze.classic())
    ambusher = world.ghosts[GhostId.AMBUSHER]
    for _ in range(_TICK_LIMIT):
        if ambusher.position == HOUSE_EXIT:
            break
        world.step(NO_INTENT)

    assert (ambusher.position, ambusher.direction) == (HOUSE_EXIT, Direction.LEFT)
    assert isinstance(ambusher.state, Roaming)


def test_scatter_targets_are_the_corner_tiles() -> None:
    world = World(Maze.classic())

    assert dict(world.ghost_targets()) == {
        GhostId.CHASER: TilePos(25, 0),
        GhostId.AMBUSHER: TilePos(2, 0),
        GhostId.FLANKER: TilePos(27, 35),
        GhostId.SHY: TilePos(0, 35),
    }


def test_mode_change_is_emitted_and_reverses_every_ghost() -> None:
    # The first scatter ends after 7 s with a forced reversal.
    world = World(Maze.classic())
    for _ in range(_SCATTER_TICKS_L1 - 1):
        assert not any(isinstance(event, ModeChanged) for event in world.step(NO_INTENT))
    before = {ghost_id: ghost.direction for ghost_id, ghost in world.ghosts.items()}

    events = world.step(NO_INTENT)

    assert ModeChanged(GhostMode.CHASE) in events
    assert world.mode is GhostMode.CHASE
    outside = {GhostId.CHASER, GhostId.AMBUSHER, GhostId.FLANKER}
    assert _waiting_ids(world) == [GhostId.SHY]
    for ghost_id in outside:
        ghost = world.ghosts[ghost_id]
        assert ghost.reversal_pending or ghost.direction is before[ghost_id].opposite


def test_ghost_inside_during_a_mode_change_exits_facing_right() -> None:
    # The shy ghost waits through the 7 s mode change, which it remembers instead of
    # reversing.
    world = World(Maze.classic())
    shy = world.ghosts[GhostId.SHY]
    for _ in range(_TICK_LIMIT):
        if not shy.is_waiting and shy.position == HOUSE_EXIT:
            break
        world.step(NO_INTENT)

    assert (shy.position, shy.direction) == (HOUSE_EXIT, Direction.RIGHT)


def test_chase_targets_follow_the_player() -> None:
    # The chaser targets the player's tile in chase mode.
    world = World(Maze.classic())
    for _ in range(_SCATTER_TICKS_L1):
        world.step(NO_INTENT)

    assert world.ghost_targets()[GhostId.CHASER] == world.player.tile


# ------------------------------------------------------------------ fright

_FRIGHT_TICKS_L1 = 6 * TICKS_PER_SECOND  # 6 s on level 1
_FLASH_TICKS_L1 = 5 * FRIGHT_FLASH_TICKS_PER_FLASH  # 5 flashes on level 1
_NO_FRIGHT_LEVEL = 17  # level 17 has no fright
# From the start tile to the bottom-left energizer at (1, 26) of the classic maze.
_ENERGIZER_ROUTE = (
    (Direction.LEFT, TilePos(6, 26)),
    (Direction.DOWN, TilePos(6, 29)),
    (Direction.LEFT, TilePos(3, 29)),
    (Direction.UP, TilePos(3, 26)),
    (Direction.LEFT, TilePos(1, 26)),
)
_TWO_ENERGIZER_ROW = "#" + " " * 6 + "o" + " " * 5 + "o" + "  " + " " * 12 + "#"


def _eat_first_energizer(
    world: World,
) -> tuple[int, list[DomainEvent], dict[GhostId, Direction]]:
    """Steer to an energizer; return that tick, its events and the ghost directions before it."""
    ticks = 0
    for direction, tile in _ENERGIZER_ROUTE:
        while world.player.tile != tile:
            before = {ghost_id: ghost.direction for ghost_id, ghost in world.ghosts.items()}
            events = world.step(Intent(direction=direction))
            ticks += 1
            if any(isinstance(event, EnergizerEaten) for event in events):
                return ticks, events, before
            assert ticks < _TICK_LIMIT
    raise AssertionError("the route missed the energizer")


def _run(world: World, ticks: int) -> dict[int, list[DomainEvent]]:
    """Step ``ticks`` times and return the non-empty event lists by 1-based tick."""
    return {tick: events for tick in range(1, ticks + 1) if (events := world.step(NO_INTENT))}


def test_energizer_frightens_every_ghost_and_reverses_those_outside() -> None:
    # Ghosts in the house become frightened too but do not reverse.
    world = World(Maze.classic())

    _, events, before = _eat_first_energizer(world)

    assert FrightStarted(duration_ticks=_FRIGHT_TICKS_L1) in events
    assert world.fright.is_active
    assert all(ghost.is_frightened for ghost in world.ghosts.values())
    assert _waiting_ids(world) == [GhostId.FLANKER, GhostId.SHY]
    for ghost_id in (GhostId.CHASER, GhostId.AMBUSHER):
        ghost = world.ghosts[ghost_id]
        assert isinstance(ghost.state, Frightened)
        assert ghost.reversal_pending or ghost.direction is before[ghost_id].opposite


def test_fright_pauses_the_mode_timer_then_flashes_and_ends() -> None:
    # The scatter/chase timer is paused while a fright runs and resumes when it ends.
    world = World(Maze.classic())
    eaten_at, _, _ = _eat_first_energizer(world)

    events = _run(world, _SCATTER_TICKS_L1 + _FRIGHT_TICKS_L1 - eaten_at)

    flashing_at = _FRIGHT_TICKS_L1 - _FLASH_TICKS_L1
    fright_events = {
        tick: event
        for tick, tick_events in events.items()
        for event in tick_events
        if isinstance(event, FrightFlashing | FrightEnded | ModeChanged)
    }
    assert fright_events == {
        flashing_at: FrightFlashing(),
        _FRIGHT_TICKS_L1: FrightEnded(),
        _SCATTER_TICKS_L1 + _FRIGHT_TICKS_L1 - eaten_at: ModeChanged(GhostMode.CHASE),
    }


def test_ghosts_return_to_scatter_chase_when_the_fright_ends() -> None:
    # Survivors resume the current mode without reversing.
    world = World(Maze.classic())
    _eat_first_energizer(world)
    _run(world, _FRIGHT_TICKS_L1 - 1)
    active_before = world.fright.is_active
    # The waiting player may have eaten some ghosts; the rest survive.
    survivors = [
        ghost_id for ghost_id, ghost in world.ghosts.items() if isinstance(ghost.state, Frightened)
    ]

    events = world.step(NO_INTENT)

    assert FrightEnded() in events
    assert (active_before, world.fright.is_active) == (True, False)
    assert not any(ghost.is_frightened for ghost in world.ghosts.values())
    assert not any(ghost.reversal_pending for ghost in world.ghosts.values())
    assert survivors
    assert all(isinstance(world.ghosts[ghost_id].state, Roaming) for ghost_id in survivors)


def test_second_energizer_restarts_the_fright() -> None:
    # Starts or restarts with the full duration.
    world = _world(_TWO_ENERGIZER_ROW)

    events = _run(world, 200)
    started = [
        tick
        for tick, tick_events in events.items()
        if FrightStarted(duration_ticks=_FRIGHT_TICKS_L1) in tick_events
    ]
    assert len(started) == 2
    assert not any(FrightEnded() in tick_events for tick_events in events.values())
    more = _run(world, _FRIGHT_TICKS_L1)
    ended = [tick for tick, tick_events in more.items() if FrightEnded() in tick_events]
    assert ended == [started[1] + _FRIGHT_TICKS_L1 - 200]


def test_energizer_on_a_level_without_fright_only_reverses() -> None:
    # On levels with no fright, ghosts only reverse.
    world = World(Maze.classic(), level=_NO_FRIGHT_LEVEL)

    _, events, before = _eat_first_energizer(world)

    assert not any(isinstance(event, FrightStarted) for event in events)
    assert not world.fright.is_active
    assert not any(ghost.is_frightened for ghost in world.ghosts.values())
    chaser = world.ghosts[GhostId.CHASER]
    assert chaser.reversal_pending or chaser.direction is before[GhostId.CHASER].opposite


def test_the_player_runs_at_fright_speed_during_a_fright() -> None:
    # Level 1 fright player speed 90 % instead of 80 %.
    def distance_after_eating(row: str) -> int:
        world = _world(row)
        _step_until_event(world)
        _run(world, 10)
        start = world.player.position.x
        _run(world, 50)
        return start - world.player.position.x

    open_row = "#" + " " * 26 + "#"
    energizer_row = open_row[:12] + "o" + open_row[13:]
    dot_row = open_row[:12] + "." + open_row[13:]

    # 50 ticks: 50 x 1.2626 x 0.9 = 56.8 px versus 50 x 1.2626 x 0.8 = 50.5 px.
    assert (distance_after_eating(energizer_row), distance_after_eating(dot_row)) in {
        (fright, normal) for fright in (56, 57) for normal in (50, 51)
    }


def _ghost_trail(rng: GameRng) -> list[tuple[int, int]]:
    world = World(Maze.classic(), rng=rng)
    _eat_first_energizer(world)
    trail: list[tuple[int, int]] = []
    for _ in range(_FRIGHT_TICKS_L1):
        world.step(NO_INTENT)
        trail.extend((ghost.position.x, ghost.position.y) for ghost in world.ghosts.values())
    return trail


def test_frightened_ghosts_wander_reproducibly_with_the_seeded_rng() -> None:
    # Same seed and inputs give the same play.
    assert _ghost_trail(GameRng(5)) == _ghost_trail(GameRng(5))
    assert _ghost_trail(GameRng(5)) != _ghost_trail(GameRng(6))


def test_world_reseeds_the_rng_at_the_start_of_the_level() -> None:
    # The RNG is re-seeded at the start of every level.
    used = GameRng(5)
    for _ in range(10):
        used.randrange(4)

    assert _ghost_trail(used) == _ghost_trail(GameRng(5))


# -------------------------------------------------------------- eaten ghosts

_RETURN_TICK_LIMIT = 1000


def test_eaten_ghosts_revive_and_the_house_lets_them_out_at_once() -> None:
    # Eyes revive in the house; the chaser leaves at once and the
    # ambusher's personal counter already reached its limit, so it leaves at
    # once too. Revived ghosts are not frightened, even while the fright runs.
    world = World(Maze.classic())
    _eat_first_energizer(world)
    eaten = (GhostId.CHASER, GhostId.AMBUSHER)
    for ghost_id in eaten:
        world.ghosts[ghost_id].eat()
    returning = (Eyes, EnteringHouse)
    revived_during_fright: set[GhostId] = set()
    for _ in range(_RETURN_TICK_LIMIT):
        before = {
            ghost_id: isinstance(world.ghosts[ghost_id].state, returning) for ghost_id in eaten
        }
        world.step(NO_INTENT)
        for ghost_id in eaten:
            ghost = world.ghosts[ghost_id]
            if before[ghost_id] and not isinstance(ghost.state, returning):
                assert isinstance(ghost.state, LeavingHouse)
                assert not ghost.is_frightened
                if world.fright.is_active:
                    revived_during_fright.add(ghost_id)
            assert not ghost.is_waiting
        if all(isinstance(world.ghosts[ghost_id].state, Roaming) for ghost_id in eaten):
            break

    assert all(isinstance(world.ghosts[ghost_id].state, Roaming) for ghost_id in eaten)
    assert revived_during_fright == set(eaten)


# ----------------------------------------------------------------------- Elroy


def _dot_world(level: int) -> World:
    return World(Maze.from_rows((_ROW_ABOVE, _DOT_ROW, _ROW_ABOVE), row_offset=25), level)


def test_chaser_in_elroy_chases_during_scatter_in_the_world() -> None:
    # 24 dots remain; at most 30 is Elroy 1 on level 2.
    world = _dot_world(2)
    assert world.mode is GhostMode.SCATTER
    assert world.ghost_targets()[GhostId.CHASER] == world.player.tile


def test_suspended_elroy_resumes_when_the_shy_ghost_starts_leaving() -> None:
    # On level 2 the ambusher and flanker leave at once,
    # the shy ghost later (personal limit 50, or the idle timer).
    world = _dot_world(2)
    world.suspend_elroy()
    world.step(NO_INTENT)
    assert world.ghosts[GhostId.SHY].is_waiting
    assert not world.ghosts[GhostId.FLANKER].is_waiting
    assert world.ghost_targets()[GhostId.CHASER] == CHASER_SCATTER_TARGET

    for _ in range(_TICK_LIMIT):
        world.step(NO_INTENT)
        if not world.ghosts[GhostId.SHY].is_waiting:
            break

    assert isinstance(world.ghosts[GhostId.SHY].state, LeavingHouse)
    assert world.mode is GhostMode.SCATTER
    assert world.ghost_targets()[GhostId.CHASER] == world.player.tile


# ----------------------------------------------------------------- collisions


def test_a_roaming_ghost_catches_the_idle_player() -> None:
    # Collisions are resolved after every actor has moved.
    world = World(Maze.classic())

    died: list[DomainEvent] = []
    for _ in range(_TICK_LIMIT):
        died = [event for event in world.step(NO_INTENT) if isinstance(event, PlayerDied)]
        if died:
            break

    assert died == [PlayerDied(world.player.position)]
    assert any(
        ghost.tile == world.player.tile and ghost.state.is_lethal for ghost in world.ghosts.values()
    )


def test_the_player_eats_a_frightened_ghost_that_reaches_him() -> None:
    # The eaten ghost turns into eyes where it was.
    world = World(Maze.classic())
    _eat_first_energizer(world)

    eaten: list[GhostEaten] = []
    for _ in range(_FRIGHT_TICKS_L1):
        eaten = [event for event in world.step(NO_INTENT) if isinstance(event, GhostEaten)]
        if eaten:
            break

    assert eaten
    assert eaten[0].points == GHOST_POINTS[0]
    assert isinstance(world.ghosts[eaten[0].ghost].state, Eyes)


# -------------------------------------------------------------------- scoring


def test_eaten_ghost_points_are_added_to_the_score() -> None:
    # Ghost points count towards the score.
    world = World(Maze.classic())
    _eat_first_energizer(world)
    before = world.score

    eaten: list[GhostEaten] = []
    for _ in range(_FRIGHT_TICKS_L1):
        events = world.step(NO_INTENT)
        eaten = [event for event in events if isinstance(event, GhostEaten)]
        if eaten:
            break

    assert world.score == before + sum(event.points for event in eaten)


def test_the_world_reports_the_extra_life_once() -> None:
    # The score is carried in an injected ScoreKeeper.
    scores = ScoreKeeper()
    scores.award([PelletEaten(PelletKind.DOT, EXTRA_LIFE_SCORE - DOT_POINTS, PLAYER_START)])
    maze = Maze.from_rows((_ROW_ABOVE, _DOT_ROW, _ROW_ABOVE), row_offset=25)
    world = World(maze, scores=scores)

    awarded: list[DomainEvent] = []
    for _ in range(_TICK_LIMIT):
        awarded += [e for e in world.step(NO_INTENT) if isinstance(e, ExtraLifeAwarded)]
        if world.score >= EXTRA_LIFE_SCORE + 3 * DOT_POINTS:
            break

    assert world.scores is scores
    assert awarded == [ExtraLifeAwarded(lives=STARTING_LIVES + 1)]
