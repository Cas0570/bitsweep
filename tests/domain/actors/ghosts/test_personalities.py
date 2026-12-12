import pytest

from pacman.config.constants import (
    AMBUSHER_SCATTER_TARGET,
    CHASER_SCATTER_TARGET,
    DOT_COUNT,
    ENERGIZER_COUNT,
    FLANKER_SCATTER_TARGET,
    HOUSE_EXIT,
    HOUSE_SLOT_CENTER,
    HOUSE_SLOT_LEFT,
    HOUSE_SLOT_RIGHT,
    SHY_SCATTER_TARGET,
)
from pacman.core.direction import Direction
from pacman.core.geometry import TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.ambusher import AmbusherGhost
from pacman.domain.actors.ghosts.chaser import ChaserGhost
from pacman.domain.actors.ghosts.factory import create_ghosts
from pacman.domain.actors.ghosts.flanker import FlankerGhost
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.actors.ghosts.shy import ShyGhost
from pacman.domain.context import TickContext
from pacman.domain.enums import GhostId, GhostMode
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze

MAZE = Maze.from_rows(["###", "# #", "###"], row_offset=0)
PLAYER = TilePos(13, 20)
ORIGIN = TilePos(0, 0)
FULL_MAZE_PELLETS = DOT_COUNT + ENERGIZER_COUNT
PERSONALITIES = (ChaserGhost, AmbusherGhost, FlankerGhost, ShyGhost)


def make_ctx(
    player_tile: TilePos = PLAYER,
    player_direction: Direction = Direction.LEFT,
    chaser_tile: TilePos = ORIGIN,
    mode: GhostMode = GhostMode.CHASE,
) -> TickContext:
    return TickContext(
        maze=MAZE,
        level=level_spec(1),
        global_mode=mode,
        fright_active=False,
        player_tile=player_tile,
        player_direction=player_direction,
        chaser_tile=chaser_tile,
        pellets_remaining=FULL_MAZE_PELLETS,  # far above every Elroy threshold
        rng=GameRng(1),
    )


def ghost_at(cls: type[Ghost], tile: TilePos) -> Ghost:
    return cls(tile.center, Direction.LEFT)


@pytest.mark.parametrize("cls", PERSONALITIES)
def test_personalities_override_only_their_targets(cls: type[Ghost]) -> None:
    # Personalities override only chase_target and scatter_target; the chaser also
    # overrides its Elroy hooks.
    own = {name for name in vars(cls) if not name.startswith("_")}
    elroy = {"elroy_level", "elroy_suspended", "suspend_elroy", "resume_elroy"}
    assert own == {"scatter_target", "chase_target"} | (elroy if cls is ChaserGhost else set())


@pytest.mark.parametrize(
    ("cls", "expected"),
    [
        (ChaserGhost, CHASER_SCATTER_TARGET),
        (AmbusherGhost, AMBUSHER_SCATTER_TARGET),
        (FlankerGhost, FLANKER_SCATTER_TARGET),
        (ShyGhost, SHY_SCATTER_TARGET),
    ],
)
def test_scatter_targets(cls: type[Ghost], expected: TilePos) -> None:
    ghost = ghost_at(cls, TilePos(5, 5))
    assert ghost.scatter_target == expected
    assert ghost.target_tile(make_ctx(mode=GhostMode.SCATTER)) == expected


def test_scatter_target_values() -> None:
    assert (TilePos(25, 0), TilePos(2, 0)) == (CHASER_SCATTER_TARGET, AMBUSHER_SCATTER_TARGET)
    assert (TilePos(27, 35), TilePos(0, 35)) == (FLANKER_SCATTER_TARGET, SHY_SCATTER_TARGET)


@pytest.mark.parametrize("direction", list(Direction))
def test_chaser_targets_the_player_tile(direction: Direction) -> None:
    ghost = ghost_at(ChaserGhost, TilePos(1, 1))
    assert ghost.chase_target(make_ctx(player_direction=direction)) == PLAYER


@pytest.mark.parametrize(
    ("direction", "expected"),
    [
        (Direction.UP, TilePos(13, 16)),  # straight up: the arcade's up-and-left bug is fixed
        (Direction.LEFT, TilePos(9, 20)),
        (Direction.DOWN, TilePos(13, 24)),
        (Direction.RIGHT, TilePos(17, 20)),
    ],
)
def test_ambusher_targets_four_tiles_ahead(direction: Direction, expected: TilePos) -> None:
    # The arcade also shifted the target 4 tiles left when the player faced UP; not here.
    ghost = ghost_at(AmbusherGhost, TilePos(1, 1))
    assert ghost.chase_target(make_ctx(player_direction=direction)) == expected


def test_ambusher_target_may_lie_off_screen() -> None:
    # Targets are not clamped to the screen.
    ghost = ghost_at(AmbusherGhost, TilePos(1, 1))
    ctx = make_ctx(player_tile=TilePos(1, 4), player_direction=Direction.UP)
    assert ghost.chase_target(ctx) == TilePos(1, 0)
    ctx = make_ctx(player_tile=TilePos(26, 4), player_direction=Direction.RIGHT)
    assert ghost.chase_target(ctx) == TilePos(30, 4)


@pytest.mark.parametrize(
    ("direction", "pivot"),
    [
        (Direction.UP, TilePos(13, 18)),  # straight up: the arcade's up-and-left bug is fixed
        (Direction.LEFT, TilePos(11, 20)),
        (Direction.DOWN, TilePos(13, 22)),
        (Direction.RIGHT, TilePos(15, 20)),
    ],
)
def test_flanker_pivot_is_two_tiles_ahead(direction: Direction, pivot: TilePos) -> None:
    # With the chaser on the pivot the target is the pivot itself.
    ghost = ghost_at(FlankerGhost, TilePos(1, 1))
    ctx = make_ctx(player_direction=direction, chaser_tile=pivot)
    assert ghost.chase_target(ctx) == pivot


@pytest.mark.parametrize(
    ("chaser", "direction", "expected"),
    [
        # Pivot (15, 20) for RIGHT; target = 2 * pivot - chaser.
        (TilePos(11, 20), Direction.RIGHT, TilePos(19, 20)),  # chaser left of pivot
        (TilePos(19, 20), Direction.RIGHT, TilePos(11, 20)),  # chaser right of pivot
        (TilePos(15, 14), Direction.RIGHT, TilePos(15, 26)),  # chaser above pivot
        (TilePos(15, 29), Direction.RIGHT, TilePos(15, 11)),  # chaser below pivot
        (TilePos(10, 17), Direction.RIGHT, TilePos(20, 23)),  # chaser up-left (diagonal)
        (TilePos(2, 4), Direction.UP, TilePos(24, 32)),  # pivot (13, 18), chaser far away
        (TilePos(25, 30), Direction.LEFT, TilePos(-3, 10)),  # pivot (11, 20), off-screen result
    ],
)
def test_flanker_doubles_the_vector_from_chaser_to_pivot(
    chaser: TilePos, direction: Direction, expected: TilePos
) -> None:
    ghost = ghost_at(FlankerGhost, TilePos(1, 1))
    ctx = make_ctx(player_direction=direction, chaser_tile=chaser)
    assert ghost.chase_target(ctx) == expected


def test_flanker_ignores_its_own_tile() -> None:
    # Only the player and the chaser decide the target.
    ctx = make_ctx(player_direction=Direction.DOWN, chaser_tile=TilePos(13, 30))
    targets = {
        ghost_at(FlankerGhost, tile).chase_target(ctx) for tile in (TilePos(1, 1), TilePos(20, 5))
    }
    assert targets == {TilePos(13, 14)}


@pytest.mark.parametrize(
    ("ghost_tile", "distance_sq", "expected"),
    [
        (TilePos(13, 28), 64, PLAYER),  # exactly 8 tiles: chase the player
        (TilePos(21, 20), 64, PLAYER),
        (TilePos(19, 26), 72, PLAYER),
        (TilePos(13, 27), 49, SHY_SCATTER_TARGET),
        (TilePos(16, 27), 58, SHY_SCATTER_TARGET),
        (TilePos(20, 23), 58, SHY_SCATTER_TARGET),
        (TilePos(13, 20), 0, SHY_SCATTER_TARGET),
    ],
)
def test_shy_chases_only_from_eight_tiles_or_more(
    ghost_tile: TilePos, distance_sq: int, expected: TilePos
) -> None:
    # Below 8 tiles (squared distance 64) the shy ghost heads for its scatter corner.
    assert ghost_tile.distance_sq(PLAYER) == distance_sq
    ghost = ghost_at(ShyGhost, ghost_tile)
    assert ghost.chase_target(make_ctx()) == expected


def test_shy_boundary_63_versus_64() -> None:
    # Below 64 retreats, 64 chases. 63 is not a sum of two
    # squares, so no pair of tiles is 63 apart; 61 is the largest reachable
    # squared distance below the threshold.
    assert all(dc * dc + dr * dr != 63 for dc in range(9) for dr in range(9))
    player = TilePos(10, 10)
    near = ghost_at(ShyGhost, TilePos(15, 16))  # 25 + 36 = 61
    far = ghost_at(ShyGhost, TilePos(18, 10))  # 64
    ctx = make_ctx(player_tile=player)
    assert (near.tile.distance_sq(player), far.tile.distance_sq(player)) == (61, 64)
    assert near.chase_target(ctx) == SHY_SCATTER_TARGET
    assert far.chase_target(ctx) == player


def test_create_ghosts_builds_the_four_personalities_at_their_starts() -> None:
    ghosts = create_ghosts()
    assert list(ghosts) == list(GhostId)
    poses = {gid: (type(g), g.position, g.direction) for gid, g in ghosts.items()}
    assert poses == {
        GhostId.CHASER: (ChaserGhost, HOUSE_EXIT, Direction.LEFT),
        GhostId.AMBUSHER: (AmbusherGhost, HOUSE_SLOT_CENTER, Direction.DOWN),
        GhostId.FLANKER: (FlankerGhost, HOUSE_SLOT_LEFT, Direction.UP),
        GhostId.SHY: (ShyGhost, HOUSE_SLOT_RIGHT, Direction.UP),
    }


def test_create_ghosts_returns_fresh_instances() -> None:
    first, second = create_ghosts(), create_ghosts()
    assert all(first[gid] is not second[gid] for gid in GhostId)
