import json
import logging
from pathlib import Path

import pygame
import pytest

from bitsweep.app import App, main
from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH, STARTING_LIVES
from bitsweep.config.settings import (
    Settings,
    load_settings,
    save_settings,
)
from bitsweep.controls.keyboard import KeyboardController
from bitsweep.core.direction import Direction
from tests.support.files import fail_writes_halfway


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "settings.json"
    saved = Settings(scale=4, fullscreen=True, volume=0.5, theme="x", key_bindings={"up": ("i",)})
    save_settings(saved, path)
    loaded = load_settings(path)
    assert loaded.scale == 4
    assert loaded.fullscreen is True
    assert loaded.volume == 0.5
    assert loaded.theme == "x"
    assert loaded.key_bindings["up"] == ("i",)
    assert loaded.key_bindings["pause"] == ("p",)


def test_starting_lives_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    assert Settings().starting_lives == STARTING_LIVES
    save_settings(Settings(starting_lives=5), path)
    assert load_settings(path).starting_lives == 5
    assert json.loads(path.read_text())["starting_lives"] == 5


@pytest.mark.parametrize("lives", [0, 6, "3", True, 2.0, None])
def test_invalid_starting_lives_fall_back_with_a_warning(
    lives: object, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"starting_lives": lives, "volume": 0.5}))
    with caplog.at_level(logging.WARNING):
        loaded = load_settings(path)
    assert (loaded.starting_lives, loaded.volume) == (STARTING_LIVES, 0.5)
    assert "starting_lives" in caplog.text


def test_missing_file_gives_defaults(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "none.json") == Settings()


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", ""])
def test_invalid_file_gives_defaults_and_warns(
    text: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.json"
    path.write_text(text)
    with caplog.at_level(logging.WARNING):
        assert load_settings(path) == Settings()
    assert caplog.records


@pytest.mark.parametrize(
    "content",
    [b"\xff\xfe{\x00", b'{"theme": "\xe9t\xe9"}', b"[" * 100_000],
    ids=["utf16-bom", "latin1", "deeply-nested"],
)
def test_undecodable_or_too_deep_file_gives_defaults_and_warns_once(
    content: bytes, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(content)
    with caplog.at_level(logging.WARNING):
        assert load_settings(path) == Settings()
    assert len(caplog.records) == 1


def test_directory_at_settings_path_gives_defaults_and_warns_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.json"
    path.mkdir()
    with caplog.at_level(logging.WARNING):
        assert load_settings(path) == Settings()
    assert len(caplog.records) == 1


def test_invalid_fields_fall_back_individually(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {"scale": 99, "fullscreen": "yes", "volume": 3, "theme": 5, "key_bindings": {"up": []}}
        )
    )
    with caplog.at_level(logging.WARNING):
        assert load_settings(path) == Settings()
    assert len(caplog.records) == 5


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("scale", True),
        ("scale", 0),
        ("scale", 2.0),
        ("fullscreen", 1),
        ("volume", True),
        ("volume", -0.1),
        ("volume", "1"),
        ("theme", ""),
        ("theme", None),
        ("starting_lives", 6),
    ],
)
def test_each_invalid_field_logs_its_name_and_value(
    field: str, value: object, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        loaded = Settings.from_json({field: value})
    assert loaded == Settings()
    assert caplog.messages == [f"Ignoring invalid setting {field}={value!r}"]


def test_an_integer_volume_is_read_as_a_float() -> None:
    loaded = Settings.from_json({"volume": 0, "scale": 5, "fullscreen": True, "theme": "x"})
    assert (loaded.volume, loaded.scale, loaded.fullscreen, loaded.theme) == (0.0, 5, True, "x")
    assert type(loaded.volume) is float


def test_valid_fields_survive_invalid_ones(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"scale": 2, "volume": "loud"}))
    loaded = load_settings(path)
    assert loaded.scale == 2
    assert loaded.volume == 1.0


def test_unwritable_path_does_not_crash(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("")
    with caplog.at_level(logging.WARNING):
        save_settings(Settings(), blocker / "settings.json")
    assert caplog.records


def test_failed_write_keeps_the_previous_file_and_leaves_no_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A crash or full disk mid-write must not cut the saved settings short."""
    path = tmp_path / "settings.json"
    save_settings(Settings(scale=4), path)
    before = path.read_bytes()
    fail_writes_halfway(monkeypatch)
    with caplog.at_level(logging.WARNING):
        save_settings(Settings(scale=2), path)
    monkeypatch.undo()
    assert "Cannot save settings" in caplog.text
    assert path.read_bytes() == before
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["settings.json"]
    assert load_settings(path).scale == 4


def test_custom_bindings_move_keys() -> None:
    controller = KeyboardController({"up": ("i",), "pause": ("o",)})
    controller.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_i))
    controller.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_o))
    intent = controller.intent()
    assert intent.direction is Direction.UP
    assert intent.pause
    controller.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_i))
    controller.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert controller.intent().direction is None


def test_unknown_key_name_uses_default() -> None:
    controller = KeyboardController({"up": ("no-such-key",)})
    controller.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert controller.intent().direction is Direction.UP


def test_saved_scale_applies_and_cli_overrides(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save_settings(Settings(scale=2), path)
    assert App(settings_path=path)._scale == 2
    assert App(settings_path=path, scale=4)._scale == 4
    assert load_settings(path).scale == 2


def test_f11_toggles_fullscreen_and_saves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "settings.json"
    modes: list[int] = []
    set_mode = pygame.display.set_mode
    events = [
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11)],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11)],
        [pygame.event.Event(pygame.QUIT)],
    ]
    saved: list[bool] = []

    def get_events() -> list[pygame.event.Event]:
        saved.append(load_settings(path).fullscreen)
        return events.pop(0)

    def record_set_mode(size: tuple[int, int], flags: int = 0, vsync: int = 0) -> pygame.Surface:
        if vsync:
            # Like a display without vsync: the app opens the window again without it.
            raise pygame.error("could not enable vsync")
        modes.append(flags & pygame.FULLSCREEN)
        # The dummy driver has no desktop: open a native-size window instead of the (0, 0)
        # "desktop size" request that fullscreen uses.
        windowed_size = (SCREEN_WIDTH, SCREEN_HEIGHT) if flags & pygame.FULLSCREEN else size
        return set_mode(windowed_size, flags & ~pygame.FULLSCREEN)

    monkeypatch.setattr(pygame.event, "get", get_events)
    monkeypatch.setattr(pygame.display, "set_mode", record_set_mode)
    App(settings_path=path).run()
    assert [bool(m) for m in modes[:3]] == [False, True, False]
    assert saved == [False, True, False]


def test_cli_fullscreen_flag_overrides_without_saving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    save_settings(Settings(fullscreen=True), path)
    assert App(settings_path=path, fullscreen=False)._fullscreen is False
    assert App(settings_path=path)._fullscreen is True
    assert load_settings(path).fullscreen is True
    monkeypatch.setattr(pygame.event, "get", lambda: [pygame.event.Event(pygame.QUIT)])
    assert main(["--no-fullscreen"]) == 0
