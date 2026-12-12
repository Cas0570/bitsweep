import pytest

from pacman.config.constants import (
    BONUS_SPAWN_PELLETS,
    DEATH_ANIMATION_TICKS,
    DEATH_FREEZE_TICKS,
    DOT_POINTS,
    GAME_OVER_TICKS,
    GHOST_EATEN_FREEZE_TICKS,
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SLOT_LEFT,
    HOUSE_SLOT_RIGHT,
    LEVEL_CLEAR_FREEZE_TICKS,
    MAZE_FLASH_TICKS,
    PLAYER_START,
    READY_NEW_GAME_TICKS,
    READY_TICKS,
    STARTING_LIVES,
)
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.intent import Intent
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.chaser import ChaserGhost
from pacman.domain.enums import GamePhaseKind, GhostId, GhostMode
from pacman.domain.events import DomainEvent, GameOver, LevelCleared
from pacman.domain.game_flow import GameFlow
from pacman.domain.game_phases import (
    Dying,
    GamePhase,
    GhostEatenFreeze,
    LevelClear,
    Playing,
    Ready,
)
from pacman.domain.game_phases import (
    GameOver as GameOverPhase,
)
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze
from pacman.domain.scoring import ScoreKeeper
from tests.support.intents import NO_INTENT

_TICK_LIMIT = 20_000
_SEED = 5
# One dot left of the player's start tile (13, 26).
_WALLS = "#" * 28
_ONE_DOT_ROW = "#" + " " * 11 + "." + "  " + " " * 12 + "#"
# From the start tile to the bottom-left energizer at (1, 26) of the classic maze.
_ENERGIZER_ROUTE = (
    (Direction.LEFT, TilePos(6, 26)),
    (Direction.DOWN, TilePos(6, 29)),
    (Direction.LEFT, TilePos(3, 29)),
    (Direction.UP, TilePos(3, 26)),
    (Direction.LEFT, TilePos(1, 26)),
)
_GHOST_STARTS = {
    GhostId.CHASER: HOUSE_EXIT,
    GhostId.AMBUSHER: HOUSE_SLOT_CENTER,
    GhostId.FLANKER: HOUSE_SLOT_LEFT,
    GhostId.SHY: HOUSE_SLOT_RIGHT,
}


def _kind(flow: GameFlow) -> GamePhaseKind:
    return flow.phase.kind


def _ticks_in(flow: GameFlow, kind: GamePhaseKind, intent: Intent = NO_INTENT) -> int:
    """Tick while ``kind`` is active and return how many ticks it lasted."""
    ticks = 0
    while _kind(flow) is kind:
        flow.tick(intent)
        ticks += 1
        assert ticks < _TICK_LIMIT
    return ticks


def _run_until(
    flow: GameFlow, kind: GamePhaseKind, intent: Intent = NO_INTENT
) -> list[DomainEvent]:
    """Tick until ``kind`` is active and return the events seen on the way."""
    events: list[DomainEvent] = []
    for _ in range(_TICK_LIMIT):
        if _kind(flow) is kind:
            return events
        events += flow.tick(intent)
    raise AssertionError(f"no {kind.name} within {_TICK_LIMIT} ticks")


def _one_dot_flow() -> GameFlow:
    return GameFlow(Maze.from_rows((_WALLS, _ONE_DOT_ROW, _WALLS), row_offset=25))


def _ghost_poses(flow: GameFlow) -> dict[GhostId, PixelPos]:
    return {ghost_id: ghost.position for ghost_id, ghost in flow.world.ghosts.items()}


def _chaser(flow: GameFlow) -> ChaserGhost:
    chaser = flow.world.ghosts[GhostId.CHASER]
    assert isinstance(chaser, ChaserGhost)
    return chaser


# ---------------------------------------------------------------------- READY


def test_a_new_game_starts_with_the_long_ready_on_level_one() -> None:
    # READY (new game) lasts 240 ticks, then PLAYING.
    flow = GameFlow(Maze.classic())

    ready_ticks = _ticks_in(flow, GamePhaseKind.READY)

    assert ready_ticks == READY_NEW_GAME_TICKS
    assert (_kind(flow), flow.world.level_number) == (GamePhaseKind.PLAYING, 1)


def test_actors_appear_for_the_second_half_of_the_new_game_ready() -> None:
    flow = GameFlow(Maze.classic())
    first_half = (flow.phase.player_visible, flow.phase.ghosts_visible)
    for _ in range(READY_NEW_GAME_TICKS // 2):
        flow.tick(NO_INTENT)

    assert first_half == (False, False)
    assert (flow.phase.player_visible, flow.phase.ghosts_visible) == (True, True)


def test_nothing_moves_during_ready() -> None:
    # Actors stay at their start positions; input is not read.
    flow = GameFlow(Maze.classic())
    before = (flow.world.player.position, _ghost_poses(flow))

    for _ in range(READY_NEW_GAME_TICKS - 1):
        flow.tick(Intent(direction=Direction.RIGHT))

    assert (flow.world.player.position, _ghost_poses(flow)) == before


# ---------------------------------------------------------------- new life


def test_death_runs_dying_then_the_short_ready_then_playing() -> None:
    # DYING 60 + 90 ticks, READY (new life) 120 ticks.
    flow = GameFlow(Maze.classic())
    _run_until(flow, GamePhaseKind.DYING)

    dying_ticks = _ticks_in(flow, GamePhaseKind.DYING)
    ready_ticks = _ticks_in(flow, GamePhaseKind.READY)

    assert (dying_ticks, ready_ticks) == (
        DEATH_FREEZE_TICKS + DEATH_ANIMATION_TICKS,
        READY_TICKS,
    )
    assert _kind(flow) is GamePhaseKind.PLAYING
    assert flow.world.scores.lives == STARTING_LIVES - 1


def test_dying_freezes_with_ghosts_visible_then_hides_them() -> None:
    flow = GameFlow(Maze.classic())
    _run_until(flow, GamePhaseKind.DYING)
    frozen = (flow.world.player.position, _ghost_poses(flow))

    looks = []
    for _ in range(DEATH_FREEZE_TICKS + 1):
        looks.append((flow.phase.ghosts_visible, flow.phase.is_player_dying))
        flow.tick(NO_INTENT)

    assert looks[0] == (True, False)
    assert looks[DEATH_FREEZE_TICKS - 1] == (True, False)
    assert looks[DEATH_FREEZE_TICKS] == (False, True)
    assert (flow.world.player.position, _ghost_poses(flow)) == frozen


def test_a_new_life_applies_every_reset() -> None:
    # A new life keeps the eaten pellets, returns the actors to their starts, suspends
    # Elroy, switches the global house counter on, restarts the mode schedule, ends any
    # fright, removes the bonus item and re-seeds the RNG.
    rng = GameRng(_SEED)
    flow = GameFlow(Maze.classic(), rng=rng)
    _run_until(flow, GamePhaseKind.DYING)
    remaining_at_death = flow.world.pellets.remaining

    _run_until(flow, GamePhaseKind.READY)
    world = flow.world

    assert world.pellets.remaining == remaining_at_death
    assert (world.player.position, world.player.direction) == (PLAYER_START, Direction.LEFT)
    assert _ghost_poses(flow) == _GHOST_STARTS
    assert [ghost.is_waiting for ghost in world.ghosts.values()] == [False, True, True, True]
    assert _chaser(flow).elroy_suspended
    assert (world.mode, world.fright.is_active, world.bonus.is_active) == (
        GhostMode.SCATTER,
        False,
        False,
    )
    assert rng.randrange(1_000_000) == GameRng(_SEED).randrange(1_000_000)


def test_after_a_death_the_global_counter_holds_the_ambusher() -> None:
    # The ambusher (personal limit 0 on level 1) now waits for
    # 7 pellets on the global counter instead of leaving at once.
    flow = GameFlow(Maze.classic())
    _run_until(flow, GamePhaseKind.DYING)
    _run_until(flow, GamePhaseKind.PLAYING)

    flow.tick(NO_INTENT)

    assert flow.world.ghosts[GhostId.AMBUSHER].is_waiting


def _ticks_until(flow: GameFlow, kind: GamePhaseKind) -> int:
    ticks = 0
    while _kind(flow) is not kind:
        flow.tick(NO_INTENT)
        ticks += 1
        assert ticks < _TICK_LIMIT
    return ticks


def test_an_active_bonus_disappears_when_the_player_dies() -> None:
    # Removed when the player dies (estimated; not in the original arcade data).
    ticks_to_death = _ticks_until(GameFlow(Maze.classic()), GamePhaseKind.DYING)
    flow = GameFlow(Maze.classic())
    for _ in range(ticks_to_death - 1):
        flow.tick(NO_INTENT)
    spawned = flow.world.bonus.on_pellets_eaten(BONUS_SPAWN_PELLETS[0], GameRng(_SEED))

    flow.tick(NO_INTENT)

    assert spawned is not None
    assert (_kind(flow), flow.world.bonus.is_active) == (GamePhaseKind.DYING, False)


# --------------------------------------------------------------- new level


def test_an_active_bonus_disappears_when_the_level_ends() -> None:
    # Removed when the level ends.
    flow = _one_dot_flow()
    _run_until(flow, GamePhaseKind.PLAYING)
    spawned = flow.world.bonus.on_pellets_eaten(BONUS_SPAWN_PELLETS[0], GameRng(_SEED))

    _run_until(flow, GamePhaseKind.LEVEL_CLEAR)

    assert spawned is not None
    assert flow.world.bonus.is_active is False


def test_last_pellet_clears_the_level_then_level_two_starts() -> None:
    # LEVEL_CLEAR 60 + 96 ticks, then READY (new level) 120 ticks.
    flow = _one_dot_flow()

    events = _run_until(flow, GamePhaseKind.LEVEL_CLEAR)
    clear_ticks = _ticks_in(flow, GamePhaseKind.LEVEL_CLEAR)
    ready_ticks = _ticks_in(flow, GamePhaseKind.READY)

    assert events[-1] == LevelCleared(1)
    assert (clear_ticks, ready_ticks) == (LEVEL_CLEAR_FREEZE_TICKS + MAZE_FLASH_TICKS, READY_TICKS)
    assert (flow.world.level_number, flow.world.level) == (2, level_spec(2))
    assert _kind(flow) is GamePhaseKind.PLAYING


def test_level_clear_freezes_then_flashes_the_maze() -> None:
    flow = _one_dot_flow()
    _run_until(flow, GamePhaseKind.LEVEL_CLEAR)

    looks = []
    for _ in range(LEVEL_CLEAR_FREEZE_TICKS + 1):
        looks.append((flow.phase.is_maze_flashing, flow.phase.ghosts_visible))
        flow.tick(NO_INTENT)

    # The ghosts show during the freeze and hide while the maze flashes.
    assert looks == [(False, True)] * LEVEL_CLEAR_FREEZE_TICKS + [(True, False)]


def test_a_new_level_applies_every_reset() -> None:
    # A new level resets the pellets (the score stays), returns the actors to their starts,
    # ends an Elroy suspension, restarts the mode schedule, ends any fright, removes the
    # bonus item and re-seeds the RNG.
    rng = GameRng(_SEED)
    flow = GameFlow(Maze.from_rows((_WALLS, _ONE_DOT_ROW, _WALLS), row_offset=25), rng=rng)
    flow.world.suspend_elroy()

    _run_until(flow, GamePhaseKind.LEVEL_CLEAR)
    _run_until(flow, GamePhaseKind.READY)
    world = flow.world

    assert (world.pellets.remaining, world.score) == (1, DOT_POINTS)
    assert (world.player.position, world.player.direction) == (PLAYER_START, Direction.LEFT)
    assert _ghost_poses(flow) == _GHOST_STARTS
    assert not _chaser(flow).elroy_suspended
    assert (world.mode, world.fright.is_active, world.bonus.is_active) == (
        GhostMode.SCATTER,
        False,
        False,
    )
    assert rng.randrange(1_000_000) == GameRng(_SEED).randrange(1_000_000)


def test_the_level_counter_keeps_counting() -> None:
    # Levels are unbounded (no level-256 overflow, a deliberate fix of an arcade bug);
    # every level from 21 on uses the 21+ row.
    flow = _one_dot_flow()
    flow.world.start_level(255)

    _run_until(flow, GamePhaseKind.LEVEL_CLEAR)
    _run_until(flow, GamePhaseKind.READY)

    assert (flow.world.level_number, flow.world.level) == (256, level_spec(21))


# -------------------------------------------------------------- ghost eaten


def test_eating_a_ghost_freezes_everything_and_hides_the_player() -> None:
    # GHOST_EATEN lasts 60 ticks, then PLAYING resumes.
    flow = GameFlow(Maze.classic())
    _run_until(flow, GamePhaseKind.PLAYING)
    for direction, tile in _ENERGIZER_ROUTE:
        for _ in range(_TICK_LIMIT):
            if flow.world.player.tile == tile:
                break
            flow.tick(Intent(direction=direction))
    _run_until(flow, GamePhaseKind.GHOST_EATEN)
    frozen = (flow.world.player.position, _ghost_poses(flow), flow.world.fright.remaining_ticks)
    eaten = flow.phase.eaten_ghosts
    shown_in_freeze = (flow.phase.player_visible, flow.phase.ghosts_visible)

    freeze_ticks = _ticks_in(flow, GamePhaseKind.GHOST_EATEN)

    assert eaten
    assert shown_in_freeze == (False, True)
    assert (flow.phase.player_visible, flow.phase.ghosts_visible) == (True, True)
    assert freeze_ticks == GHOST_EATEN_FREEZE_TICKS
    assert _kind(flow) is GamePhaseKind.PLAYING
    assert (flow.world.player.position, _ghost_poses(flow), flow.world.fright.remaining_ticks) == (
        frozen
    )


# --------------------------------------------------------------- game over


def _last_life_flow() -> GameFlow:
    scores = ScoreKeeper()
    for _ in range(STARTING_LIVES - 1):
        scores.lose_life()
    return GameFlow(Maze.classic(), scores=scores)


def test_losing_the_last_life_ends_the_game() -> None:
    # GAME_OVER lasts 180 ticks, then the game is over.
    flow = _last_life_flow()
    _run_until(flow, GamePhaseKind.DYING)

    events = _run_until(flow, GamePhaseKind.GAME_OVER)
    shown = (flow.phase.player_visible, flow.phase.ghosts_visible)
    over_ticks = 0
    while not flow.is_over:
        flow.tick(NO_INTENT)
        over_ticks += 1

    assert events == [GameOver(flow.world.score)]
    assert flow.world.scores.lives == 0
    assert shown == (False, False)
    assert over_ticks == GAME_OVER_TICKS


def test_starting_lives_reach_the_score_keeper() -> None:
    """GameFlow passes the chosen starting lives to its ScoreKeeper."""
    assert GameFlow(Maze.classic(), starting_lives=5).world.scores.lives == 5
    shared = ScoreKeeper(high_score=100)
    flow = GameFlow(Maze.classic(), scores=shared, starting_lives=2)
    assert (flow.world.scores.lives, flow.world.scores.high_score) == (2, 100)
    assert GameFlow(Maze.classic()).world.scores.lives == STARTING_LIVES


# ------------------------------------------------------------- phase flags


@pytest.mark.parametrize(
    ("phase", "flags"),
    [
        (Ready.new_game(), (READY_NEW_GAME_TICKS, False, False, False, (), False)),
        (Ready.new_round(), (READY_TICKS, False, False, False, (), False)),
        (Playing(), (None, True, False, False, (), False)),
        (GhostEatenFreeze(()), (GHOST_EATEN_FREEZE_TICKS, False, False, False, (), False)),
        (
            Dying(),
            (DEATH_FREEZE_TICKS + DEATH_ANIMATION_TICKS, False, False, False, (), False),
        ),
        (
            LevelClear(),
            (LEVEL_CLEAR_FREEZE_TICKS + MAZE_FLASH_TICKS, False, False, False, (), False),
        ),
        (GameOverPhase(), (GAME_OVER_TICKS, False, False, False, (), False)),
    ],
    ids=[
        "ready-new-game",
        "ready-new-round",
        "playing",
        "ghost-eaten",
        "dying",
        "level-clear",
        "game-over",
    ],
)
def test_each_phase_starts_with_its_own_flags(
    phase: GamePhase, flags: tuple[int | None, bool, bool, bool, tuple[object, ...], bool]
) -> None:
    # On its first tick: (duration, moves actors, player dying, maze flashing, eaten ghosts,
    # finished). Only PLAYING moves the actors, and only an event ends it (no duration).
    assert (
        phase.duration_ticks,
        phase.moves_actors,
        phase.is_player_dying,
        phase.is_maze_flashing,
        phase.eaten_ghosts,
        phase.is_finished,
    ) == flags
