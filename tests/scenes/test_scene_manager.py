import pygame

from bitsweep.scenes.scene import Scene
from bitsweep.scenes.scene_manager import SceneManager


class RecordingScene(Scene):
    def __init__(self) -> None:
        self.calls: list[object] = []

    def handle_event(self, event: pygame.event.Event) -> None:
        self.calls.append(event)

    def update(self) -> None:
        self.calls.append("update")

    def draw(self, surface: pygame.Surface) -> None:
        self.calls.append(surface)


def test_scene_switch_routes_all_operations_to_new_scene() -> None:
    first = RecordingScene()
    second = RecordingScene()
    manager = SceneManager(first)
    event = pygame.event.Event(pygame.USEREVENT)
    surface = pygame.Surface((1, 1))

    manager.update()
    manager.switch(second)
    manager.handle_event(event)
    manager.update()
    manager.draw(surface)

    assert manager.active_scene is second
    assert first.calls == ["update"]
    assert second.calls == [event, "update", surface]
