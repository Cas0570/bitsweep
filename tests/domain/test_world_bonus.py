from pacman.config.constants import (
    BONUS_LIFETIME_RANDOM_TICKS,
    BONUS_MIN_LIFETIME_TICKS,
    BONUS_POSITION,
    BONUS_TILE,
    DOT_POINTS,
)
from pacman.core.direction import Direction
from pacman.core.geometry import TilePos
from pacman.core.intent import Intent
from pacman.core.rng import GameRng
from pacman.domain.enums import BonusKind
from pacman.domain.events import BonusEaten, BonusSpawned, DomainEvent, PelletEaten
from pacman.domain.maze import Maze
from pacman.domain.world import World

# Rows 20-26 open and full of dots; the player starts on (13, 26).
_WALLS = "#" * 28
_DOTS = "#" + "." * 26 + "#"
_START_ROW = "#" + "." * 12 + "  " + "." * 12 + "#"
_ROWS = (_WALLS, *([_DOTS] * 6), _START_ROW, _WALLS)
_ROW_OFFSET = 19
_FIRST_SPAWN = 70  # pellets eaten this level
_TICK_LIMIT = 5_000


def _row_end(row: int) -> int:
    """Return the column where the sweep along ``row`` ends."""
    return 1 if (26 - row) % 2 == 0 else 26


# Sweep the rows bottom-up: along each row to its end, then one row up.
_SNAKE = [
    tile
    for row in range(26, 19, -1)
    for tile in (TilePos(_row_end(row), row), TilePos(_row_end(row), row - 1))
]


def _world(seed: int = 3) -> World:
    return World(Maze.from_rows(_ROWS, row_offset=_ROW_OFFSET), rng=GameRng(seed))


def _toward(tile: TilePos, goal: TilePos) -> Direction:
    """Steer along the row first, then along the column."""
    if tile.col != goal.col:
        return Direction.LEFT if goal.col < tile.col else Direction.RIGHT
    return Direction.UP if goal.row < tile.row else Direction.DOWN


def _follow(world: World, waypoints: list[TilePos], stop: type[DomainEvent]) -> list[DomainEvent]:
    """Steer through ``waypoints`` until an event of type ``stop``; return all events."""
    seen: list[DomainEvent] = []
    remaining = list(waypoints)
    for _ in range(_TICK_LIMIT):
        while remaining and world.player.tile == remaining[0]:
            remaining.pop(0)
        if not remaining:
            break
        events = world.step(Intent(direction=_toward(world.player.tile, remaining[0])))
        seen.extend(events)
        if any(type(event) is stop for event in events):
            return seen
    raise AssertionError(f"no {stop.__name__} within {_TICK_LIMIT} ticks")


def test_bonus_spawns_on_the_seventieth_pellet() -> None:
    # Dots and energizers both count; spawn at pixel (111, 164).
    world = _world()

    events = _follow(world, _SNAKE, BonusSpawned)

    eaten = [event for event in events if isinstance(event, PelletEaten)]
    assert len(eaten) == _FIRST_SPAWN
    assert events[-1] == BonusSpawned(BonusKind.CHERRY, BONUS_POSITION)
    lifetime = world.bonus.remaining_ticks
    lifetime_range = range(
        BONUS_MIN_LIFETIME_TICKS, BONUS_MIN_LIFETIME_TICKS + BONUS_LIFETIME_RANDOM_TICKS
    )
    assert lifetime in lifetime_range


def test_eating_the_bonus_scores_its_points() -> None:
    # Eaten on tile (13, 20), cherry 100 on level 1.
    world = _world()
    _follow(world, _SNAKE, BonusSpawned)
    score_before = world.score

    events = _follow(world, [TilePos(13, world.player.tile.row), BONUS_TILE], BonusEaten)

    dots = sum(event.awarded_points for event in events if isinstance(event, PelletEaten))
    assert events[-1] == BonusEaten(BonusKind.CHERRY, 100, BONUS_POSITION)
    assert world.score == score_before + dots + 100
    assert dots % DOT_POINTS == 0
    assert (world.bonus.is_active, world.bonus.shown_points) == (False, 100)


def test_same_seed_gives_the_same_lifetime() -> None:
    # Determinism: the bonus lifetime comes from the injected GameRng.
    first, second = _world(seed=11), _world(seed=11)

    _follow(first, _SNAKE, BonusSpawned)
    _follow(second, _SNAKE, BonusSpawned)

    assert first.bonus.remaining_ticks == second.bonus.remaining_ticks
