"""The high score kept between sessions in a file a text editor cannot change.

File layout (``HIGH_SCORE_FORMAT_VERSION`` 1), before the text encoding::

    version (1 byte) | salt (16 bytes) | masked score (8 bytes) | HMAC-SHA256 (32 bytes)

The score is an unsigned 64-bit big-endian number XOR-ed with a keystream that
is SHA-256 over a constant and the file's random salt, so the same score gives
different bytes on every save. The HMAC covers version, salt and masked score
and is keyed with a constant in this module, so changing, cutting or extending
the file makes it invalid. The bytes are written as letters ``a``-``p`` (one per
4 bits), so the file holds no digits at all.

Limit: the game is open source and runs on the player's machine, so anyone who
reads this module can compute a valid file. The scheme stops reading or
changing the number with a text editor, not a determined programmer. The key
does not depend on the folder or the machine, so a copied file stays valid.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import logging
import os
import secrets
from pathlib import Path
from typing import Final

from pacman.config import settings

_LOG = logging.getLogger(__name__)

HIGH_SCORE_FORMAT_VERSION: Final = 1
SALT_BYTES: Final = 16
SCORE_BYTES: Final = 8
MAC_BYTES: Final = hashlib.sha256().digest_size
RECORD_BYTES: Final = 1 + SALT_BYTES + SCORE_BYTES + MAC_BYTES
MAX_STORED_SCORE: Final = 2 ** (8 * SCORE_BYTES) - 1
BAD_SUFFIX: Final = ".bad"  # a rejected file is moved aside to <name>.bad (only the latest kept)
_TEMP_SUFFIX: Final = ".tmp"
# Hex digits written as letters, so the file contains no decimal digits.
_ALPHABET: Final = "abcdefghijklmnop"
_DECODE: Final = {char: value for value, char in enumerate(_ALPHABET)}
# Source constants (not secrets: the code is open source; see the module docstring).
_MAC_KEY: Final = b"pacman-replica/high-score/mac/v1"
_MASK_KEY: Final = b"pacman-replica/high-score/mask/v1"


class HighScoreFormatError(ValueError):
    """The high score file is not a valid record (edited, cut short or another version)."""


def encode_high_score(score: int, salt: bytes) -> str:
    """Return the file text for ``score`` masked with ``salt``.

    Raises:
        ValueError: If ``score`` is negative or too big, or ``salt`` has the wrong length.
    """
    if not 0 <= score <= MAX_STORED_SCORE:
        msg = f"high score {score} is outside 0..{MAX_STORED_SCORE}"
        raise ValueError(msg)
    if len(salt) != SALT_BYTES:
        msg = f"salt must be {SALT_BYTES} bytes, got {len(salt)}"
        raise ValueError(msg)
    masked = _xor(score.to_bytes(SCORE_BYTES, "big"), _keystream(salt))
    body = bytes((HIGH_SCORE_FORMAT_VERSION,)) + salt + masked
    record = body + _mac(body)
    return "".join(_ALPHABET[byte >> 4] + _ALPHABET[byte & 0x0F] for byte in record)


def decode_high_score(text: str) -> int:
    """Return the score in file text written by ``encode_high_score``.

    Raises:
        HighScoreFormatError: If the text has foreign characters, the wrong length,
            another format version or a MAC that does not match.
    """
    text = text.strip()
    if len(text) != 2 * RECORD_BYTES:
        msg = f"expected {2 * RECORD_BYTES} characters, got {len(text)}"
        raise HighScoreFormatError(msg)
    try:
        record = bytes(
            _DECODE[high] << 4 | _DECODE[low]
            for high, low in zip(text[::2], text[1::2], strict=True)
        )
    except KeyError as exc:
        msg = f"unexpected character {exc.args[0]!r}"
        raise HighScoreFormatError(msg) from None
    body, mac = record[:-MAC_BYTES], record[-MAC_BYTES:]
    if body[0] != HIGH_SCORE_FORMAT_VERSION:
        msg = f"unknown format version {body[0]}"
        raise HighScoreFormatError(msg)
    if not hmac.compare_digest(mac, _mac(body)):
        msg = "integrity check failed"
        raise HighScoreFormatError(msg)
    salt, masked = body[1 : 1 + SALT_BYTES], body[1 + SALT_BYTES :]
    return int.from_bytes(_xor(masked, _keystream(salt)), "big")


class HighScoreStore:
    """Load and save the high score in one obfuscated, integrity-checked file."""

    def __init__(self, path: Path | None = None) -> None:
        """Use ``path`` (default: ``HIGH_SCORE_PATH`` in the user data folder).

        Args:
            path: The high score file; its folder is created on the first save.
        """
        self._path = settings.HIGH_SCORE_PATH if path is None else path

    @property
    def path(self) -> Path:
        """Return the high score file."""
        return self._path

    @property
    def bad_path(self) -> Path:
        """Return where a rejected file is moved."""
        return self._path.with_name(self._path.name + BAD_SUFFIX)

    def load(self) -> int:
        """Return the stored high score; 0 when the file is missing, unreadable or invalid.

        An invalid file is logged once and moved to ``bad_path`` (replacing an older one),
        so the next save does not silently overwrite it. A file that cannot be read
        (no permission, locked by other software, a folder at the path) may be fine,
        so it is logged once and left in place.
        """
        try:
            text = self._path.read_text(encoding="ascii")
        except FileNotFoundError:
            return 0
        except UnicodeDecodeError as exc:
            self._reject(f"it is not ASCII text ({exc})")
            return 0
        except OSError as exc:
            _LOG.warning("Cannot read high score file %s: %s; treating it as 0", self._path, exc)
            return 0
        try:
            return decode_high_score(text)
        except HighScoreFormatError as exc:
            self._reject(str(exc))
            return 0

    def save(self, score: int) -> bool:
        """Write ``score`` atomically (temporary file, then rename); errors are logged.

        Returns:
            Whether the file was written.

        Raises:
            ValueError: If ``score`` is negative or too big (a programming error).
        """
        text = encode_high_score(score, secrets.token_bytes(SALT_BYTES))
        temp = self._path.with_name(self._path.name + _TEMP_SUFFIX)
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with temp.open("w", encoding="ascii") as file:
                file.write(text)
                file.flush()
                os.fsync(file.fileno())
            temp.replace(self._path)
        except OSError as exc:
            _LOG.warning("Cannot save the high score to %s: %s", self._path, exc)
            with contextlib.suppress(OSError):
                temp.unlink(missing_ok=True)
            return False
        return True

    def _reject(self, reason: str) -> None:
        _LOG.warning("Ignoring high score file %s: %s; treating it as 0", self._path, reason)
        try:
            self._path.replace(self.bad_path)
        except OSError as exc:
            _LOG.warning("Cannot move %s aside: %s", self._path, exc)


def _keystream(salt: bytes) -> bytes:
    return hashlib.sha256(_MASK_KEY + salt).digest()[:SCORE_BYTES]


def _mac(body: bytes) -> bytes:
    return hmac.new(_MAC_KEY, body, hashlib.sha256).digest()


def _xor(left: bytes, right: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(left, right, strict=True))
