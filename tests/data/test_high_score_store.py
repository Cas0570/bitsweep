"""The persistent, hand-edit-proof high score file."""

import logging
from pathlib import Path

import pytest

from bitsweep.config import settings
from bitsweep.data.high_score_store import (
    HIGH_SCORE_FORMAT_VERSION,
    RECORD_BYTES,
    SALT_BYTES,
    HighScoreStore,
    decode_high_score,
    encode_high_score,
)

_SCORES = (0, 7, 10, 50, 1230, 9990, 33330, 999_990, 3_333_360)


def _store(tmp_path: Path) -> HighScoreStore:
    return HighScoreStore(tmp_path / "high_score.dat")


def test_default_file_sits_next_to_the_settings() -> None:
    assert HighScoreStore().path == settings.HIGH_SCORE_PATH  # redirected by conftest


def test_round_trip(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for score in _SCORES:
        assert store.save(score)
        assert store.load() == score


def test_missing_file_is_zero_and_not_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = _store(tmp_path)
    with caplog.at_level(logging.WARNING):
        assert store.load() == 0
    assert not caplog.records
    assert not store.bad_path.exists()


def test_file_holds_no_digits_and_every_save_differs(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for score in _SCORES:
        store.save(score)
        first = store.path.read_bytes()
        store.save(score)
        second = store.path.read_bytes()
        assert str(score).encode() not in first
        assert not any(chr(byte).isdigit() for byte in first)
        assert first != second  # a fresh random salt per save


def test_same_salt_gives_same_text_and_different_scores_differ() -> None:
    salt = bytes(range(SALT_BYTES))
    assert encode_high_score(1230, salt) == encode_high_score(1230, salt)
    assert encode_high_score(1230, salt) != encode_high_score(1240, salt)


def test_changing_any_single_character_is_detected(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.save(33330)
    original = store.path.read_text(encoding="ascii")
    assert len(original) == 2 * RECORD_BYTES
    for index, char in enumerate(original):
        for replacement in {"a", "p", "z", "0", "9"} - {char}:
            edited = original[:index] + replacement + original[index + 1 :]
            store.path.write_text(edited, encoding="ascii")
            assert store.load() == 0, (index, replacement)
            assert store.bad_path.read_text(encoding="ascii") == edited


@pytest.mark.parametrize("cut", [0, 1, 2, 60, 2 * RECORD_BYTES - 2, 2 * RECORD_BYTES - 1])
def test_truncated_or_empty_file_is_rejected(tmp_path: Path, cut: int) -> None:
    store = _store(tmp_path)
    store.save(1230)
    store.path.write_text(store.path.read_text(encoding="ascii")[:cut], encoding="ascii")
    assert store.load() == 0
    assert store.bad_path.exists()


def test_extended_or_binary_file_is_rejected(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.save(1230)
    store.path.write_text(store.path.read_text(encoding="ascii") + "ab", encoding="ascii")
    assert store.load() == 0
    store.path.write_bytes(b"\xff" * (2 * RECORD_BYTES))
    assert store.load() == 0


def test_plain_number_written_by_hand_is_rejected(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.path.write_text("999999\n", encoding="ascii")
    assert store.load() == 0


def test_wrong_version_is_rejected_even_with_a_valid_mac(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "bitsweep.data.high_score_store.HIGH_SCORE_FORMAT_VERSION", HIGH_SCORE_FORMAT_VERSION + 1
    )
    text = encode_high_score(1230, bytes(SALT_BYTES))
    monkeypatch.undo()
    with pytest.raises(ValueError, match="version"):
        decode_high_score(text)
    store = _store(tmp_path)
    store.path.write_text(text, encoding="ascii")
    assert store.load() == 0


def test_bad_file_is_logged_once_moved_aside_and_only_the_latest_kept(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = _store(tmp_path)
    store.path.write_text("first edit", encoding="ascii")
    with caplog.at_level(logging.WARNING):
        assert store.load() == 0
    assert len(caplog.records) == 1
    assert not store.path.exists()
    assert store.bad_path.read_text(encoding="ascii") == "first edit"
    assert store.load() == 0  # nothing left to reject
    store.path.write_text("second edit", encoding="ascii")
    assert store.load() == 0
    assert store.bad_path.read_text(encoding="ascii") == "second edit"
    assert store.save(500)
    assert store.load() == 500


def test_bad_file_that_cannot_be_moved_aside_still_reads_as_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    store = _store(tmp_path)
    store.path.write_text("edited", encoding="ascii")

    def refuse(self: Path, target: Path) -> Path:
        raise OSError("read-only folder")

    monkeypatch.setattr(Path, "replace", refuse)
    with caplog.at_level(logging.WARNING):
        assert store.load() == 0
    assert "Cannot move" in caplog.text
    assert store.path.read_text(encoding="ascii") == "edited"


def test_read_error_is_logged_once_and_keeps_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    store = _store(tmp_path)
    store.save(1230)
    before = store.path.read_bytes()
    real_read_text = Path.read_text

    def locked(self: Path, encoding: str | None = None, errors: str | None = None) -> str:
        if self == store.path:
            raise PermissionError(13, "Permission denied", str(self))
        return real_read_text(self, encoding, errors)

    monkeypatch.setattr(Path, "read_text", locked)
    with caplog.at_level(logging.WARNING):
        assert store.load() == 0
    monkeypatch.undo()
    assert len(caplog.records) == 1
    assert store.path.read_bytes() == before
    assert not store.bad_path.exists()
    assert store.load() == 1230  # the score is back once the file can be read


def test_directory_at_the_path_is_logged_and_left_alone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = _store(tmp_path)
    store.path.mkdir()
    with caplog.at_level(logging.WARNING):
        assert store.load() == 0
    assert len(caplog.records) == 1
    assert store.path.is_dir()
    assert not store.bad_path.exists()


def test_atomic_write_leaves_no_temp_file(tmp_path: Path) -> None:
    store = HighScoreStore(tmp_path / "new" / "high_score.dat")
    assert store.save(1230)
    assert sorted(path.name for path in store.path.parent.iterdir()) == ["high_score.dat"]


def test_write_failure_is_logged_not_raised(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="ascii")
    store = HighScoreStore(blocker / "high_score.dat")  # parent is a file
    with caplog.at_level(logging.WARNING):
        assert not store.save(1230)
    assert caplog.records


def test_failed_rename_keeps_the_old_file_and_removes_the_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _store(tmp_path)
    store.save(100)
    before = store.path.read_bytes()

    def refuse(self: Path, target: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", refuse)
    assert not store.save(200)
    monkeypatch.undo()
    assert store.path.read_bytes() == before
    assert sorted(path.name for path in tmp_path.iterdir()) == ["high_score.dat"]


def test_invalid_scores_are_refused() -> None:
    with pytest.raises(ValueError, match="outside"):
        encode_high_score(-1, bytes(SALT_BYTES))
    with pytest.raises(ValueError, match="outside"):
        encode_high_score(2**64, bytes(SALT_BYTES))
    with pytest.raises(ValueError, match="salt"):
        encode_high_score(1, b"short")
