"""Tests for the default theme generator and the ``circuit`` theme it ships."""

import io
import json
import wave
from collections import deque
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import pygame
import pytest

from bitsweep.config.constants import (
    DEATH_ANIMATION_TICKS,
    READY_NEW_GAME_TICKS,
    SCREEN_COLS,
    TICKS_PER_SECOND,
)
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import TilePos
from bitsweep.domain.maze import Maze
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.resources.manifest import SOUND_KEYS
from bitsweep.resources.theme import Theme, ThemeLoader
from bitsweep.scenes.play_scene import PlayScene
from bitsweep.scenes.title_scene import attract_dash_count
from tests.support.local_themes import UseRoot
from tools.build_default_theme import (
    SAMPLE_RATE,
    SOUND_DESIGNS,
    THEME_FILES,
    THEME_NAME,
    BuildError,
    Sound,
    build_theme,
    main,
)

PACKAGE_THEMES = files("bitsweep.assets.themes")
# The sounds the game repeats while they are wanted: the eyes, fright and siren loops.
LOOPED_SOUNDS = ("eyes_loop", "fright_loop", *(f"siren_{level}" for level in range(1, 6)))
# A jump between neighbouring samples this small (out of 32767) makes no audible click.
CLICK_FREE_STEP = 64
GAME_TICKS = 3000
# A lap past the bottom-left energizer and up the left side; the player runs it again
# and again, so the bugs get frightened and one of them gets eaten.
LAP = (
    TilePos(6, 26),
    TilePos(6, 29),
    TilePos(3, 29),
    TilePos(3, 26),
    TilePos(1, 26),
    TilePos(6, 26),
    TilePos(6, 14),
    TilePos(1, 8),
    TilePos(6, 5),
)
ARROW_KEYS = {
    Direction.UP: pygame.K_UP,
    Direction.LEFT: pygame.K_LEFT,
    Direction.DOWN: pygame.K_DOWN,
    Direction.RIGHT: pygame.K_RIGHT,
}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a folder holding one fresh build of the theme."""
    folder = tmp_path_factory.mktemp("build") / THEME_NAME
    build_theme(folder)
    return folder


@pytest.fixture(scope="module")
def sounds() -> dict[str, Sound]:
    """Return every sound of the theme, synthesised once."""
    return {key: design() for key, design in SOUND_DESIGNS.items()}


@pytest.fixture
def circuit(themes_root: UseRoot) -> Theme:
    """Return the shipped theme, loaded from the package's themes folder."""
    themes_root(PACKAGE_THEMES)
    return ThemeLoader.load(THEME_NAME)


def _first_step(maze: Maze, start: TilePos, goal: TilePos) -> Direction | None:
    """Return the first step of a shortest walk from ``start`` to ``goal`` on screen."""
    first: dict[TilePos, Direction | None] = {start: None}
    queue = deque([start])
    while queue:
        tile = queue.popleft()
        if tile == goal:
            return first[tile]
        for direction in Direction:
            step = tile.step(direction)
            on_screen = 0 <= step.col < SCREEN_COLS
            if on_screen and step not in first and maze.is_passable_for_player(step):
                first[step] = first[tile] or direction
                queue.append(step)
    return None


def _names(folder: Traversable) -> list[str]:
    return sorted(entry.name for entry in folder.iterdir() if entry.is_file())


def _decoded(path: Traversable) -> object:
    """Return a file's content as the game sees it: pixels, audio frames or JSON values."""
    data = path.read_bytes()
    if path.name.endswith(".png"):
        image = pygame.image.load(io.BytesIO(data), path.name)
        return image.get_size(), pygame.image.tobytes(image, "RGBA")
    if path.name.endswith(".wav"):
        with wave.open(io.BytesIO(data)) as sound:
            return sound.getparams(), sound.readframes(sound.getnframes())
    return json.loads(data)


def test_two_builds_write_byte_identical_files(built: Path, tmp_path: Path) -> None:
    # Every picture comes from fixed pixel data and every sound from integer arithmetic,
    # so two runs write exactly the same bytes.
    again = tmp_path / THEME_NAME
    build_theme(again)

    assert _names(again) == _names(built) == sorted(THEME_FILES)
    for name in _names(built):
        assert (again / name).read_bytes() == (built / name).read_bytes(), name


def test_the_shipped_theme_matches_a_fresh_build(built: Path) -> None:
    # The shipped files are generated, never edited by hand. After changing the
    # generator, run `uv run python -m tools.build_default_theme` to refresh them.
    shipped = PACKAGE_THEMES.joinpath(THEME_NAME)

    assert _names(shipped) == sorted(THEME_FILES)
    for name in _names(shipped):
        assert _decoded(shipped.joinpath(name)) == _decoded(built / name), name


def test_the_theme_loads_and_every_rect_lies_on_its_picture(circuit: Theme) -> None:
    manifest = circuit.manifest
    sheet = circuit.sprite_sheet.get_rect()
    width, height = manifest.sprite_sheet.frame_size
    font = circuit.font.get_rect()
    glyph_width, glyph_height = manifest.font.glyph_size
    per_row = font.width // glyph_width
    charset_rows = -(-len(manifest.font.charset) // per_row)
    pellets = (manifest.pellet_sprites.dot, manifest.pellet_sprites.energizer)

    for key, animation in manifest.animations.items():
        for col, row in animation.frames:
            assert sheet.contains((col * width, row * height, width, height)), key
    for value, rect in manifest.points.items():
        assert sheet.contains(rect), value
    for sprite in pellets:
        assert sprite is not None
        assert sheet.contains(sprite.rect)
    for first_row in (0, *manifest.font.blocks.values()):
        block = (0, first_row * glyph_height, per_row * glyph_width, charset_rows * glyph_height)
        assert font.contains(block)
    assert manifest.name == "Circuit"
    assert circuit.maze_image is not None
    assert circuit.maze_image.get_size() == VirtualScreen().surface.get_size()


def test_every_sound_key_has_a_sound_file(circuit: Theme) -> None:
    assert set(circuit.manifest.sounds) == set(SOUND_KEYS)
    for key, path in circuit.sound_paths.items():
        assert path.is_file(), key


def test_every_sound_decodes_in_the_mixer(themes_root: UseRoot) -> None:
    themes_root(PACKAGE_THEMES)
    pygame.mixer.init()
    try:
        lengths = {
            key: sound.get_length() for key, sound in ThemeLoader.load(THEME_NAME).sounds.items()
        }
    finally:
        pygame.mixer.quit()

    assert set(lengths) == set(SOUND_KEYS)
    assert all(length > 0 for length in lengths.values())


def test_sounds_are_mono_16_bit_at_the_mixer_rate(built: Path) -> None:
    for key in SOUND_KEYS:
        with wave.open(str(built / f"{key}.wav")) as sound:
            assert (sound.getnchannels(), sound.getsampwidth()) == (1, 2), key
            assert sound.getframerate() == SAMPLE_RATE, key


@pytest.mark.parametrize("key", SOUND_KEYS)
def test_sounds_start_and_end_without_a_click(sounds: dict[str, Sound], key: str) -> None:
    samples = sounds[key].samples

    assert abs(samples[0]) <= CLICK_FREE_STEP
    assert abs(samples[-1]) <= CLICK_FREE_STEP


@pytest.mark.parametrize("key", LOOPED_SOUNDS)
def test_looped_sounds_wrap_round_without_a_click(sounds: dict[str, Sound], key: str) -> None:
    # A looped sound's notes wrap their tails round to its start, so the last sample
    # leads smoothly back into the first one.
    samples = sounds[key].samples

    assert abs(samples[-1] - samples[0]) <= CLICK_FREE_STEP


def test_only_the_repeated_sounds_are_made_as_loops(sounds: dict[str, Sound]) -> None:
    looped = {key for key, sound in sounds.items() if sound.loop}

    assert set(sounds) == set(SOUND_KEYS)
    assert looped == set(LOOPED_SOUNDS)


def test_the_start_tune_ends_before_the_first_ready_pause_does(built: Path) -> None:
    # The tune plays while READY! shows before a new game's first round.
    with wave.open(str(built / "game_start.wav")) as sound:
        frames, rate = sound.getnframes(), sound.getframerate()

    assert frames * TICKS_PER_SECOND < READY_NEW_GAME_TICKS * rate


def test_the_death_animation_plays_once_within_the_death_time(circuit: Theme) -> None:
    death = circuit.manifest.animations["player.death"]

    assert not death.loop
    assert len(death.frames) * death.ticks_per_frame <= DEATH_ANIMATION_TICKS


def test_every_first_language_attract_line_ends_in_the_same_column(circuit: Theme) -> None:
    # Each name is followed by dashes and its quoted code name; the closing quotes
    # line up only when no line is too long for the header.
    attract = circuit.manifest.attract
    assert attract is not None
    ends = set()
    for ghost in attract.ghosts:
        line = ghost.lines[0]
        dashes = attract_dash_count(line.name, line.nickname, attract.header)
        ends.add(len(line.name) + dashes + len(line.nickname) + 2)

    assert len(ends) == 1


def test_a_headless_game_runs_with_the_theme(circuit: Theme) -> None:
    # The arrow keys steer the player round its lap, so the game draws the player,
    # the bugs, their frightened and homing looks, score pop-ups and the death.
    scene = PlayScene(circuit, on_exit=lambda: None)
    surface = VirtualScreen().surface
    lap = list(LAP)
    held: int | None = None
    frightened = homing = False

    for _ in range(GAME_TICKS):
        here = scene.world.player.tile
        if here == lap[0]:
            lap = lap[1:] or list(LAP)
        direction = _first_step(scene.world.maze, here, lap[0])
        key = None if direction is None else ARROW_KEYS[direction]
        if key != held:
            if held is not None:
                scene.handle_event(pygame.event.Event(pygame.KEYUP, key=held))
            if key is not None:
                scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
            held = key
        scene.update()
        scene.draw(surface)
        ghosts = scene.world.ghosts.values()
        frightened |= any(ghost.is_frightened for ghost in ghosts)
        homing |= any(ghost.is_eyes for ghost in ghosts)

    assert scene.world.scores.score > 0
    assert (frightened, homing) == (True, True)


def test_the_tool_refuses_a_folder_holding_other_files(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")

    with pytest.raises(BuildError, match=r"notes\.txt"):
        build_theme(tmp_path)

    assert _names(tmp_path) == ["notes.txt"]


def test_main_reports_a_refused_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")

    assert main(["--out", str(tmp_path)]) == 1
    assert "notes.txt" in capsys.readouterr().err
