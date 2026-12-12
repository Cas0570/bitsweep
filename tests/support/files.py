"""A fake full disk for tests of file writes."""

from __future__ import annotations

from pathlib import Path
from types import TracebackType
from typing import IO, Any

import pytest


class _HalfWriter:
    """A file whose ``write`` stores half the text and then fails like a full disk."""

    def __init__(self, file: IO[Any]) -> None:
        self._file = file

    def __enter__(self) -> _HalfWriter:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._file.close()

    def write(self, text: str) -> int:
        self._file.write(text[: len(text) // 2])
        self._file.flush()
        raise OSError("disk full")


def fail_writes_halfway(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every file opened for writing keep half the text written, then raise ``OSError``."""
    real_open = Path.open

    def half_open(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        file = real_open(self, mode, *args, **kwargs)
        return _HalfWriter(file) if "w" in mode else file

    monkeypatch.setattr(Path, "open", half_open)
