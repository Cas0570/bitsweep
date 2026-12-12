from pacman.config.constants import PLAYER_START
from pacman.core.direction import Direction
from pacman.core.geometry import PixelPos
from pacman.core.intent import Intent
from pacman.domain.enums import GhostId
from pacman.domain.events import DomainEvent, PelletEaten
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze
from pacman.domain.world import World
from tests.support.intents import NO_INTENT

_TICK_LIMIT = 20_000
_WALLS = "#" * 28
# One dot left of the player's start tile (13, 26).
_ONE_DOT_ROW = "#" + " " * 11 + "." + "  " + " " * 12 + "#"
_DOT_ROW = "#" + "." * 12 + "  " + "." * 12 + "#"


def _world(row: str) -> World:
    return World(Maze.from_rows((_WALLS, row, _WALLS), row_offset=25))


def _ghost_poses(world: World) -> dict[GhostId, PixelPos]:
    return {ghost_id: ghost.position for ghost_id, ghost in world.ghosts.items()}


def _step_until_caught(world: World) -> list[DomainEvent]:
    for _ in range(_TICK_LIMIT):
        events = world.step(NO_INTENT)
        if world.is_player_caught:
            return events
    raise AssertionError("the player was never caught")


def test_eating_the_last_pellet_ends_the_tick() -> None:
    # The last pellet ends PLAYING; the ghosts do not move that tick.
    world = _world(_ONE_DOT_ROW)
    events: list[DomainEvent] = []
    poses = _ghost_poses(world)
    for _ in range(_TICK_LIMIT):
        poses = _ghost_poses(world)
        events = world.step(NO_INTENT)
        if world.pellets.is_cleared:
            break

    assert [type(event) for event in events] == [PelletEaten]
    assert _ghost_poses(world) == poses
    assert world.score == events[0].awarded_points


def test_a_caught_player_is_reported_for_that_tick_only() -> None:
    # A scatter/chase ghost on the player's tile kills him.
    world = World(Maze.classic())
    _step_until_caught(world)

    world.restart_life()

    assert not world.is_player_caught


def test_a_new_life_keeps_the_pellets_and_resets_the_actors() -> None:
    world = World(Maze.classic())
    _step_until_caught(world)
    remaining = world.pellets.remaining

    world.restart_life()

    assert world.pellets.remaining == remaining
    assert (world.player.position, world.player.direction) == (PLAYER_START, Direction.LEFT)
    assert world.ghosts[GhostId.CHASER].direction is Direction.LEFT


def test_a_new_level_refills_the_pellets_and_applies_its_spec() -> None:
    world = _world(_DOT_ROW)
    for _ in range(5 * 8):
        world.step(Intent(direction=Direction.LEFT))
    eaten = world.pellets.eaten_count

    world.start_level(2)

    assert eaten > 0
    assert (world.pellets.eaten_count, world.level_number, world.level) == (0, 2, level_spec(2))
    assert world.player.position == PLAYER_START


def test_levels_past_twenty_one_use_the_last_row() -> None:
    # Every level from 21 on uses the level table's 21+ row.
    world = _world(_DOT_ROW)

    world.start_level(1000)

    assert (world.level_number, world.level) == (1000, level_spec(21))
