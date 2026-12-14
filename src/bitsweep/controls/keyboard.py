from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final

import pygame

from bitsweep.config.settings import DEFAULT_KEY_BINDINGS
from bitsweep.core.direction import Direction
from bitsweep.core.intent import Intent

_LOG = logging.getLogger(__name__)
_DIRECTION_ACTIONS: Final = MappingProxyType(
    {
        "up": Direction.UP,
        "left": Direction.LEFT,
        "down": Direction.DOWN,
        "right": Direction.RIGHT,
    }
)
# Fixed keys: they cannot be rebound, so the settings screen must refuse them for any action.
QUIT_KEY: Final = pygame.K_ESCAPE
DEBUG_KEY: Final = pygame.K_F1
INVINCIBLE_KEY: Final = pygame.K_F2
FULLSCREEN_KEY: Final = pygame.K_F11  # handled by the app window, not by this controller
RESERVED_KEYS: Final = frozenset((QUIT_KEY, DEBUG_KEY, INVINCIBLE_KEY, FULLSCREEN_KEY))


class KeyboardController:
    """Turn pygame keyboard events into one ``Intent`` per simulation tick.

    A direction key held down keeps requesting its direction, like an arcade
    joystick; the most recently pressed held key wins. A direction key tapped
    and released between two ticks reaches the next intent only while no other
    direction key is held; otherwise the held key's direction is reported and
    the tap is lost. Pause, quit and the debug, invincibility and mute toggles
    are reported once per key press.
    """

    def __init__(self, bindings: Mapping[str, Sequence[str]] | None = None) -> None:
        """Create the controller.

        Args:
            bindings: Action name to pygame key names (see ``DEFAULT_KEY_BINDINGS``);
                a missing or unknown key name falls back to the default for that action.
        """
        self.__direction_keys: dict[int, Direction] = {}
        self.__pause_keys = self.__resolve("pause", bindings)
        self.__mute_keys = self.__resolve("mute", bindings)
        for action, direction in _DIRECTION_ACTIONS.items():
            for key in self.__resolve(action, bindings):
                self.__direction_keys[key] = direction
        # Direction keys currently down, oldest first; the last one is the joystick position.
        self.__held: list[int] = []
        self.__tapped: Direction | None = None
        self.__pause = False
        self.__quit = False
        self.__debug_toggle = False
        self.__invincible_toggle = False
        self.__mute_toggle = False

    def handle_event(self, event: pygame.event.Event) -> None:
        """Record one keyboard event; other events are ignored."""
        if event.type == pygame.KEYDOWN:
            self.__key_down(event.key)
        elif event.type == pygame.KEYUP and event.key in self.__held:
            self.__held.remove(event.key)

    def intent(self) -> Intent:
        """Return the intent for the next tick and clear the one-shot presses."""
        direction = self.__tapped
        if self.__held:
            direction = self.__direction_keys[self.__held[-1]]
        intent = Intent(
            direction=direction,
            pause=self.__pause,
            quit=self.__quit,
            debug_toggle=self.__debug_toggle,
            invincible_toggle=self.__invincible_toggle,
            mute_toggle=self.__mute_toggle,
        )
        self.__tapped = None
        self.__pause = self.__quit = self.__debug_toggle = False
        self.__invincible_toggle = self.__mute_toggle = False
        return intent

    @staticmethod
    def __resolve(action: str, bindings: Mapping[str, Sequence[str]] | None) -> frozenset[int]:
        names = DEFAULT_KEY_BINDINGS[action] if bindings is None else bindings.get(action)
        if names is not None:
            try:
                return frozenset(pygame.key.key_code(name) for name in names)
            except ValueError:
                _LOG.warning("Invalid key names %r for %s; using the default", names, action)
        return frozenset(pygame.key.key_code(name) for name in DEFAULT_KEY_BINDINGS[action])

    def __key_down(self, key: int) -> None:
        direction = self.__direction_keys.get(key)
        if direction is not None:
            if key in self.__held:
                self.__held.remove(key)
            self.__held.append(key)
            self.__tapped = direction
        elif key in self.__pause_keys:
            self.__pause = True
        elif key == QUIT_KEY:
            self.__quit = True
        elif key == DEBUG_KEY:
            self.__debug_toggle = True
        elif key == INVINCIBLE_KEY:
            self.__invincible_toggle = True
        elif key in self.__mute_keys:
            self.__mute_toggle = True
