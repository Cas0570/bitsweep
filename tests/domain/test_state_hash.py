"""The state hash covers every piece of state that can change a later tick, canonically.

Each divergence below makes one of two identical games differ in exactly one field. The test
checks, through the snapshot text the hash digests, that this field and nothing else differs,
and that the hash changes with it.

Public APIs make the difference where one changes that field alone. The world keeps its
timers, counters, combo, level parameters and RNG private, and every public way to change
them also moves the game on, so for those fields the tests overwrite the one private attribute
directly; ``_overwrite`` and ``_private`` mark each such place.
"""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, fields, replace

import pytest

from bitsweep.config.constants import (
    BONUS_SPAWN_PELLETS,
    BONUS_TILE,
    ENERGIZER_PAUSE_TICKS,
    GHOST_POINTS,
    HOUSE_EXIT,
    PLAYER_START,
    READY_NEW_GAME_TICKS,
    READY_TICKS,
    RNG_SEED,
)
from bitsweep.core.direction import Direction
from bitsweep.core.rng import GameRng
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.collision import CollisionResolver
from bitsweep.domain.context import TickContext
from bitsweep.domain.enums import BonusKind, GhostId
from bitsweep.domain.events import GhostEaten
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.game_phases import GamePhase, GhostEatenFreeze, Ready
from bitsweep.domain.ghost_house import GhostHouse
from bitsweep.domain.levels import LevelSpec, level_spec, mode_schedule
from bitsweep.domain.maze import Maze
from bitsweep.domain.mode_controller import ModeController
from bitsweep.domain.replay import world_state_hash, world_state_snapshot
from bitsweep.domain.tile import TileType
from tests.support.intents import NO_INTENT
from tests.support.replay import feed_intents

type FieldPath = tuple[str, ...]
type Change = Callable[[GameFlow], object]

_HOUSE_GHOSTS = (GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY)
_EATEN = GhostEaten(GhostId.FLANKER, GHOST_POINTS[0], HOUSE_EXIT)


def _game(maze: Maze | None = None, rng: GameRng | None = None) -> GameFlow:
    """Return a new game on the classic maze (or ``maze``) with the default seed."""
    return GameFlow(
        Maze.classic() if maze is None else maze,
        GameRng(RNG_SEED) if rng is None else rng,
    )


# --- reaching private state -----------------------------------------------------------------


def _overwrite(owner: object, attribute: str, value: object) -> None:
    """Set a private attribute that no public API changes on its own."""
    assert attribute in vars(owner), f"{type(owner).__name__} has no {attribute}"
    vars(owner)[attribute] = value


def _private[T](owner: object, attribute: str, kind: type[T]) -> T:
    """Return a part of ``owner`` that it keeps private."""
    value = vars(owner)[attribute]
    assert isinstance(value, kind)
    return value


def _modes(flow: GameFlow) -> ModeController:
    return _private(flow.world, "_World__modes", ModeController)


def _house(flow: GameFlow) -> GhostHouse:
    return _private(flow.world, "_World__house", GhostHouse)


def _ghost(flow: GameFlow, ghost_id: GhostId) -> Ghost:
    return flow.world.ghosts[ghost_id]


# --- changes ----------------------------------------------------------------------------------


def _unchanged(flow: GameFlow) -> None:
    """Leave the game as it is."""


def _set_phase(phase: Callable[[], GamePhase]) -> Change:
    # A game reaches another phase only by playing on, which changes much more.
    return lambda flow: _overwrite(flow, "_GameFlow__phase", phase())


def _set_level_spec(spec: LevelSpec) -> Change:
    # The world's level parameters follow its level number through every public API.
    return lambda flow: _overwrite(flow.world, "_World__level", spec)


def _set_bonus_spec(spec: LevelSpec) -> Change:
    # The bonus item's parameters follow the level through every public API.
    return lambda flow: _overwrite(flow.world.bonus, "_BonusItem__spec", spec)


def _set_ghost(ghost_id: GhostId, attribute: str, value: object) -> Change:
    # A ghost's turn, re-plan flag and house slot change only together with a move or a pose.
    return lambda flow: _overwrite(_ghost(flow, ghost_id), attribute, value)


def _make_invincible(flow: GameFlow) -> None:
    flow.world.invincible = True


def _slow_context(flow: GameFlow) -> TickContext:
    """Return this tick's context with speeds too low to reach a whole pixel in one tick."""
    world = flow.world
    return TickContext(
        maze=world.maze,
        level=replace(world.level, player_speed_pct=1, ghost_speed_pct=1),
        global_mode=world.mode,
        fright_active=world.fright.is_active,
        player_tile=world.player.tile,
        player_direction=world.player.direction,
        chaser_tile=world.ghosts[GhostId.CHASER].tile,
        pellets_remaining=world.pellets.remaining,
        rng=GameRng(0),  # not the game's RNG, which must stay untouched
    )


def _move_ghost_less_than_a_pixel(ghost_id: GhostId) -> Change:
    return lambda flow: _ghost(flow, ghost_id).tick(_slow_context(flow))


def _reverse_ghost(ghost_id: GhostId) -> Change:
    return lambda flow: _ghost(flow, ghost_id).request_reversal()


def _change_mode_for(ghost_id: GhostId) -> Change:
    return lambda flow: _ghost(flow, ghost_id).on_mode_change()


def _frighten(ghost_id: GhostId) -> Change:
    return lambda flow: _ghost(flow, ghost_id).on_energizer(frightens=True)


def _spawn_bonus(flow: GameFlow) -> None:
    # The lifetime is drawn from a separate RNG, so the game's RNG stays untouched.
    flow.world.bonus.on_pellets_eaten(BONUS_SPAWN_PELLETS[0], GameRng(0))


def _spawn_and_remove_bonus(flow: GameFlow) -> None:
    _spawn_bonus(flow)
    flow.world.bonus.remove()


def _spawn_and_eat_bonus(flow: GameFlow) -> None:
    _spawn_bonus(flow)
    flow.world.bonus.tick(BONUS_TILE)


def _tick_bonus_elsewhere(flow: GameFlow) -> None:
    flow.world.bonus.tick(PLAYER_START.tile)


def _eat_first_pellet(flow: GameFlow) -> None:
    tile, _kind = next(iter(flow.world.pellets))
    flow.world.pellets.eat(tile)


@dataclass(frozen=True, slots=True)
class _Divergence:
    """How to make one of two identical games differ in one field.

    Attributes:
        name: The test id.
        paths: Where the field shows in the snapshot (two paths when one value shows twice).
        change: Applied to one game only.
        prepare: Applied to both games first.
    """

    name: str
    paths: tuple[FieldPath, ...]
    change: Change
    prepare: Change = _unchanged


def _level_spec_divergences() -> list[_Divergence]:
    """Change each level parameter on its own, so a new parameter is covered too."""
    divergences = []
    values = {field.name: getattr(level_spec(1), field.name) for field in fields(LevelSpec)}
    for name, value in values.items():
        other = BonusKind.KEY if isinstance(value, BonusKind) else value + 1
        spec = LevelSpec(**{**values, name: other})
        divergences.append(
            _Divergence(f"level spec {name}", (("level_spec", name),), _set_level_spec(spec))
        )
    return divergences


def _ghost_divergences() -> list[_Divergence]:
    """Change each ghost field on its own, for every ghost that has it."""
    divergences = []
    for ghost_id in GhostId:
        name, path = ghost_id.name.lower(), ("ghosts", ghost_id.name)
        divergences += [
            _Divergence(
                f"{name} turn direction",
                ((*path, "turn_direction"),),
                _set_ghost(ghost_id, "_Ghost__turn", Direction.RIGHT),
            ),
            _Divergence(
                f"{name} needs a plan",
                ((*path, "needs_plan"),),
                _set_ghost(ghost_id, "_Ghost__needs_plan", False),
            ),
            _Divergence(
                f"{name} house slot",
                ((*path, "house_slot"),),
                _set_ghost(ghost_id, "_Ghost__house_slot", HOUSE_EXIT),
            ),
            _Divergence(
                f"{name} reversal pending",
                ((*path, "reversal_pending"),),
                _reverse_ghost(ghost_id),
            ),
            _Divergence(
                f"{name} sub-pixel movement",
                ((*path, "subpixel"),),
                _move_ghost_less_than_a_pixel(ghost_id),
            ),
        ]
    for ghost_id in _HOUSE_GHOSTS:
        name, path = ghost_id.name.lower(), ("ghosts", ghost_id.name)
        # Inside the house a mode change and an energizer only change what the ghost
        # remembers: it neither reverses nor leaves.
        divergences += [
            _Divergence(
                f"{name} remembers a mode change",
                ((*path, "remembers_mode_change"),),
                _change_mode_for(ghost_id),
            ),
            _Divergence(
                f"{name} frightened in the house",
                ((*path, "frightened"),),
                _frighten(ghost_id),
            ),
        ]
    return divergences


_DIVERGENCES: tuple[_Divergence, ...] = (
    # --- phase -------------------------------------------------------------------------------
    _Divergence(
        "phase elapsed ticks",
        (("phase", "elapsed_ticks"),),
        lambda flow: flow.tick(NO_INTENT),  # READY: only its tick count moves
    ),
    _Divergence(
        "phase duration",
        (("phase", "duration_ticks"),),
        _set_phase(lambda: Ready(READY_TICKS, actors_hidden_first_half=True)),
    ),
    _Divergence(
        "READY shows the actors at once",
        (("phase", "player_visible"), ("phase", "ghosts_visible")),
        _set_phase(lambda: Ready(READY_NEW_GAME_TICKS, actors_hidden_first_half=False)),
    ),
    _Divergence(
        "ghosts shown as points",
        (("phase", "eaten_ghosts"),),
        _set_phase(lambda: GhostEatenFreeze((replace(_EATEN, ghost=GhostId.SHY),))),
        prepare=_set_phase(lambda: GhostEatenFreeze((_EATEN,))),
    ),
    # --- level, maze and RNG ---------------------------------------------------------------
    _Divergence(
        "level number",
        (("level",),),
        lambda flow: _overwrite(flow.world, "_World__level_number", 2),
    ),
    *_level_spec_divergences(),
    _Divergence(
        "maze row offset",
        (("maze", "row_offset"),),
        # The pellets were placed when the game started; only the maze's own offset differs.
        lambda flow: _overwrite(flow.world.maze, "_row_offset", 4),
    ),
    _Divergence(
        "RNG seed",
        (("rng", "seed"),),
        # Every public re-seed moves the generator to the seed's start as well.
        lambda flow: _overwrite(_private(flow.world, "_World__rng", GameRng), "_seed", 7),
    ),
    # --- scores and flags ------------------------------------------------------------------
    _Divergence("lives", (("scores", "lives"),), lambda flow: flow.world.scores.lose_life()),
    _Divergence("invincible flag", (("invincible",),), _make_invincible),
    # --- scatter/chase timer and fright ----------------------------------------------------
    _Divergence(
        "mode schedule",
        (("mode_timer", "schedule"),),
        lambda flow: _overwrite(_modes(flow), "_schedule", mode_schedule(5)),
    ),
    _Divergence(
        "mode phase index",
        (("mode_timer", "phase_index"),),
        # Phase 2 is a scatter phase like phase 0, so the current mode stays the same.
        lambda flow: _overwrite(_modes(flow), "_phase_index", 2),
    ),
    _Divergence(
        "mode timer progress",
        (("mode_timer", "elapsed_ticks"),),
        lambda flow: _overwrite(_modes(flow), "_elapsed", 5),
    ),
    _Divergence(
        "mode timer paused",
        (("mode_timer", "paused"),),
        lambda flow: _modes(flow).pause(),
    ),
    _Divergence(
        "fright running",
        (("fright", "remaining_ticks"),),
        lambda flow: flow.world.fright.start(),
    ),
    _Divergence(
        "fright length",
        (("fright", "duration_ticks"),),
        # Level 2 has a shorter fright with as many flashes.
        lambda flow: _overwrite(flow.world.fright, "_spec", level_spec(2)),
    ),
    _Divergence(
        "fright flashing window",
        (("fright", "flash_ticks"),),
        lambda flow: _overwrite(
            flow.world.fright, "_spec", replace(level_spec(1), fright_flashes=3)
        ),
    ),
    # --- ghost house and combo -------------------------------------------------------------
    _Divergence(
        "house limits level",
        (("ghost_house", "level"),),
        lambda flow: _overwrite(_house(flow), "_GhostHouse__level", 3),
    ),
    _Divergence(
        "house idle limit",
        (("ghost_house", "idle_limit_ticks"),),
        lambda flow: _overwrite(_house(flow), "_GhostHouse__idle_limit", 180),
    ),
    _Divergence(
        "waiting ghosts",
        (("ghost_house", "waiting"),),
        lambda flow: _overwrite(
            _house(flow), "_GhostHouse__waiting", [GhostId.FLANKER, GhostId.SHY]
        ),
    ),
    _Divergence(
        "personal counter",
        (("ghost_house", "personal_counters", "FLANKER"),),
        lambda flow: _private(_house(flow), "_GhostHouse__personal", dict).update(
            {GhostId.FLANKER: 5}
        ),
    ),
    _Divergence(
        "global counter switched on",
        (("ghost_house", "global_counter"),),
        lambda flow: _overwrite(_house(flow), "_GhostHouse__global", 0),
    ),
    _Divergence(
        "global counter value",
        (("ghost_house", "global_counter"),),
        lambda flow: _overwrite(_house(flow), "_GhostHouse__global", 7),
        prepare=lambda flow: _overwrite(_house(flow), "_GhostHouse__global", 0),
    ),
    _Divergence(
        "house idle timer",
        (("ghost_house", "idle_ticks"),),
        lambda flow: _overwrite(_house(flow), "_GhostHouse__idle_ticks", 5),
    ),
    _Divergence(
        "ghost combo",
        (("ghost_combo",),),
        lambda flow: _overwrite(
            _private(flow.world, "_World__collisions", CollisionResolver),
            "_CollisionResolver__eaten_since_energizer",
            2,
        ),
    ),
    # --- bonus item ------------------------------------------------------------------------
    _Divergence("bonus spawns this level", (("bonus", "spawned_at"),), _spawn_and_remove_bonus),
    _Divergence(
        "bonus lifetime",
        (("bonus", "remaining_ticks"),),
        _tick_bonus_elsewhere,
        prepare=_spawn_bonus,
    ),
    _Divergence(
        "bonus points display",
        (("bonus", "points_display_ticks"),),
        _tick_bonus_elsewhere,  # the points show one tick less
        prepare=_spawn_and_eat_bonus,
    ),
    _Divergence(
        "bonus kind",
        (("bonus", "kind"),),
        _set_bonus_spec(replace(level_spec(1), bonus_kind=BonusKind.KEY)),
    ),
    _Divergence(
        "bonus points",
        (("bonus", "points"),),
        _set_bonus_spec(replace(level_spec(1), bonus_points=200)),
    ),
    # --- player ----------------------------------------------------------------------------
    _Divergence(
        "buffered turn",
        (("player", "desired_direction"),),
        lambda flow: flow.world.player.set_desired(Direction.UP),
    ),
    _Divergence(
        "eating pause",
        (("player", "eating_pause_ticks"),),
        lambda flow: flow.world.player.start_eating_pause(ENERGIZER_PAUSE_TICKS),
    ),
    _Divergence(
        "player sub-pixel movement",
        (("player", "subpixel"),),
        lambda flow: flow.world.player.tick(_slow_context(flow)),
    ),
    # --- ghosts and pellets ----------------------------------------------------------------
    *_ghost_divergences(),
    _Divergence(
        "chaser Elroy suspended",
        (("ghosts", "CHASER", "elroy_suspended"),),
        lambda flow: flow.world.suspend_elroy(),
    ),
    _Divergence("pellets", (("pellets",),), _eat_first_pellet),
)


def _parsed(snapshot: str) -> object:
    parsed: object = json.loads(snapshot)
    return parsed


def _differing_paths(first: object, second: object, path: FieldPath = ()) -> set[FieldPath]:
    """Return the snapshot paths whose values differ; a list counts as one value."""
    if isinstance(first, dict) and isinstance(second, dict):
        return {
            found
            for key in first.keys() | second.keys()
            for found in _differing_paths(first.get(key), second.get(key), (*path, key))
        }
    return set() if first == second else {path}


def _differences(first: GameFlow, second: GameFlow) -> set[FieldPath]:
    return _differing_paths(
        _parsed(world_state_snapshot(first)), _parsed(world_state_snapshot(second))
    )


@pytest.mark.parametrize("divergence", _DIVERGENCES, ids=lambda divergence: divergence.name)
def test_a_difference_in_one_field_changes_the_hash(divergence: _Divergence) -> None:
    """Every field counts: two games that differ only in it hash differently."""
    base, other = _game(), _game()
    divergence.prepare(base)
    divergence.prepare(other)
    assert world_state_hash(other) == world_state_hash(base)
    divergence.change(other)
    assert _differences(base, other) == set(divergence.paths)
    assert world_state_hash(other) != world_state_hash(base)


def test_the_maze_layout_counts() -> None:
    """A wall where the other maze has an empty corridor changes the hash; the pellets match."""
    rows = ["".join(tile.value for tile in row) for row in Maze.classic().rows]
    row = next(index for index, text in enumerate(rows) if TileType.CORRIDOR.value in text)
    rows[row] = rows[row].replace(TileType.CORRIDOR.value, TileType.WALL.value, 1)
    walled, base = _game(Maze.from_rows(rows)), _game()
    assert _differences(base, walled) == {("maze", "rows")}
    assert world_state_hash(walled) != world_state_hash(base)


def test_one_extra_rng_draw_counts() -> None:
    """The RNG's position counts, not just its seed: one extra draw changes the hash."""
    rng = GameRng(RNG_SEED)
    drawn = _game(rng=rng)
    rng.randrange(4)
    base = _game()
    assert _differences(base, drawn) == {("rng", "words")}
    assert world_state_hash(drawn) != world_state_hash(base)


def test_a_hidden_difference_shows_on_a_later_tick() -> None:
    """The buffered turn is not drawn anywhere, yet it decides where the player goes next."""
    base, turned = _game(), _game()
    turned.world.player.set_desired(Direction.RIGHT)
    assert world_state_hash(turned) != world_state_hash(base)
    ticks = (NO_INTENT,) * (READY_NEW_GAME_TICKS + 10)
    feed_intents(base, ticks)
    feed_intents(turned, ticks)
    assert turned.world.player.position != base.world.player.position


def test_the_snapshot_is_compact_json_with_sorted_keys() -> None:
    text = world_state_snapshot(_game())
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"))


def _reversed_order[K, V](mapping: dict[K, V]) -> dict[K, V]:
    return dict(reversed(mapping.items()))


@pytest.mark.parametrize(
    ("part", "attribute"),
    [
        (lambda flow: flow.world, "_World__ghosts"),
        (_house, "_GhostHouse__personal"),
        (lambda flow: flow.world.pellets, "_remaining"),
    ],
    ids=["ghosts", "personal counters", "pellets"],
)
def test_the_hash_does_not_depend_on_dict_order(
    part: Callable[[GameFlow], object], attribute: str
) -> None:
    """The same entries kept in another order hash alike."""
    base, other = _game(), _game()
    owner = part(other)
    _overwrite(owner, attribute, _reversed_order(_private(owner, attribute, dict)))
    assert world_state_hash(other) == world_state_hash(base)


def test_floats_count_to_the_last_bit_and_minus_zero_is_zero() -> None:
    """Sub-pixel movement is hashed exactly; -0.0 moves like 0.0, so it hashes alike."""
    base, nudged, negative = _game(), _game(), _game()
    _overwrite(nudged.world.player, "_Actor__subpixel", math.nextafter(0.0, 1.0))
    _overwrite(negative.world.player, "_Actor__subpixel", -0.0)
    assert world_state_hash(nudged) != world_state_hash(base)
    assert world_state_hash(negative) == world_state_hash(base)
