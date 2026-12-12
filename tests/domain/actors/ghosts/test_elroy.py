"""Elroy: the chaser speeds up and stops scattering once few pellets remain."""

from dataclasses import replace

import pytest

from pacman.config.constants import CHASER_SCATTER_TARGET, HOUSE_EXIT, TUNNEL_ROW
from pacman.core.direction import Direction
from pacman.core.geometry import TilePos
from pacman.core.rng import GameRng
from pacman.domain.actors.ghosts.ambusher import AmbusherGhost
from pacman.domain.actors.ghosts.chaser import ChaserGhost
from pacman.domain.actors.ghosts.flanker import FlankerGhost
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.actors.ghosts.shy import ShyGhost
from pacman.domain.actors.ghosts.states import Frightened
from pacman.domain.context import TickContext
from pacman.domain.enums import GhostMode
from pacman.domain.levels import level_spec
from pacman.domain.maze import Maze

MAZE = Maze.classic()
PLAYER = TilePos(13, 26)
OPEN_TILE = TilePos(6, 5)
TUNNEL_TILE = TilePos(2, TUNNEL_ROW)


def make_ctx(level: int, pellets: int, mode: GhostMode = GhostMode.CHASE) -> TickContext:
    return TickContext(
        maze=MAZE,
        level=level_spec(level),
        global_mode=mode,
        fright_active=False,
        player_tile=PLAYER,
        player_direction=Direction.LEFT,
        chaser_tile=HOUSE_EXIT.tile,
        pellets_remaining=pellets,
        rng=GameRng(1),
    )


def chaser(tile: TilePos = OPEN_TILE) -> ChaserGhost:
    return ChaserGhost(tile.center, Direction.LEFT)


@pytest.mark.parametrize(
    ("level", "pellets", "stage"),
    [
        # Level 1: Elroy 1 at <= 20 pellets remaining, Elroy 2 at <= 10.
        (1, 21, 0),
        (1, 20, 1),
        (1, 11, 1),
        (1, 10, 2),
        (1, 0, 2),
        # Level 19: Elroy 1 at <= 120 pellets remaining, Elroy 2 at <= 60.
        (19, 121, 0),
        (19, 120, 1),
        (19, 61, 1),
        (19, 60, 2),
    ],
)
def test_elroy_stage_follows_the_level_thresholds(level: int, pellets: int, stage: int) -> None:
    assert chaser().elroy_level(make_ctx(level, pellets)) == stage


@pytest.mark.parametrize(
    ("level", "pellets", "expected"),
    [
        (1, 21, 75),  # ghost speed
        (1, 20, 80),  # Elroy 1 speed
        (1, 10, 85),  # Elroy 2 speed
        (19, 121, 95),
        (19, 120, 100),
        (19, 60, 105),
    ],
)
def test_elroy_speed_on_open_tiles(level: int, pellets: int, expected: int) -> None:
    # Off the tunnel and not frightened: Elroy speed if in Elroy, else the level's ghost speed.
    assert chaser().speed_pct(make_ctx(level, pellets)) == expected


def test_tunnel_and_fright_speeds_come_before_elroy() -> None:
    # Tunnel speed and frightened speed both beat Elroy speed.
    ctx = make_ctx(1, 0)
    in_tunnel = chaser(TUNNEL_TILE)
    frightened = chaser()
    frightened.change_state(Frightened())
    assert (in_tunnel.speed_pct(ctx), frightened.speed_pct(ctx)) == (
        ctx.level.ghost_tunnel_speed_pct,
        ctx.level.fright_ghost_speed_pct,
    )


@pytest.mark.parametrize("pellets", [20, 10])
def test_chaser_in_elroy_chases_during_scatter(pellets: int) -> None:
    ctx = make_ctx(1, pellets, GhostMode.SCATTER)
    assert chaser().target_tile(ctx) == PLAYER


def test_chaser_without_elroy_scatters() -> None:
    assert chaser().target_tile(make_ctx(1, 21, GhostMode.SCATTER)) == CHASER_SCATTER_TARGET


@pytest.mark.parametrize("cls", [AmbusherGhost, FlankerGhost, ShyGhost])
def test_only_the_chaser_has_elroy(cls: type[Ghost]) -> None:
    # The other ghosts keep scatter and normal speed with few pellets.
    ghost = cls(OPEN_TILE.center, Direction.LEFT)
    ctx = make_ctx(1, 0, GhostMode.SCATTER)
    assert (ghost.elroy_level(ctx), ghost.speed_pct(ctx), ghost.target_tile(ctx)) == (
        0,
        ctx.level.ghost_speed_pct,
        ghost.scatter_target,
    )


def test_suspended_elroy_uses_normal_speed_and_scatter() -> None:
    # After a life is lost Elroy is suspended until the shy ghost starts leaving the house.
    ghost = chaser()
    ghost.suspend_elroy()
    ctx = make_ctx(1, 5, GhostMode.SCATTER)
    assert (ghost.elroy_suspended, ghost.elroy_level(ctx), ghost.speed_pct(ctx)) == (
        True,
        0,
        ctx.level.ghost_speed_pct,
    )
    assert ghost.target_tile(ctx) == CHASER_SCATTER_TARGET


def test_resumed_elroy_follows_pellets_remaining_again() -> None:
    # It resumes based on pellets remaining.
    ghost = chaser()
    ghost.suspend_elroy()
    ghost.resume_elroy()
    assert (ghost.elroy_suspended, ghost.elroy_level(make_ctx(1, 15))) == (False, 1)
    assert ghost.elroy_level(make_ctx(1, 25)) == 0


def test_elroy_2_speed_comes_from_the_level_spec() -> None:
    # A chaser in Elroy 2 uses the level table's Elroy 2 speed.
    ctx = make_ctx(1, 0)
    ctx = replace(ctx, level=replace(ctx.level, elroy2_speed_pct=99))
    assert chaser().speed_pct(ctx) == 99
