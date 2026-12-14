"""Player-ghost collisions: same-tile and tile-swap touches, resolved in personality order."""

from bitsweep.config.constants import GHOST_POINTS
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import TilePos
from bitsweep.domain.actors.ghosts.ambusher import AmbusherGhost
from bitsweep.domain.actors.ghosts.chaser import ChaserGhost
from bitsweep.domain.actors.ghosts.flanker import FlankerGhost
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.actors.ghosts.shy import ShyGhost
from bitsweep.domain.actors.ghosts.states import (
    EnteringHouse,
    Eyes,
    Frightened,
    GhostState,
    Roaming,
    WaitingInHouse,
)
from bitsweep.domain.actors.player import Player
from bitsweep.domain.collision import CollisionResolver, touches
from bitsweep.domain.enums import GhostId
from bitsweep.domain.events import GhostEaten, PlayerDied

HERE = TilePos(10, 20)
LEFT = TilePos(9, 20)
FAR = TilePos(1, 4)


def _player(tile: TilePos = HERE) -> Player:
    return Player(tile.center, Direction.LEFT)


def _ghosts(*states: tuple[GhostState, TilePos]) -> dict[GhostId, Ghost]:
    """Build ghosts in personality order with the given states and tiles."""
    kinds: tuple[type[ChaserGhost | AmbusherGhost | FlankerGhost | ShyGhost], ...] = (
        ChaserGhost,
        AmbusherGhost,
        FlankerGhost,
        ShyGhost,
    )
    return {
        ghost_id: kind(tile.center, Direction.LEFT, state)
        for ghost_id, kind, (state, tile) in zip(GhostId, kinds, states, strict=False)
    }


def _unmoved(ghosts: dict[GhostId, Ghost]) -> dict[GhostId, TilePos]:
    return {ghost_id: ghost.tile for ghost_id, ghost in ghosts.items()}


def test_same_tile_touches() -> None:
    # Collision is tile-based: sharing a tile after the tick's movement counts.
    assert touches(HERE, HERE, LEFT, HERE)
    assert not touches(HERE, HERE, LEFT, LEFT)


def test_swapping_tiles_touches() -> None:
    # Deliberate fix of an arcade bug: a player and ghost that swap tiles in one tick
    # collide instead of passing through each other.
    assert touches(LEFT, HERE, HERE, LEFT)
    assert not touches(LEFT, HERE, FAR, LEFT)


def test_head_on_swap_kills_the_player() -> None:
    # The player moved LEFT -> HERE while the ghost moved HERE -> LEFT.
    player = _player(HERE)
    ghosts = _ghosts((Roaming(), LEFT))

    events = CollisionResolver().resolve(player, LEFT, ghosts, {GhostId.CHASER: HERE})

    assert events == [PlayerDied(player.position)]


def test_roaming_ghost_on_the_player_tile_kills_him() -> None:
    player = _player()
    ghosts = _ghosts((Roaming(), HERE))

    events = CollisionResolver().resolve(player, HERE, ghosts, _unmoved(ghosts))

    assert events == [PlayerDied(player.position)]


def test_eyes_and_house_ghosts_pass_through() -> None:
    # Eyes, eyes entering the house and ghosts waiting in it -> no effect.
    player = _player()
    ghosts = _ghosts(
        (Eyes(), HERE), (EnteringHouse(), HERE), (WaitingInHouse(frightened=True), HERE)
    )
    swapping_eyes = _ghosts((Eyes(), LEFT))
    resolver = CollisionResolver()

    events = resolver.resolve(player, HERE, ghosts, _unmoved(ghosts))
    swap_events = resolver.resolve(player, LEFT, swapping_eyes, {GhostId.CHASER: HERE})

    assert (events, swap_events) == ([], [])
    states = [type(ghost.state) for ghost in ghosts.values()]
    assert states == [Eyes, EnteringHouse, WaitingInHouse]


def test_two_frightened_ghosts_on_one_tile_are_both_eaten_in_order() -> None:
    # Resolved in personality order: 200 then 400 points.
    player = _player()
    ghosts = _ghosts((Roaming(), FAR), (Frightened(), HERE), (Frightened(), HERE))
    positions = {ghost_id: ghost.position for ghost_id, ghost in ghosts.items()}

    events = CollisionResolver().resolve(player, HERE, ghosts, _unmoved(ghosts))

    assert events == [
        GhostEaten(GhostId.AMBUSHER, GHOST_POINTS[0], positions[GhostId.AMBUSHER]),
        GhostEaten(GhostId.FLANKER, GHOST_POINTS[1], positions[GhostId.FLANKER]),
    ]
    assert isinstance(ghosts[GhostId.AMBUSHER].state, Eyes)
    assert isinstance(ghosts[GhostId.FLANKER].state, Eyes)
    assert isinstance(ghosts[GhostId.CHASER].state, Roaming)


def test_a_lethal_ghost_stops_the_resolution() -> None:
    # The ghosts before the killer are eaten, those after it are ignored.
    player = _player()
    ghosts = _ghosts((Frightened(), HERE), (Roaming(), HERE), (Frightened(), HERE))

    events = CollisionResolver().resolve(player, HERE, ghosts, _unmoved(ghosts))

    assert [type(event) for event in events] == [GhostEaten, PlayerDied]
    assert isinstance(ghosts[GhostId.FLANKER].state, Frightened)


def test_combo_doubles_per_ghost_and_restarts_per_energizer() -> None:
    # 200, 400, 800, 1600 for the 1st to 4th ghost of one energizer.
    resolver = CollisionResolver()
    player = _player()
    all_frightened = _ghosts(*((Frightened(), HERE) for _ in GhostId))

    events = resolver.resolve(player, HERE, all_frightened, _unmoved(all_frightened))
    resolver.on_energizer()
    again = _ghosts((Frightened(), HERE))
    after_energizer = resolver.resolve(player, HERE, again, _unmoved(again))

    assert [event.points for event in events if isinstance(event, GhostEaten)] == list(GHOST_POINTS)
    assert after_energizer == [GhostEaten(GhostId.CHASER, GHOST_POINTS[0], HERE.center)]
    assert resolver.eaten_since_energizer == 1


def test_invincible_player_survives_a_lethal_touch() -> None:
    # The F2 invincibility debug flag.
    player = _player()
    ghosts = _ghosts((Roaming(), HERE))
    resolver = CollisionResolver()

    events = resolver.resolve(player, HERE, ghosts, _unmoved(ghosts), invincible=True)

    assert (events, resolver.caught_player) == ([], False)


def test_invincible_player_still_eats_frightened_ghosts() -> None:
    # The F2 invincibility debug flag does not stop the player eating frightened ghosts.
    player = _player()
    ghosts = _ghosts((Frightened(), HERE))

    events = CollisionResolver().resolve(player, HERE, ghosts, _unmoved(ghosts), invincible=True)

    assert events == [GhostEaten(GhostId.CHASER, GHOST_POINTS[0], ghosts[GhostId.CHASER].position)]
