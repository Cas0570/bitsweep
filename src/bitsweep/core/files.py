"""Crash-safe file writes shared by the settings, replay and high score stores."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Final

TEMP_SUFFIX: Final = ".tmp"  # the temporary file is <name>.tmp next to the target


def atomic_write_text(path: Path, text: str, encoding: str) -> None:
    """Replace ``path`` with ``text`` so it is never left half-written.

    The text goes to a temporary file in the same folder, is flushed to disk, and is
    then renamed over ``path`` in one step. If anything fails, ``path`` keeps its old
    content (or stays missing) and the temporary file is removed. Missing parent
    folders are created first.

    Args:
        path: The file to write.
        text: The full new content.
        encoding: The text encoding, e.g. ``"utf-8"``.

    Raises:
        OSError: If the folder cannot be created or the file cannot be written or renamed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + TEMP_SUFFIX)
    try:
        with temp.open("w", encoding=encoding) as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        temp.replace(path)
    except BaseException:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise
