"""Determinism and replay: the same seed and per-tick inputs give the same game, including the
frightened ghosts' random turns.

Golden hash: ``GOLDEN_HASH`` is the state hash after ``scripted_intents()``
(3000 ticks of level 1 on the classic maze, seed ``RNG_SEED``). It must only
change when gameplay changes on purpose, or when ``world_state_hash`` starts to
cover different state. To update it, run
``uv run python -m tests.domain.test_replay``, paste the printed hash into
``GOLDEN_HASH`` and explain the change in the commit message. A change in what
the hash covers also needs a new ``REPLAY_FORMAT_VERSION``, with the old version
moved to ``REPLAY_UNVERIFIABLE_VERSIONS``: saved hashes of the old kind no
longer match.
"""

import json
import tracemalloc
from random import Random

import pytest

from bitsweep.config.constants import RNG_SEED, STARTING_LIVES
from bitsweep.config.settings import MAX_REPLAY_TICKS, MAX_STARTING_LIVES, MIN_STARTING_LIVES
from bitsweep.core.direction import Direction
from bitsweep.core.intent import Intent
from bitsweep.core.rng import GameRng
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.maze import Maze
from bitsweep.domain.replay import InputRecorder, Recording, world_state_hash
from bitsweep.domain.scoring import ScoreKeeper
from tests.support.intents import NO_INTENT
from tests.support.replay import feed_intents, replay_recording

GOLDEN_TICKS = 3000
GOLDEN_HASH = "d6df2cbe5517f977a5e20cc68ca2804ef5c46c09460d05f17ab71fe5187e96c6"
# The script presses a seeded random direction every 20 ticks. With these values the
# golden run loses two lives, eats two energizers (frightened ghosts use the game
# RNG) and spawns the first bonus item, and is still PLAYING at tick 3000.
_SCRIPT_SEED = 0
_TURN_EVERY = 20


def scripted_intents(ticks: int = GOLDEN_TICKS) -> tuple[Intent, ...]:
    """Return a fixed input script: a seeded random direction every ``_TURN_EVERY`` ticks."""
    script = Random(_SCRIPT_SEED)
    directions = list(Direction)
    return tuple(
        Intent(direction=script.choice(directions)) if tick % _TURN_EVERY == 0 else NO_INTENT
        for tick in range(ticks)
    )


def _recorded_game(intents: tuple[Intent, ...], seed: int = RNG_SEED) -> tuple[GameFlow, Recording]:
    """Play ``intents`` on a new game while recording them."""
    flow = GameFlow(Maze.classic(), GameRng(seed))
    recorder = InputRecorder(seed)
    for intent in intents:
        recorder.record(intent)
        flow.tick(intent)
    return flow, recorder.recording()


def test_recorder_keeps_one_intent_per_tick_in_order() -> None:
    intents = scripted_intents(100)
    recorder = InputRecorder(7)
    for intent in intents:
        recorder.record(intent)
    assert recorder.tick_count == 100
    assert recorder.recording() == Recording(7, intents)


def test_recording_is_a_snapshot() -> None:
    recorder = InputRecorder()
    recorder.record(NO_INTENT)
    before = recorder.recording()
    recorder.record(Intent(direction=Direction.LEFT))
    assert before.intents == (NO_INTENT,)


def test_replay_gives_identical_state_hash() -> None:
    """Same seed + same per-tick inputs => same state."""
    flow, recording = _recorded_game(scripted_intents(1500))
    replayed = replay_recording(recording, Maze.classic())
    assert world_state_hash(replayed) == world_state_hash(flow)


def test_hash_differs_when_input_differs() -> None:
    flow, _ = _recorded_game(scripted_intents(600))
    other, _ = _recorded_game((Intent(direction=Direction.RIGHT), *scripted_intents(599)[1:]))
    assert world_state_hash(other) != world_state_hash(flow)


def test_hash_differs_after_one_more_tick() -> None:
    flow, _ = _recorded_game(scripted_intents(600))
    before = world_state_hash(flow)
    flow.tick(NO_INTENT)
    assert world_state_hash(flow) != before


def test_feed_continues_an_existing_game() -> None:
    intents = scripted_intents(800)
    whole, _ = _recorded_game(intents)
    split, _ = _recorded_game(intents[:300])
    feed_intents(split, intents[300:])
    assert world_state_hash(split) == world_state_hash(whole)


def test_recording_carries_the_starting_lives() -> None:
    """A recording replays with the lives its game started with."""
    assert Recording(RNG_SEED, ()).starting_lives == STARTING_LIVES  # older recordings
    recorder = InputRecorder(RNG_SEED, starting_lives=5)
    recorder.record(NO_INTENT)
    recording = recorder.recording()
    assert recording == Recording(RNG_SEED, (NO_INTENT,), 5)
    assert replay_recording(recording, Maze.classic()).world.scores.lives == 5


def test_json_round_trip_keeps_gameplay_fields_and_run_length_codes() -> None:
    """The saved form survives JSON and replays to the same state."""
    intents = (
        NO_INTENT,
        NO_INTENT,
        Intent(direction=Direction.LEFT, debug_toggle=True, mute_toggle=True),
        Intent(direction=Direction.LEFT),
        Intent(invincible_toggle=True),
        *scripted_intents(400),
    )
    recording = Recording(42, intents, 2)
    data = json.loads(json.dumps(recording.to_json()))
    assert data["intents"][:3] == [["", 2], ["L", 2], ["!", 1]]
    loaded = Recording.from_json(data)
    assert loaded.seed == 42
    assert loaded.starting_lives == 2
    assert loaded.intents[2] == Intent(direction=Direction.LEFT)  # debug/mute dropped
    first = replay_recording(recording, Maze.classic())
    second = replay_recording(loaded, Maze.classic())
    assert world_state_hash(second) == world_state_hash(first)


@pytest.mark.parametrize(
    "data",
    [
        {"intents": []},
        {"seed": "1", "intents": []},
        {"seed": 1, "intents": "U"},
        {"seed": 1, "intents": [["X", 1]]},
        {"seed": 1, "intents": [["U", 0]]},
        {"seed": 1, "intents": [["U", True]]},
        {"seed": 1, "intents": [["U"]]},
    ],
)
def test_from_json_rejects_malformed_data(data: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"."):
        Recording.from_json(data)


@pytest.mark.parametrize(
    "runs",
    [
        [["L", 10**12]],
        [["L", 10**20]],
        [["L", MAX_REPLAY_TICKS + 1]],
        [["U", -1]],
        [["U", 0]],
        [["U", 1.5]],
    ],
)
def test_run_counts_must_be_positive_and_within_the_replay_length_limit(
    runs: list[list[object]],
) -> None:
    """A corrupt count is rejected before any intents are expanded into memory."""
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="intent run"):
            Recording.from_json({"seed": 1, "intents": runs})
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 1_000_000


def test_the_replay_length_limit_counts_all_runs() -> None:
    with pytest.raises(ValueError, match="longer than"):
        Recording.from_json({"seed": 1, "intents": [["L", MAX_REPLAY_TICKS], ["", 1]]})


def test_a_recording_at_the_replay_length_limit_loads() -> None:
    loaded = Recording.from_json({"seed": 1, "intents": [["L", MAX_REPLAY_TICKS - 1], ["", 1]]})
    assert len(loaded.intents) == MAX_REPLAY_TICKS


@pytest.mark.parametrize("lives", [MIN_STARTING_LIVES - 1, -5, MAX_STARTING_LIVES + 1, 10**6])
def test_starting_lives_outside_the_setting_range_are_rejected(lives: int) -> None:
    with pytest.raises(ValueError, match="starting_lives"):
        Recording.from_json({"seed": 1, "starting_lives": lives, "intents": []})


@pytest.mark.parametrize("lives", [MIN_STARTING_LIVES, MAX_STARTING_LIVES])
def test_starting_lives_at_the_setting_bounds_load(lives: int) -> None:
    loaded = Recording.from_json({"seed": 1, "starting_lives": lives, "intents": [["U", 2]]})
    assert loaded == Recording(1, (Intent(direction=Direction.UP),) * 2, lives)


def test_has_player_input_needs_a_direction() -> None:
    assert not Recording(1, (NO_INTENT, Intent(invincible_toggle=True))).has_player_input
    assert Recording(1, (NO_INTENT, Intent(direction=Direction.UP))).has_player_input


def test_replayer_applies_the_invincibility_toggle_before_the_tick() -> None:
    """F2 (invincibility) changes the game, so a replay repeats it the way PlayScene does."""
    recording = Recording(RNG_SEED, (Intent(invincible_toggle=True), NO_INTENT))
    assert replay_recording(recording, Maze.classic()).world.invincible


def test_replay_keeps_the_given_score_keepers_high_score() -> None:
    recording = Recording(RNG_SEED, scripted_intents(50), 4)
    flow = replay_recording(recording, Maze.classic(), ScoreKeeper(high_score=9990))
    assert flow.world.scores.high_score == 9990
    assert flow.world.scores.lives == 4


def test_golden_scripted_run_matches_stored_hash() -> None:
    """A scripted 3000-tick level-1 run; see the module docstring to update the hash."""
    flow = replay_recording(Recording(RNG_SEED, scripted_intents()), Maze.classic())
    actual = world_state_hash(flow)
    assert actual == GOLDEN_HASH, f"golden hash changed: {actual} (see module docstring)"


if __name__ == "__main__":
    _flow = replay_recording(Recording(RNG_SEED, scripted_intents()), Maze.classic())
    print(world_state_hash(_flow))
