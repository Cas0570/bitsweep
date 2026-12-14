"""Saved replays: one JSON file per finished or abandoned game."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from bitsweep.config import settings
from bitsweep.config.constants import (
    REPLAY_FORMAT_VERSION,
    REPLAY_UNVERIFIABLE_VERSIONS,
    REPLAY_VERIFIABLE_VERSIONS,
)
from bitsweep.core.files import atomic_write_text
from bitsweep.domain.replay import Recording

_LOG = logging.getLogger(__name__)

_SUFFIX: Final = ".json"
_FILE_TIME_FORMAT: Final = "%Y%m%d-%H%M%S-%f"


@dataclass(frozen=True, slots=True)
class SavedReplay:
    """A recorded game with what the replay list shows and what playback verifies.

    Attributes:
        recording: Seed, starting lives and per-tick intents.
        created: When the game was saved (local time). It is stored with its UTC offset; a
            naive time is saved with the local offset, and a file without one is rejected.
        score: The final score.
        level: The level the game ended on.
        state_hash: ``world_state_hash`` after the last recorded tick, as the format version
            computed it.
        start_high_score: The session high score when the game started (the hash covers it).
        path: The file it was loaded from or saved to; ``None`` before saving.
        format_version: The replay file format; ``REPLAY_FORMAT_VERSION`` for a new game.
            Older formats still play back but cannot be verified (see ``verifiable``).

    Raises:
        ValueError: If ``format_version`` is not a version this game can load.
    """

    recording: Recording
    created: datetime
    score: int
    level: int
    state_hash: str
    start_high_score: int = 0
    path: Path | None = None
    format_version: int = REPLAY_FORMAT_VERSION

    def __post_init__(self) -> None:
        _checked_version(self.format_version)

    @property
    def verifiable(self) -> bool:
        """Return whether playback can check the game against ``state_hash``.

        An older format's hash left out hidden state, so an equal hash did not prove an
        equal game; such a replay still plays back, unverified.
        """
        return self.format_version in REPLAY_VERIFIABLE_VERSIONS

    def to_json(self) -> dict[str, object]:
        """Return the JSON form in the replay's own format version (the path is not stored)."""
        return {
            "version": self.format_version,
            "created": _with_offset(self.created).isoformat(),
            "score": self.score,
            "level": self.level,
            "state_hash": self.state_hash,
            "start_high_score": self.start_high_score,
            **self.recording.to_json(),
        }

    @classmethod
    def from_json(cls, data: object, path: Path | None = None) -> SavedReplay:
        """Build a saved replay from ``to_json`` output of any version this game can load.

        Raises:
            ValueError: If the version is unknown, the data is not a valid replay, or a
                score is negative or the level is below 1.
        """
        if not isinstance(data, dict):
            msg = "a replay file holds a JSON object"
            raise ValueError(msg)
        version = _checked_version(data.get("version"))
        created = data.get("created")
        state_hash = data.get("state_hash")
        numbers = (data.get("score"), data.get("level"), data.get("start_high_score", 0))
        if not isinstance(created, str) or not isinstance(state_hash, str):
            msg = "replay needs created and state_hash strings"
            raise ValueError(msg)
        score, level, high = (_checked_int(number) for number in numbers)
        if score < 0 or high < 0 or level < 1:
            msg = f"replay needs scores of at least 0 and a level of at least 1, got {numbers!r}"
            raise ValueError(msg)
        recording = Recording.from_json(data)
        created_at = datetime.fromisoformat(created)
        if created_at.utcoffset() is None:
            # Replays are sorted by this time, and Python cannot order naive and aware times.
            msg = f"replay created time needs a UTC offset, got {created!r}"
            raise ValueError(msg)
        return cls(recording, created_at, score, level, state_hash, high, path, version)


class ReplayStore:
    """Save, list, load and prune replay files in one folder."""

    def __init__(self, directory: Path | None = None, cap: int = settings.MAX_REPLAYS) -> None:
        """Use ``directory`` (default: ``REPLAY_DIR`` in the user data folder).

        Args:
            directory: The replay folder; created on the first save.
            cap: The most replays kept; older ones are deleted when saving.
        """
        self._directory = settings.REPLAY_DIR if directory is None else directory
        self._cap = cap

    @property
    def directory(self) -> Path:
        """Return the replay folder."""
        return self._directory

    def save(self, replay: SavedReplay) -> Path | None:
        """Write ``replay`` atomically as a new file and delete the oldest past the cap.

        Returns:
            The new file, or ``None`` when writing failed (logged).
        """
        path = self._directory / (replay.created.strftime(_FILE_TIME_FORMAT) + _SUFFIX)
        try:
            atomic_write_text(path, json.dumps(replay.to_json(), separators=(",", ":")), "utf-8")
        except OSError as exc:
            _LOG.warning("Cannot save replay %s: %s", path, exc)
            return None
        self._prune()
        return path

    def load(self, path: Path) -> SavedReplay | None:
        """Read one replay file; a missing or corrupt file is logged and gives ``None``."""
        try:
            return SavedReplay.from_json(json.loads(path.read_text(encoding="utf-8")), path)
        except (OSError, ValueError, RecursionError) as exc:  # RecursionError: nested too deeply
            _LOG.warning("Skipping replay %s: %s", path, exc)
            return None

    def list_all(self) -> tuple[SavedReplay, ...]:
        """Return the readable replays, newest first; corrupt files are skipped (logged)."""
        if not self._directory.is_dir():
            return ()
        loaded = (self.load(path) for path in self._directory.glob("*" + _SUFFIX))
        replays = [replay for replay in loaded if replay is not None]
        return tuple(sorted(replays, key=_sort_key, reverse=True))

    def _prune(self) -> None:
        for replay in self.list_all()[self._cap :]:
            if replay.path is None:
                continue
            try:
                replay.path.unlink()
            except OSError as exc:
                _LOG.warning("Cannot delete old replay %s: %s", replay.path, exc)


def _checked_version(version: object) -> int:
    # Exactly an integer version this game can load: not a bool, a float or a missing key.
    loadable = (*REPLAY_VERIFIABLE_VERSIONS, *REPLAY_UNVERIFIABLE_VERSIONS)
    if type(version) is not int or version not in loadable:
        msg = f"unsupported replay format version {version!r}"
        raise ValueError(msg)
    return version


def _checked_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        msg = f"expected an integer, got {value!r}"
        raise ValueError(msg)
    return value


def _with_offset(moment: datetime) -> datetime:
    # A naive time is taken as local time, so every saved file carries an offset.
    return moment if moment.utcoffset() is not None else moment.astimezone()


def _sort_key(replay: SavedReplay) -> tuple[datetime, str]:
    # The file name breaks ties between replays saved at the same time.
    return (replay.created, "" if replay.path is None else replay.path.name)
