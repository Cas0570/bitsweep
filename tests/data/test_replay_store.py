"""Saved replay files."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from pacman.config import settings
from pacman.config.constants import RNG_SEED
from pacman.core.direction import Direction
from pacman.core.intent import Intent
from pacman.data.replay_store import ReplayStore, SavedReplay
from pacman.domain.maze import Maze
from pacman.domain.replay import Recording, world_state_hash
from pacman.domain.scoring import ScoreKeeper
from tests.domain.test_replay import scripted_intents
from tests.support.files import fail_writes_halfway
from tests.support.intents import NO_INTENT
from tests.support.replay import replay_recording

_START = datetime(2026, 12, 8, 14, 3, 0, tzinfo=UTC)


def _replay(minutes: int = 0, score: int = 100) -> SavedReplay:
    recording = Recording(RNG_SEED, (NO_INTENT, Intent(direction=Direction.LEFT)), 2)
    return SavedReplay(recording, _START + timedelta(minutes=minutes), score, 1, "abc")


def test_default_folder_is_the_user_data_replay_folder() -> None:
    assert ReplayStore().directory == settings.REPLAY_DIR


def test_missing_folder_lists_nothing(tmp_path: Path) -> None:
    assert ReplayStore(tmp_path / "none").list_all() == ()


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path)
    replay = _replay()
    path = store.save(replay)
    assert path is not None
    assert path.parent == tmp_path
    loaded = store.load(path)
    assert loaded is not None
    assert loaded == SavedReplay(
        replay.recording, replay.created, replay.score, replay.level, replay.state_hash, 0, path
    )


def test_loaded_replay_reproduces_the_saved_hash(tmp_path: Path) -> None:
    """A saved game replays to the hash stored with it."""
    recording = Recording(RNG_SEED, scripted_intents(1200), 4)
    played = replay_recording(recording, Maze.classic(), ScoreKeeper(high_score=5000))
    store = ReplayStore(tmp_path)
    store.save(
        SavedReplay(
            recording,
            _START,
            played.world.scores.score,
            played.world.level_number,
            world_state_hash(played),
            5000,
        )
    )
    (loaded,) = store.list_all()
    replayed = replay_recording(
        loaded.recording, Maze.classic(), ScoreKeeper(high_score=loaded.start_high_score)
    )
    assert loaded.recording.starting_lives == 4
    assert world_state_hash(replayed) == loaded.state_hash


def test_list_is_newest_first(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path)
    for minutes in (5, 1, 9):
        store.save(_replay(minutes, score=minutes))
    assert [replay.score for replay in store.list_all()] == [9, 5, 1]


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        json.dumps({"version": 1, "created": "2026-12-08T10:00:00+00:00", "score": 1, "level": 1}),
        json.dumps(
            {
                "version": 1,
                "created": "yesterday",
                "score": 1,
                "level": 1,
                "state_hash": "x",
                "seed": 1,
                "intents": [],
            }
        ),
        json.dumps(
            {
                "version": 1,
                "created": "2026-12-08T10:00:00+00:00",
                "score": "1",
                "level": 1,
                "state_hash": "x",
                "seed": 1,
                "intents": [],
            }
        ),
    ],
)
def test_corrupt_files_are_skipped_and_logged(
    tmp_path: Path, content: str, caplog: pytest.LogCaptureFixture
) -> None:
    store = ReplayStore(tmp_path)
    store.save(_replay())
    (tmp_path / "broken.json").write_text(content, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        replays = store.list_all()
    assert len(replays) == 1
    assert "broken.json" in caplog.text


def test_a_too_deeply_nested_file_is_skipped_and_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # The JSON parser gives up on very deep nesting; that is a corrupt file, not a crash.
    store = ReplayStore(tmp_path)
    store.save(_replay())
    (tmp_path / "deep.json").write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert len(store.list_all()) == 1
    assert "deep.json" in caplog.text


def test_a_replay_without_a_version_is_reported_as_an_unsupported_version() -> None:
    data = _replay().to_json()
    del data["version"]
    with pytest.raises(ValueError, match="unsupported replay format version None"):
        SavedReplay.from_json(data)


def test_saving_past_the_cap_deletes_the_oldest(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path, cap=3)
    for minutes in range(5):
        store.save(_replay(minutes, score=minutes))
    assert [replay.score for replay in store.list_all()] == [4, 3, 2]
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_default_cap_is_a_named_constant() -> None:
    assert settings.MAX_REPLAYS == 50


def test_write_failure_is_logged_not_raised(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert ReplayStore(blocker / "replays").save(_replay()) is None
    assert "Cannot save replay" in caplog.text


def test_failed_write_leaves_no_partial_or_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A crash or full disk mid-write must not leave a cut-short replay behind."""
    store = ReplayStore(tmp_path)
    kept = store.save(_replay())
    assert kept is not None
    before = kept.read_bytes()
    fail_writes_halfway(monkeypatch)
    with caplog.at_level(logging.WARNING):
        assert store.save(_replay(minutes=1)) is None
        assert store.save(_replay()) is None  # the same file name as the kept replay
    monkeypatch.undo()
    assert "Cannot save replay" in caplog.text
    assert kept.read_bytes() == before
    assert sorted(entry.name for entry in tmp_path.iterdir()) == [kept.name]


def _replay_json(**overrides: object) -> str:
    data = {**_replay().to_json(), **overrides}
    return json.dumps(data)


def test_naive_created_is_skipped_and_saving_still_works(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A created time without a UTC offset cannot be ordered against the others."""
    store = ReplayStore(tmp_path)
    store.save(_replay())
    (tmp_path / "naive.json").write_text(
        _replay_json(created="2026-12-08T10:00:00"), encoding="utf-8"
    )
    with caplog.at_level(logging.WARNING):
        replays = store.list_all()
    assert [replay.created for replay in replays] == [_START]
    assert "naive.json" in caplog.text
    assert store.save(_replay(minutes=1)) is not None
    assert len(store.list_all()) == 2


def test_a_naive_created_time_is_saved_with_the_local_offset(tmp_path: Path) -> None:
    store = ReplayStore(tmp_path)
    naive = datetime(2026, 12, 8, 14, 3, 0)
    path = store.save(SavedReplay(_replay().recording, naive, 1, 1, "abc"))
    assert path is not None
    loaded = store.load(path)
    assert loaded is not None
    assert loaded.created == naive.astimezone()


@pytest.mark.parametrize(
    "overrides",
    [
        {"score": -1},
        {"start_high_score": -1},
        {"level": 0},
        {"level": -3},
        {"version": 2},
        {"version": None},
        {"starting_lives": 0},
        {"starting_lives": 10**6},
        {"intents": [["L", 10**12]]},
        {"intents": [["L", 10**20]]},
        {"intents": [["L", 0]]},
        {"intents": [["L", -1]]},
    ],
)
def test_out_of_range_replays_are_skipped_and_saving_still_works(
    tmp_path: Path, overrides: dict[str, object], caplog: pytest.LogCaptureFixture
) -> None:
    store = ReplayStore(tmp_path)
    (tmp_path / "bad.json").write_text(_replay_json(**overrides), encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert store.load(tmp_path / "bad.json") is None
        assert store.list_all() == ()
    assert "bad.json" in caplog.text
    assert store.save(_replay()) is not None
    assert [replay.score for replay in store.list_all()] == [100]


def test_a_replay_without_a_version_is_skipped(tmp_path: Path) -> None:
    data = _replay().to_json()
    del data["version"]
    (tmp_path / "old.json").write_text(json.dumps(data), encoding="utf-8")
    assert ReplayStore(tmp_path).list_all() == ()


def test_a_valid_replay_file_still_loads(tmp_path: Path) -> None:
    (tmp_path / "good.json").write_text(_replay_json(), encoding="utf-8")
    (loaded,) = ReplayStore(tmp_path).list_all()
    assert loaded.recording == _replay().recording
    assert (loaded.score, loaded.level, loaded.start_high_score) == (100, 1, 0)
