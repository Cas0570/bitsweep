"""User settings (window, audio, theme, keys, starting lives) saved as JSON between runs."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final

from pacman.config.constants import STARTING_LIVES, TICKS_PER_SECOND
from pacman.core.files import atomic_write_text

_LOG = logging.getLogger(__name__)

DATA_DIR: Final = Path.home() / ".pacman-replica"  # the user data folder
SETTINGS_PATH: Final = DATA_DIR / "settings.json"
REPLAY_DIR: Final = DATA_DIR / "replays"  # one JSON file per saved game
MAX_REPLAYS: Final = 50  # saving more replays deletes the oldest files
# Longest replay accepted when loading: 24 hours of ticks. A longer (corrupt or hand-made) file
# is rejected instead of being expanded into memory.
MAX_REPLAY_TICKS: Final = 24 * 60 * 60 * TICKS_PER_SECOND
HIGH_SCORE_PATH: Final = DATA_DIR / "high_score.dat"  # obfuscated, integrity-checked high score
# Window pixels per logical pixel (integer scaling of the 224 x 288 px screen).
DEFAULT_SCALE: Final = 3
MIN_SCALE: Final = 1
MAX_SCALE: Final = 5
WINDOW_TITLE: Final = "Pac-Man"  # the window caption
TEST_PATTERN_SEED: Final = 0  # seed of the display test pattern when --seed is not given
DEFAULT_THEME_NAME: Final = "original"
MIN_STARTING_LIVES: Final = 1
MAX_STARTING_LIVES: Final = 5  # starting lives can be set from 1 to 5
# Sound volume: 0.0 (silent) to 1.0 (full).
MIN_VOLUME: Final = 0.0
MAX_VOLUME: Final = 1.0
DEFAULT_VOLUME: Final = MAX_VOLUME

# Action name -> pygame key names (``pygame.key.key_code`` spelling).
DEFAULT_KEY_BINDINGS: Final[Mapping[str, tuple[str, ...]]] = {
    "up": ("up", "w"),
    "down": ("down", "s"),
    "left": ("left", "a"),
    "right": ("right", "d"),
    "pause": ("p",),
    "mute": ("m",),
}


def _default_bindings() -> dict[str, tuple[str, ...]]:
    return dict(DEFAULT_KEY_BINDINGS)


@dataclass(frozen=True, slots=True)
class Settings:
    """Window, audio, theme, key binding and starting-lives preferences."""

    scale: int = DEFAULT_SCALE
    fullscreen: bool = False
    volume: float = DEFAULT_VOLUME  # MIN_VOLUME (silent) to MAX_VOLUME (full)
    theme: str = DEFAULT_THEME_NAME
    key_bindings: dict[str, tuple[str, ...]] = field(default_factory=_default_bindings)
    starting_lives: int = STARTING_LIVES

    def to_json(self) -> dict[str, Any]:
        """Return the JSON-serialisable form."""
        return {
            "scale": self.scale,
            "fullscreen": self.fullscreen,
            "volume": self.volume,
            "theme": self.theme,
            "key_bindings": {action: list(keys) for action, keys in self.key_bindings.items()},
            "starting_lives": self.starting_lives,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Settings:
        """Build settings from parsed JSON; invalid or missing fields use defaults (logged)."""
        defaults = cls()
        scale = data.get("scale", defaults.scale)
        if not _is_int(scale) or not MIN_SCALE <= scale <= MAX_SCALE:
            _LOG.warning("Ignoring invalid setting scale=%r", scale)
            scale = defaults.scale
        fullscreen = data.get("fullscreen", defaults.fullscreen)
        if not isinstance(fullscreen, bool):
            _LOG.warning("Ignoring invalid setting fullscreen=%r", fullscreen)
            fullscreen = defaults.fullscreen
        volume = data.get("volume", defaults.volume)
        if (
            isinstance(volume, bool)
            or not isinstance(volume, int | float)
            or not MIN_VOLUME <= volume <= MAX_VOLUME
        ):
            _LOG.warning("Ignoring invalid setting volume=%r", volume)
            volume = defaults.volume
        theme = data.get("theme", defaults.theme)
        if not isinstance(theme, str) or not theme:
            _LOG.warning("Ignoring invalid setting theme=%r", theme)
            theme = defaults.theme
        lives = data.get("starting_lives", defaults.starting_lives)
        if not _is_int(lives) or not MIN_STARTING_LIVES <= lives <= MAX_STARTING_LIVES:
            _LOG.warning("Ignoring invalid setting starting_lives=%r", lives)
            lives = defaults.starting_lives
        return cls(
            scale=scale,
            fullscreen=fullscreen,
            volume=float(volume),
            theme=theme,
            key_bindings=_parse_bindings(data.get("key_bindings", {})),
            starting_lives=lives,
        )

    def with_overrides(
        self, *, scale: int | None = None, theme: str | None = None, fullscreen: bool | None = None
    ) -> Settings:
        """Return a copy with every non-None argument replaced (CLI flags)."""
        return replace(
            self,
            scale=self.scale if scale is None else scale,
            theme=self.theme if theme is None else theme,
            fullscreen=self.fullscreen if fullscreen is None else fullscreen,
        )


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_bindings(raw: object) -> dict[str, tuple[str, ...]]:
    bindings = _default_bindings()
    if not isinstance(raw, dict):
        _LOG.warning("Ignoring invalid setting key_bindings=%r", raw)
        return bindings
    for action, keys in raw.items():
        valid = (
            action in DEFAULT_KEY_BINDINGS
            and isinstance(keys, list)
            and keys
            and all(isinstance(key, str) and key for key in keys)
        )
        if valid:
            bindings[action] = tuple(keys)
        else:
            _LOG.warning("Ignoring invalid key binding %r=%r", action, keys)
    return bindings


def load_settings(path: Path | None = None) -> Settings:
    """Read settings; a missing or invalid file gives defaults and never raises."""
    path = SETTINGS_PATH if path is None else path
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Settings()
    except OSError as exc:  # also a directory at the path
        _LOG.warning("Cannot read settings %s: %s", path, exc)
        return Settings()
    except UnicodeDecodeError as exc:
        _LOG.warning("Settings file %s is not UTF-8 text: %s", path, exc)
        return Settings()
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:  # RecursionError: nested too deeply to parse
        _LOG.warning("Invalid settings file %s: %s", path, exc)
        return Settings()
    if not isinstance(data, dict):
        _LOG.warning("Settings file %s does not hold an object", path)
        return Settings()
    return Settings.from_json(data)


def save_settings(settings: Settings, path: Path | None = None) -> None:
    """Write settings as JSON atomically; a write failure is logged, not raised."""
    path = SETTINGS_PATH if path is None else path
    try:
        atomic_write_text(path, json.dumps(settings.to_json(), indent=2) + "\n", "utf-8")
    except OSError as exc:
        _LOG.warning("Cannot save settings %s: %s", path, exc)
