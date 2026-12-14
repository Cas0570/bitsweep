import pygame

from bitsweep.scenes.scene import Scene


class SceneManager:
    """Route input, updates, and drawing to the current scene."""

    def __init__(self, initial_scene: Scene) -> None:
        self._active_scene = initial_scene

    @property
    def active_scene(self) -> Scene:
        """Return the current scene."""
        return self._active_scene

    def switch(self, scene: Scene) -> None:
        """Use the supplied scene for all subsequent calls."""
        if scene is not self._active_scene:
            self._active_scene.close()
        self._active_scene = scene

    def handle_event(self, event: pygame.event.Event) -> None:
        """Forward one event to the current scene."""
        self._active_scene.handle_event(event)

    def update(self) -> None:
        """Advance the current scene by one tick."""
        self._active_scene.update()

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the current scene to the supplied surface."""
        self._active_scene.draw(surface)
