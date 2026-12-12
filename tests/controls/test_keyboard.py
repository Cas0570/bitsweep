import pygame
import pytest

from pacman.config.settings import DEFAULT_KEY_BINDINGS
from pacman.controls.keyboard import FULLSCREEN_KEY, RESERVED_KEYS, KeyboardController
from pacman.core.direction import Direction
from pacman.core.intent import Intent
from tests.support.intents import NO_INTENT


def _down(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _up(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYUP, key=key)


@pytest.mark.parametrize(
    ("key", "direction"),
    [
        (pygame.K_UP, Direction.UP),
        (pygame.K_LEFT, Direction.LEFT),
        (pygame.K_DOWN, Direction.DOWN),
        (pygame.K_RIGHT, Direction.RIGHT),
        (pygame.K_w, Direction.UP),
        (pygame.K_a, Direction.LEFT),
        (pygame.K_s, Direction.DOWN),
        (pygame.K_d, Direction.RIGHT),
    ],
)
def test_arrows_and_wasd_map_to_directions(key: int, direction: Direction) -> None:
    controller = KeyboardController()

    controller.handle_event(_down(key))

    assert controller.intent() == Intent(direction=direction)


def test_held_key_repeats_until_released() -> None:
    controller = KeyboardController()
    controller.handle_event(_down(pygame.K_LEFT))

    held = (controller.intent(), controller.intent())
    controller.handle_event(_up(pygame.K_LEFT))

    assert held == (Intent(direction=Direction.LEFT),) * 2
    assert controller.intent() == NO_INTENT


def test_latest_held_key_wins_and_older_one_resumes() -> None:
    controller = KeyboardController()
    controller.handle_event(_down(pygame.K_LEFT))
    controller.handle_event(_down(pygame.K_UP))

    latest = controller.intent()
    controller.handle_event(_up(pygame.K_UP))

    assert (latest.direction, controller.intent().direction) == (Direction.UP, Direction.LEFT)


def test_tap_between_ticks_still_reaches_the_next_intent() -> None:
    controller = KeyboardController()
    controller.handle_event(_down(pygame.K_DOWN))
    controller.handle_event(_up(pygame.K_DOWN))

    assert (controller.intent(), controller.intent()) == (
        Intent(direction=Direction.DOWN),
        NO_INTENT,
    )


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (pygame.K_p, Intent(pause=True)),
        (pygame.K_ESCAPE, Intent(quit=True)),
        (pygame.K_F1, Intent(debug_toggle=True)),
        (pygame.K_F2, Intent(invincible_toggle=True)),
    ],
)
def test_command_keys_fire_once_per_press(key: int, expected: Intent) -> None:
    controller = KeyboardController()
    controller.handle_event(_down(key))

    assert (controller.intent(), controller.intent()) == (expected, NO_INTENT)


def test_unrelated_events_are_ignored() -> None:
    controller = KeyboardController()
    controller.handle_event(_down(pygame.K_SPACE))
    controller.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))

    assert controller.intent() == NO_INTENT


def test_m_reports_one_mute_toggle_per_press() -> None:
    controller = KeyboardController()

    controller.handle_event(_down(pygame.K_m))

    assert controller.intent() == Intent(mute_toggle=True)
    assert controller.intent() == NO_INTENT


def test_reserved_keys_are_the_fixed_keys_and_no_default_binding_uses_them() -> None:
    assert {pygame.K_ESCAPE, pygame.K_F1, pygame.K_F2, pygame.K_F11} == RESERVED_KEYS
    reserved_names = {pygame.key.name(key) for key in RESERVED_KEYS}
    bound_names = {name for names in DEFAULT_KEY_BINDINGS.values() for name in names}

    assert not reserved_names & bound_names


def test_fullscreen_key_is_left_to_the_app() -> None:
    controller = KeyboardController()

    controller.handle_event(_down(FULLSCREEN_KEY))

    assert controller.intent() == NO_INTENT
