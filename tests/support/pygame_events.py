"""Build pygame keyboard events for tests."""

import pygame


def key_down(key: int) -> pygame.event.Event:
    """Return a key-press event for ``key``."""
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def key_up(key: int) -> pygame.event.Event:
    """Return a key-release event for ``key``."""
    return pygame.event.Event(pygame.KEYUP, key=key)
