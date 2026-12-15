"""User settings (window, audio, theme, keys, starting lives) saved as JSON between runs."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final, TypeGuard

from bitsweep.config.constants import STARTING_LIVES, TICKS_PER_SECOND
from bitsweep.core.files import atomic_write_text

_LOG = logging.getLogger(__name__)

DATA_DIR: Final = Path.home() / ".bitsweep"  # the user data folder
SETTINGS_PATH: Final = DATA_DIR / "settings.json"
REPLAY_DIR: Final = DATA_DIR / "replays"  # one JSON file per saved game
# Themes the user builds, one folder each. The game also finds the themes it ships with; a user
# theme with the same name as a shipped one is used instead of it.
USER_THEMES_FOLDER: Final = "themes"
USER_THEMES_DIR: Final = DATA_DIR / USER_THEMES_FOLDER
MAX_REPLAYS: Final = 50  # saving more replays deletes the oldest files
# Longest replay accepted when loading: 24 hours of ticks. A longer (corrupt or hand-made) file
# is rejected instead of being expanded into memory.
MAX_REPLAY_TICKS: Final = 24 * 60 * 60 * TICKS_PER_SECOND
HIGH_SCORE_PATH: Final = DATA_DIR / "high_score.dat"  # obfuscated, integrity-checked high score
# Window pixels per logical pixel (integer scaling of the 224 x 288 px screen).
DEFAULT_SCALE: Final = 3
MIN_SCALE: Final = 1
MAX_SCALE: Final = 5
# In a browser the canvas has a fixed size and the page scales it to fit; this many canvas
# pixels per logical pixel keep the picture sharp when the page scales it down.
BROWSER_SCALE: Final = 3
# In a browser the user data folder is copied into the page's localStorage under keys that start
# with this, once every BROWSER_SYNC_FRAMES frames (about a second), so it outlasts a reload.
BROWSER_STORAGE_PREFIX: Final = "bitsweep:"
BROWSER_SYNC_FRAMES: Final = 60
WINDOW_TITLE: Final = "bitsweep"  # the window caption: the project's own name
# The installed command that starts the game.
GAME_COMMAND: Final = "bitsweep"
MAKE_THEME_COMMAND: Final = "bitsweep-make-theme"  # the installed command that builds a theme
# The guide to building a theme, with the fill-in manifest template.
THEME_GUIDE_URL: Final = "https://github.com/Cas0570/bitsweep/tree/main/theme_template"
# Frame pacing. With vsync the display's refresh paces the main loop. Every VSYNC_CHECK_FRAMES
# frames the loop checks that it really waits: frames that come more than
# VSYNC_IGNORED_FACTOR times as fast as the display refreshes mean the driver ignores vsync,
# and the loop caps its frame rate itself, as it does without vsync.
VSYNC_CHECK_FRAMES: Final = 60
VSYNC_IGNORED_FACTOR: Final = 2
# With vsync, the time a frame hands to the game is rounded to a whole number of
# 1/VSYNC_SNAP_STEPS_PER_TICK ticks when it is within VSYNC_SNAP_S seconds of one, so timer
# jitter never turns a steady tick per frame into zero and then two ticks. Half ticks cover
# displays that refresh at 120, 60, 40 or 30 Hz. What the rounding leaves out is handed over
# later, so the game keeps real time.
VSYNC_SNAP_S: Final = 0.001
VSYNC_SNAP_STEPS_PER_TICK: Final = 2
TEST_PATTERN_SEED: Final = 0  # seed of the display test pattern when --seed is not given
DEFAULT_THEME_NAME: Final = "circuit"
MIN_STARTING_LIVES: Final = 1
MAX_STARTING_LIVES: Final = 5  # starting lives can be set from 1 to 5
# Sound volume: 0.0 (silent) to 1.0 (full).
MIN_VOLUME: Final = 0.0
MAX_VOLUME: Final = 1.0
DEFAULT_VOLUME: Final = MAX_VOLUME

# Action name -> pygame key names (``pygame.key.key_code`` spelling).
# Read-only, so no caller can change the defaults; ``dict(...)`` gives an editable copy.
DEFAULT_KEY_BINDINGS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "up": ("up", "w"),
        "down": ("down", "s"),
        "left": ("left", "a"),
        "right": ("right", "d"),
        "pause": ("p",),
        "mute": ("m",),
    }
)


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
        return cls(
            scale=_setting(data, "scale", defaults.scale, _is_scale),
            fullscreen=_setting(data, "fullscreen", defaults.fullscreen, _is_bool),
            volume=float(_setting(data, "volume", defaults.volume, _is_volume)),
            theme=_setting(data, "theme", defaults.theme, _is_theme_name),
            key_bindings=_parse_bindings(data.get("key_bindings", {})),
            starting_lives=_setting(
                data, "starting_lives", defaults.starting_lives, _is_starting_lives
            ),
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


def _setting[T](
    data: Mapping[str, Any], name: str, default: T, is_valid: Callable[[object], TypeGuard[T]]
) -> T:
    """Return ``data[name]`` if present and valid, else ``default`` (an invalid value is logged)."""
    value = data.get(name, default)
    if is_valid(value):
        return value
    _LOG.warning("Ignoring invalid setting %s=%r", name, value)
    return default


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_scale(value: object) -> TypeGuard[int]:
    return _is_int(value) and MIN_SCALE <= value <= MAX_SCALE


def _is_bool(value: object) -> TypeGuard[bool]:
    return isinstance(value, bool)


def _is_volume(value: object) -> TypeGuard[float]:
    # JSON may hold a whole number such as 0 or 1; it is read as a float.
    return (
        not isinstance(value, bool)
        and isinstance(value, int | float)
        and MIN_VOLUME <= value <= MAX_VOLUME
    )


def _is_theme_name(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value)


def _is_starting_lives(value: object) -> TypeGuard[int]:
    return _is_int(value) and MIN_STARTING_LIVES <= value <= MAX_STARTING_LIVES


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
