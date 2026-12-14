"""Atomic text file writes."""

from __future__ import annotations

from pathlib import Path

import pytest

from bitsweep.core.files import atomic_write_text
from tests.support.files import fail_writes_halfway


def test_writes_the_text_and_creates_missing_folders(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "file.txt"
    atomic_write_text(path, "héllo\n", "utf-8")
    assert path.read_text(encoding="utf-8") == "héllo\n"
    assert sorted(entry.name for entry in path.parent.iterdir()) == ["file.txt"]


def test_replaces_an_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("a much longer old content", encoding="ascii")
    atomic_write_text(path, "new", "ascii")
    assert path.read_text(encoding="ascii") == "new"


def test_failed_write_keeps_the_old_file_and_removes_the_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "file.txt"
    path.write_text("old", encoding="ascii")
    fail_writes_halfway(monkeypatch)
    with pytest.raises(OSError, match="disk full"):
        atomic_write_text(path, "brand new text", "ascii")
    monkeypatch.undo()
    assert path.read_text(encoding="ascii") == "old"
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["file.txt"]


def test_failed_write_of_a_new_file_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_writes_halfway(monkeypatch)
    with pytest.raises(OSError, match="disk full"):
        atomic_write_text(tmp_path / "file.txt", "brand new text", "ascii")
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []


def test_failed_rename_keeps_the_old_file_and_removes_the_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "file.txt"
    path.write_text("old", encoding="ascii")

    def refuse(self: Path, target: Path) -> Path:
        raise OSError("rename refused")

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(OSError, match="rename refused"):
        atomic_write_text(path, "new", "ascii")
    monkeypatch.undo()
    assert path.read_text(encoding="ascii") == "old"
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["file.txt"]


def test_an_interrupt_mid_write_also_removes_the_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(fd: int) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("bitsweep.core.files.os.fsync", interrupt)
    with pytest.raises(KeyboardInterrupt):
        atomic_write_text(tmp_path / "file.txt", "text", "ascii")
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []


def test_a_file_where_the_folder_should_be_raises(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="ascii")
    with pytest.raises(OSError):
        atomic_write_text(blocker / "file.txt", "text", "ascii")
