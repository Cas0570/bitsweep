"""Run the game in a browser page (built with pygbag) and keep the user data between visits.

In a browser, files live in memory and are gone when the page reloads. ``FolderMirror``
copies the user data folder (settings, high score and replays) into the page's
``localStorage`` while the game runs, and writes it back into the folder before the game
starts, so the game itself reads and writes its files as it does on a desktop.
"""

from __future__ import annotations

import base64
import json
import logging
import platform
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Final, Protocol

from bitsweep.app import App
from bitsweep.config import settings
from bitsweep.config.settings import (
    BROWSER_STORAGE_PREFIX,
    BROWSER_SYNC_FRAMES,
    USER_THEMES_FOLDER,
)
from bitsweep.core.files import TEMP_SUFFIX

_LOG = logging.getLogger(__name__)

_INDEX_KEY: Final = "index"  # the stored list of files, after the prefix
_FILE_KEY: Final = "file:"  # a stored file's key: prefix, this, then its path in the folder


class KeyValueStore(Protocol):
    """The part of the browser's ``localStorage`` the mirror uses."""

    def getItem(self, key: str) -> str | None:  # noqa: N802 - the browser's own method name
        """Return the value stored under ``key``, or ``None``."""
        ...

    def setItem(self, key: str, value: str) -> None:  # noqa: N802
        """Store ``value`` under ``key``."""
        ...

    def removeItem(self, key: str) -> None:  # noqa: N802
        """Forget ``key``."""
        ...


class FolderMirror:
    """Keep a copy of a folder's files in a key-value store and bring them back.

    Files are stored as base64 text, one key each, plus an index of their paths. Temporary
    files from interrupted writes and the user themes folder are left out: a browser build
    only plays the themes it ships with.
    """

    def __init__(
        self,
        folder: Path,
        store: KeyValueStore,
        *,
        prefix: str = BROWSER_STORAGE_PREFIX,
        every: int = BROWSER_SYNC_FRAMES,
    ) -> None:
        """Mirror ``folder`` into ``store``.

        Args:
            folder: The folder to copy, usually the user data folder.
            store: Where the copy lives, usually the page's ``localStorage``.
            prefix: Put before every key, so other data in the store is left alone.
            every: ``after_frame`` saves on every this-many-th call.
        """
        self._folder = folder
        self._store = store
        self._prefix = prefix
        self._every = max(1, every)
        self._frames = 0
        self._seen: dict[str, tuple[int, int]] = {}  # path -> (size, mtime_ns) last saved
        self._failed = False  # a failed save is logged once, not on every frame

    def restore(self) -> int:
        """Write the stored files into the folder and return how many were written.

        Paths that would leave the folder, and values that are not valid base64, are skipped.
        """
        written = 0
        for name in self._stored_names():
            target = self._target(name)
            value = self._store.getItem(self._file_key(name))
            if target is None or not isinstance(value, str):
                continue
            try:
                data = base64.b64decode(value, validate=True)
            except ValueError:  # binascii.Error, a ValueError
                _LOG.warning("Skipping stored file %r: it is not valid base64", name)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            stat = target.stat()
            self._seen[name] = (stat.st_size, stat.st_mtime_ns)
            written += 1
        return written

    def save(self) -> None:
        """Store every file that changed since the last save and forget deleted ones."""
        try:
            current = self._files()
            for name, (path, signature) in current.items():
                if self._seen.get(name) != signature:
                    encoded = base64.b64encode(path.read_bytes()).decode("utf-8")
                    self._store.setItem(self._file_key(name), encoded)
                    self._seen[name] = signature
            for name in set(self._seen) - set(current):
                self._store.removeItem(self._file_key(name))
                del self._seen[name]
            self._store.setItem(self._prefix + _INDEX_KEY, json.dumps(sorted(current)))
        # The store is the browser's: a full quota or a blocked storage raises a JavaScript
        # error whose Python type depends on the runtime. The game goes on without saving.
        except Exception as exc:
            if not self._failed:
                _LOG.warning("Cannot keep the user data in the browser: %s", exc)
            self._failed = True
        else:
            self._failed = False

    def after_frame(self) -> None:
        """Save on every ``every``-th call; pass this to ``App.run_in_browser``."""
        self._frames += 1
        if self._frames >= self._every:
            self._frames = 0
            self.save()

    def _files(self) -> dict[str, tuple[Path, tuple[int, int]]]:
        """Return the folder's files to keep, by their path inside the folder."""
        files: dict[str, tuple[Path, tuple[int, int]]] = {}
        if not self._folder.is_dir():
            return files
        for path in sorted(self._folder.rglob("*")):
            if not path.is_file() or path.name.endswith(TEMP_SUFFIX):
                continue
            if path.is_relative_to(self._folder / USER_THEMES_FOLDER):
                continue
            stat = path.stat()
            name = path.relative_to(self._folder).as_posix()
            files[name] = (path, (stat.st_size, stat.st_mtime_ns))
        return files

    def _stored_names(self) -> list[str]:
        raw = self._store.getItem(self._prefix + _INDEX_KEY)
        if not isinstance(raw, str):
            return []
        try:
            names = json.loads(raw)
        except ValueError:
            return []
        if not isinstance(names, list):
            return []
        return [name for name in names if isinstance(name, str)]

    def _target(self, name: str) -> Path | None:
        """Return where the stored file ``name`` goes, or ``None`` if it would leave the folder."""
        relative = PurePosixPath(name)
        if relative.is_absolute() or not relative.parts or ".." in relative.parts:
            return None
        return self._folder.joinpath(*relative.parts)

    def _file_key(self, name: str) -> str:
        return f"{self._prefix}{_FILE_KEY}{name}"


def local_storage() -> KeyValueStore | None:
    """Return the page's ``localStorage`` under pygbag, or ``None`` anywhere else."""
    # pygbag adds ``window`` to the ``platform`` module in the browser; elsewhere it is absent.
    window = getattr(platform, "window", None)
    store: KeyValueStore | None = getattr(window, "localStorage", None)
    return store


async def main(
    store_factory: Callable[[], KeyValueStore | None] = local_storage,
    app_factory: Callable[[], App] = lambda: App(audio=True, browser=True),
    folder: Path | None = None,
) -> None:
    """Restore the saved user data, then run the game until the page closes.

    Args:
        store_factory: Returns the store that keeps the user data, or ``None`` to keep
            nothing (the data then lasts until the page reloads).
        app_factory: Builds the game; called after the data is restored.
        folder: The folder to keep; the user data folder when left out.
    """
    store = store_factory()
    folder = settings.DATA_DIR if folder is None else folder
    mirror = None if store is None else FolderMirror(folder, store)
    if mirror is not None:
        mirror.restore()
    app = app_factory()
    if mirror is None:
        await app.run_in_browser()
        return
    try:
        await app.run_in_browser(after_frame=mirror.after_frame)
    finally:
        mirror.save()
