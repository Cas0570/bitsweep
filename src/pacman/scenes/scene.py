from abc import ABC, abstractmethod

import pygame


class Scene(ABC):
    """Receive input, advance by one tick, and draw to the virtual screen."""

    def close(self) -> None:  # ruff: ignore[no-self-use]
        """Release what the scene started (sounds); called when another scene replaces it."""
        return None  # ruff: ignore[unnecessary-return-none]

    @abstractmethod
    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle one pygame event."""

    @abstractmethod
    def update(self) -> None:
        """Advance the scene by one simulation tick."""

    @abstractmethod
    def draw(self, surface: pygame.Surface) -> None:
        """Draw the current scene state to the supplied surface."""
