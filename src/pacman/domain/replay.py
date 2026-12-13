"""Record and replay per-tick input, and hash the game state."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, TypeGuard

from pacman.config.constants import RNG_SEED, STARTING_LIVES
from pacman.config.settings import MAX_REPLAY_TICKS, MAX_STARTING_LIVES, MIN_STARTING_LIVES
from pacman.core.direction import Direction
from pacman.core.intent import Intent
from pacman.core.rng import GameRng
from pacman.domain.events import DomainEvent
from pacman.domain.game_flow import GameFlow
from pacman.domain.maze import Maze
from pacman.domain.scoring import ScoreKeeper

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
    """Return a SHA-256 hex digest of the gameplay state of ``flow``.

    The digest covers the visible state: the phase and its elapsed ticks, level,
    scatter/chase mode, score keeper, player position and direction, ghosts (in
    processing order: position, direction, state, planned direction, pending
    reversal), fright timer, bonus item and the remaining pellets. It leaves out
    hidden state that can still change how the game plays on, such as the player's
    buffered direction, the ghost-house counters and idle timer, the mode timer's
    progress, the RNG position and the ``invincible`` flag. Equal hashes therefore
    do not prove that two games will keep playing out alike.

    Args:
        flow: The game to hash.

    Returns:
        The digest as 64 lowercase hex characters.
    """
    return hashlib.sha256(_snapshot(flow).encode("utf-8")).hexdigest()


def _snapshot(flow: GameFlow) -> str:
    """Return a canonical text form of the state that ``world_state_hash`` covers."""
    world = flow.world
    phase = flow.phase
    scores = world.scores
    player = world.player
    fright = world.fright
    bonus = world.bonus
    lines = [
        f"phase {phase.kind.name} {phase.elapsed_ticks}",
        f"level {world.level_number} mode {world.mode.name}",
        f"score {scores.score} high {scores.high_score} lives {scores.lives}"
        f" extra {scores.extra_life_awarded}",
        f"player {player.position.x},{player.position.y} {player.direction.name}",
        f"fright {fright.is_active} {fright.remaining_ticks}",
        f"bonus {bonus.is_active} {bonus.remaining_ticks} {bonus.shown_points}",
    ]
    for ghost_id, ghost in world.ghosts.items():
        lines.append(
            f"ghost {ghost_id.name} {ghost.position.x},{ghost.position.y}"
            f" {ghost.direction.name} {type(ghost.state).__name__}"
            f" {ghost.planned_direction.name} {ghost.reversal_pending}"
        )
    pellets = sorted((tile.col, tile.row, kind.name) for tile, kind in world.pellets)
    lines.append(f"pellets {pellets}")
    return "\n".join(lines)
