"""Record and replay per-tick input, and hash the game state."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Final, TypeGuard

from bitsweep.config.constants import RNG_SEED, STARTING_LIVES
from bitsweep.config.settings import MAX_REPLAY_TICKS, MAX_STARTING_LIVES, MIN_STARTING_LIVES
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import PixelPos
from bitsweep.core.intent import Intent
from bitsweep.core.rng import GameRng, RngSnapshot
from bitsweep.domain.actors.actor import Actor
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.actors.player import Player
from bitsweep.domain.bonus import BonusItem
from bitsweep.domain.events import DomainEvent, GhostEaten
from bitsweep.domain.fright import FrightController
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.game_phases import GamePhase
from bitsweep.domain.ghost_house import GhostHouseSnapshot
from bitsweep.domain.levels import LevelSpec
from bitsweep.domain.maze import Maze
from bitsweep.domain.mode_controller import ModeTimerSnapshot
from bitsweep.domain.scoring import ScoreKeeper

# Serialised tick codes: a direction letter (or nothing) plus ``!`` for an
# invincibility toggle. Only these two intent fields change the game.
_DIRECTION_CODES: Final = {
    Direction.UP: "U",
    Direction.LEFT: "L",
    Direction.DOWN: "D",
    Direction.RIGHT: "R",
}
_CODE_DIRECTIONS: Final = {code: direction for direction, code in _DIRECTION_CODES.items()}
_INVINCIBLE_CODE: Final = "!"
_RUN_FIELDS: Final = 2  # [code, tick count]


@dataclass(frozen=True, slots=True)
class Recording:
    """A replayable game: the RNG seed, the starting lives and one intent per tick.

    The JSON form keeps only the gameplay fields of each intent (the direction and
    the invincibility toggle), so ``from_json(to_json(r)) == r`` holds only when no
    intent sets another field such as ``pause``, ``quit``, ``debug_toggle`` or
    ``mute_toggle``. ``PlayScene`` clears those fields before recording.

    Attributes:
        seed: The ``GameRng`` seed the recorded game used.
        intents: The intent passed to ``GameFlow.tick`` on each tick, in order.
        starting_lives: The lives the recorded game started with; recordings
            made before the setting existed use ``STARTING_LIVES``.
    """

    seed: int
    intents: tuple[Intent, ...]
    starting_lives: int = STARTING_LIVES

    @property
    def has_player_input(self) -> bool:
        """Return whether any tick asked for a direction (an untouched game is empty)."""
        return any(intent.direction is not None for intent in self.intents)

    def to_json(self) -> dict[str, object]:
        """Return the JSON form: seed, starting lives and run-length coded tick intents.

        Only the gameplay fields of each intent (direction, invincibility toggle) are kept.
        """
        codes: list[str] = []
        counts: list[int] = []
        for intent in self.intents:
            code = _encode(intent)
            if codes and codes[-1] == code:
                counts[-1] += 1
            else:
                codes.append(code)
                counts.append(1)
        runs = [[code, count] for code, count in zip(codes, counts, strict=True)]
        return {"seed": self.seed, "starting_lives": self.starting_lives, "intents": runs}

    @classmethod
    def from_json(cls, data: Mapping[str, object]) -> Recording:
        """Build a recording from ``to_json`` output.

        Raises:
            ValueError: If a field is missing or malformed, the starting lives are outside
                the range the settings allow, or the recording is longer than
                ``MAX_REPLAY_TICKS``.
        """
        seed, lives, runs = _header(data)
        return cls(seed, _decode_runs(runs), lives)


def _header(data: Mapping[str, object]) -> tuple[int, int, list[object]]:
    """Return the seed, starting lives and raw intent runs of recording JSON.

    Raises:
        ValueError: If a field is missing or has the wrong type, or the lives are out of range.
    """
    seed = data.get("seed")
    lives = data.get("starting_lives", STARTING_LIVES)
    runs = data.get("intents")
    if not _is_int(seed) or not _is_int(lives) or not isinstance(runs, list):
        msg = "recording needs an integer seed and starting_lives and an intents list"
        raise ValueError(msg)
    if not MIN_STARTING_LIVES <= lives <= MAX_STARTING_LIVES:
        msg = f"starting_lives must be {MIN_STARTING_LIVES} to {MAX_STARTING_LIVES}, got {lives}"
        raise ValueError(msg)
    return seed, lives, runs


def _decode_runs(runs: list[object]) -> tuple[Intent, ...]:
    """Expand ``[code, count]`` runs into one intent per tick.

    Raises:
        ValueError: If a run is malformed or the recording gets longer than ``MAX_REPLAY_TICKS``.
    """
    intents: list[Intent] = []
    for run in runs:
        code, count = _run_fields(run)
        # Check the length before expanding, so a corrupt count cannot exhaust memory.
        if len(intents) + count > MAX_REPLAY_TICKS:
            msg = f"intent run {run!r} makes the recording longer than {MAX_REPLAY_TICKS} ticks"
            raise ValueError(msg)
        intents.extend([_decode(code)] * count)
    return tuple(intents)


def _run_fields(run: object) -> tuple[str, int]:
    """Return the code and positive tick count of one intent run, or raise ``ValueError``."""
    if isinstance(run, list) and len(run) == _RUN_FIELDS:
        code, count = run
        if isinstance(code, str) and _is_int(count) and count >= 1:
            return code, count
    msg = f"invalid intent run {run!r}"
    raise ValueError(msg)


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _encode(intent: Intent) -> str:
    code = "" if intent.direction is None else _DIRECTION_CODES[intent.direction]
    return code + _INVINCIBLE_CODE if intent.invincible_toggle else code


def _decode(code: str) -> Intent:
    invincible = code.endswith(_INVINCIBLE_CODE)
    letter = code.removesuffix(_INVINCIBLE_CODE)
    if letter and letter not in _CODE_DIRECTIONS:
        msg = f"invalid intent code {code!r}"
        raise ValueError(msg)
    direction = _CODE_DIRECTIONS[letter] if letter else None
    return Intent(direction=direction, invincible_toggle=invincible)


class InputRecorder:
    """Collect the intents fed to a game, one per tick, into a ``Recording``."""

    def __init__(self, seed: int = RNG_SEED, starting_lives: int = STARTING_LIVES) -> None:
        """Start an empty recording.

        Args:
            seed: The seed of the ``GameRng`` the recorded game uses.
            starting_lives: The lives the recorded game starts with.
        """
        self.__seed = seed
        self.__starting_lives = starting_lives
        self.__intents: list[Intent] = []

    @property
    def tick_count(self) -> int:
        """Return how many ticks have been recorded."""
        return len(self.__intents)

    def record(self, intent: Intent) -> None:
        """Append the intent of the next tick.

        Args:
            intent: The intent the game receives on this tick.
        """
        self.__intents.append(intent)

    def recording(self) -> Recording:
        """Return the ticks recorded so far as an immutable recording."""
        return Recording(self.__seed, tuple(self.__intents), self.__starting_lives)


class InputReplayer:
    """Feed a recording into a fresh game, tick by tick."""

    def __init__(self, recording: Recording) -> None:
        """Prepare to replay ``recording``.

        Args:
            recording: The seed and per-tick intents to replay.
        """
        self.__recording = recording

    def new_game(self, maze: Maze, scores: ScoreKeeper | None = None) -> GameFlow:
        """Return a new game on ``maze`` with the recorded seed and starting lives.

        Args:
            maze: The maze the recorded game was played on.
            scores: The score keeper to use (its high score is kept); a new one when omitted.
        """
        return GameFlow(
            maze,
            GameRng(self.__recording.seed),
            scores,
            starting_lives=self.__recording.starting_lives,
        )

    @staticmethod
    def step(flow: GameFlow, intent: Intent) -> list[DomainEvent]:
        """Run one recorded tick: apply its invincibility toggle, then tick ``flow``.

        The order matches ``PlayScene``, which toggles before ticking.

        Args:
            flow: The game to advance.
            intent: The recorded intent of this tick.

        Returns:
            The tick's events.
        """
        if intent.invincible_toggle:
            flow.world.invincible = not flow.world.invincible
        return flow.tick(intent)


def world_state_hash(flow: GameFlow) -> str:
    """Return a SHA-256 hex digest of the game state of ``flow``.

    The digest covers every piece of state that can change how the game plays, or what it
    shows, on a later tick. Two games with equal digests therefore play out alike from then
    on when they get the same input. It covers:

    - the phase (kind, elapsed and total ticks, what it shows), the level number, the
      level's parameters and the maze layout;
    - the RNG's seed and position in its sequence;
    - score, high score, lives, the extra life and the ``invincible`` flag;
    - the scatter/chase schedule, the timer's progress through it and its pause, and the
      fright timer with its length and flashing window;
    - the ghost house (pellet limits, waiting ghosts, personal and global counters, idle
      timer and its limit) and the ghost combo since the last energizer;
    - the bonus item (kind, points, lifetime, points display, spawns this level);
    - the player (position, direction, sub-pixel movement, buffered turn, eating pause);
    - each ghost (position, direction, sub-pixel movement, state and what it remembers in
      the house, turn and planned direction, re-plan and reversal flags, Elroy suspension,
      house slot);
    - the remaining pellets.

    It leaves out the latest tick's collision results (``World.eaten_ghosts`` and
    ``World.is_player_caught``), which the next tick replaces before anything reads them,
    and the score keeper's ``starting_lives``, which only a new game uses.

    Args:
        flow: The game to hash.

    Returns:
        The digest of ``world_state_snapshot(flow)`` as 64 lowercase hex characters.
    """
    return hashlib.sha256(world_state_snapshot(flow).encode("utf-8")).hexdigest()


def world_state_snapshot(flow: GameFlow) -> str:
    """Return the canonical text of the game state that ``world_state_hash`` digests.

    The text is compact JSON with sorted keys. It holds only names, numbers, flags and
    lists in a fixed order, and floats as exact hex strings, so it depends on the state
    alone: not on object identity, memory addresses, set or dict order, or float printing.

    Args:
        flow: The game to describe.

    Returns:
        The JSON text.
    """
    world = flow.world
    state = {
        "phase": _phase(flow.phase),
        "level": world.level_number,
        "level_spec": _level_spec(world.level),
        "maze": _maze(world.maze),
        "rng": _rng(world.rng_snapshot()),
        "scores": _scores(world.scores),
        "invincible": world.invincible,
        "mode_timer": _mode_timer(world.mode_timer_snapshot()),
        "fright": _fright(world.fright),
        "ghost_house": _ghost_house(world.ghost_house_snapshot()),
        "ghost_combo": world.ghosts_eaten_since_energizer,
        "bonus": _bonus(world.bonus),
        "player": _player(world.player),
        "ghosts": {ghost_id.name: _ghost(ghost) for ghost_id, ghost in world.ghosts.items()},
        "pellets": sorted((tile.col, tile.row, kind.name) for tile, kind in world.pellets),
    }
    return json.dumps(state, sort_keys=True, separators=(",", ":"))


def _phase(phase: GamePhase) -> dict[str, object]:
    return {
        "kind": phase.kind.name,
        "elapsed_ticks": phase.elapsed_ticks,
        "duration_ticks": phase.duration_ticks,
        # Whether READY hides the actors for its first half shows only through these flags.
        "player_visible": phase.player_visible,
        "ghosts_visible": phase.ghosts_visible,
        "eaten_ghosts": [_ghost_eaten(event) for event in phase.eaten_ghosts],
    }


def _ghost_eaten(event: GhostEaten) -> list[object]:
    return [event.ghost.name, event.points, _position(event.position)]


def _level_spec(spec: LevelSpec) -> dict[str, object]:
    # Every field, so a new level parameter is covered too. Enum values have no JSON form, so
    # the bonus kind is written by name; a new enum field would fail loudly here, not silently.
    values: dict[str, object] = {field.name: getattr(spec, field.name) for field in fields(spec)}
    values["bonus_kind"] = spec.bonus_kind.name
    return values


def _maze(maze: Maze) -> dict[str, object]:
    return {
        "row_offset": maze.row_offset,
        "rows": ["".join(tile.value for tile in row) for row in maze.rows],
    }


def _rng(snapshot: RngSnapshot) -> dict[str, object]:
    return {"seed": snapshot.seed, "words": snapshot.words}


def _scores(scores: ScoreKeeper) -> dict[str, object]:
    return {
        "score": scores.score,
        "high_score": scores.high_score,
        "lives": scores.lives,
        "extra_life_awarded": scores.extra_life_awarded,
    }


def _mode_timer(snapshot: ModeTimerSnapshot) -> dict[str, object]:
    return {
        "schedule": [[phase.mode.name, phase.duration_ticks] for phase in snapshot.schedule],
        "phase_index": snapshot.phase_index,
        "elapsed_ticks": snapshot.elapsed_ticks,
        "paused": snapshot.paused,
    }


def _fright(fright: FrightController) -> dict[str, object]:
    return {
        "remaining_ticks": fright.remaining_ticks,
        "duration_ticks": fright.duration_ticks,
        "flash_ticks": fright.flash_ticks,
    }


def _ghost_house(snapshot: GhostHouseSnapshot) -> dict[str, object]:
    return {
        "level": snapshot.level,
        "idle_limit_ticks": snapshot.idle_limit_ticks,
        "waiting": [ghost.name for ghost in snapshot.waiting],
        "personal_counters": {ghost.name: count for ghost, count in snapshot.personal_counters},
        "global_counter": snapshot.global_counter,
        "idle_ticks": snapshot.idle_ticks,
    }


def _bonus(bonus: BonusItem) -> dict[str, object]:
    return {
        "kind": bonus.kind.name,
        "points": bonus.points,
        "remaining_ticks": bonus.remaining_ticks,
        "points_display_ticks": bonus.points_display_ticks,
        "spawned_at": bonus.spawned_at,
    }


def _player(player: Player) -> dict[str, object]:
    return {
        **_actor(player),
        "desired_direction": player.desired_direction.name,
        "eating_pause_ticks": player.eating_pause_ticks,
    }


def _ghost(ghost: Ghost) -> dict[str, object]:
    state = ghost.state
    return {
        **_actor(ghost),
        "state": type(state).__name__,
        "frightened": state.is_frightened,
        "remembers_mode_change": state.remembers_mode_change,
        "turn_direction": ghost.turn_direction.name,
        "planned_direction": ghost.planned_direction.name,
        "needs_plan": ghost.needs_plan,
        "reversal_pending": ghost.reversal_pending,
        "elroy_suspended": ghost.elroy_suspended,
        "house_slot": _position(ghost.house_slot),
    }


def _actor(actor: Actor) -> dict[str, object]:
    return {
        "position": _position(actor.position),
        "direction": actor.direction.name,
        "subpixel": _exact(actor.subpixel),
    }


def _position(position: PixelPos) -> list[int]:
    return [position.x, position.y]


def _exact(value: float) -> str:
    # Hex keeps every bit and reads the same on every platform. Adding 0.0 turns -0.0 into 0.0;
    # both move an actor alike.
    return (value + 0.0).hex()
