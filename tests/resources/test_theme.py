import json
import shutil
import wave
from collections.abc import Callable
from importlib.resources.abc import Traversable
from pathlib import Path
from zipfile import Path as ZipPath
from zipfile import ZipFile

import pygame
import pytest

from pacman.app import App, main
from pacman.config.settings import DEFAULT_THEME_NAME
from pacman.core.direction import Direction
from pacman.domain.enums import BonusKind, GhostId
from pacman.domain.maze import Maze
from pacman.rendering.maze_view import render_wall_art
from pacman.resources.manifest import (
    PelletSprite,
    PelletSprites,
    PelletStyle,
    ThemeError,
    ThemeManifest,
)
from pacman.resources.theme import NO_THEME_MESSAGE, ThemeLoader
from tests.conftest import SYNTHETIC_ROOT

# Animation keys every theme manifest must provide.
_DIRECTIONS = tuple(direction.name.lower() for direction in Direction)
_ANIMATIONS = (
    "player.death",
    "ghost.frightened",
    "ghost.flashing",
    *(f"player.move.{direction}" for direction in _DIRECTIONS),
    *(f"ghost.eyes.{direction}" for direction in _DIRECTIONS),
    *(
        f"ghost.{ghost.name.lower()}.move.{direction}"
        for ghost in GhostId
        for direction in _DIRECTIONS
    ),
    *(f"bonus.{bonus.name.lower()}" for bonus in BonusKind),
)
_CHARSET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!-./:" '
_COLORS = ("background", "wall", "door", "pellet", "text", "text_accent", "wall_flash")
_SOUNDS = (
    "munch_a",
    "munch_b",
    "energizer",
    "fright_loop",
    "eyes_loop",
    "siren_1",
    "siren_2",
    "siren_3",
    "siren_4",
    "siren_5",
    "ghost_eaten",
    "bonus_eaten",
    "extra_life",
    "death",
    "game_start",
)


@pytest.fixture
def theme_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "sample"
    folder.mkdir()
    pygame.image.save(pygame.Surface((16, 16)), folder / "sprites.png")
    pygame.image.save(pygame.Surface((8 * len(_CHARSET), 8)), folder / "font.png")
    with wave.open(str(folder / "silence.wav"), "wb") as sound:
        sound.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        sound.writeframes(b"\0\0" * 220)
    data = {
        "name": "sample",
        "version": 1,
        "sprite_sheet": {"file": "sprites.png", "frame_size": [16, 16]},
        "animations": {
            key: {"frames": [[0, 0]], "ticks_per_frame": 1, "loop": True} for key in _ANIMATIONS
        },
        "font": {"file": "font.png", "glyph_size": [8, 8], "charset": _CHARSET},
        "colors": dict.fromkeys(_COLORS, "#123456"),
        "sounds": dict.fromkeys(_SOUNDS, "silence.wav"),
    }
    (folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_manifest_reports_independent_problems_together(theme_folder: Path) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    del data["animations"]["player.death"]
    data["animations"]["ghost.frightened"]["frames"] = [[1, 0], [-1, 0]]
    data["font"]["charset"] = _CHARSET[1:]
    data["colors"]["wall"] = "#ggg000"
    data["sounds"]["death"] = "missing.wav"
    with pytest.raises(ThemeError) as error:
        ThemeManifest.from_dict(data, theme_folder)

    for problem in (
        "animations.player.death",
        "animations.ghost.frightened.frames[0]",
        "animations.ghost.frightened.frames[1]",
        "font.charset",
        "'A'",
        "colors.wall",
        "sounds.death",
        "missing.wav",
    ):
        assert problem in str(error.value)


def test_manifest_door_offset_is_optional_and_validated(theme_folder: Path) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    assert ThemeManifest.from_dict(data, theme_folder).door_offset_y == 0
    data["door_offset_y"] = 2
    assert ThemeManifest.from_dict(data, theme_folder).door_offset_y == 2
    data["door_offset_y"] = 8
    with pytest.raises(ThemeError, match="door_offset_y"):
        ThemeManifest.from_dict(data, theme_folder)


def test_manifest_pellets_are_optional_and_validated(theme_folder: Path) -> None:
    # The manifest's `pellets` section is optional.
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    assert ThemeManifest.from_dict(data, theme_folder).pellets == PelletStyle()
    data["pellets"] = {
        "dot_size": 2,
        "dot_offset": [3, 3],
        "energizer_rows": [4, 6, 8, 8, 8, 8, 6, 4],
    }
    pellets = ThemeManifest.from_dict(data, theme_folder).pellets
    assert pellets.energizer_rows == (4, 6, 8, 8, 8, 8, 6, 4)
    assert pellets.dot_offset == (3, 3)
    bad_tables: list[dict[str, object]] = [
        {"dot_size": 0},
        {"dot_size": 2, "dot_offset": [7, 0]},
        {"dot_offset": "x"},
        {"energizer_rows": [9]},
        {"energizer_rows": []},
    ]
    for bad in bad_tables:
        data["pellets"] = bad
        with pytest.raises(ThemeError, match="pellets"):
            ThemeManifest.from_dict(data, theme_folder)


def test_manifest_rejects_a_font_without_room_for_its_charset(theme_folder: Path) -> None:
    pygame.image.save(pygame.Surface((8, 8)), theme_folder / "font.png")
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    with pytest.raises(ThemeError, match=r"font\.charset.*glyph"):
        ThemeManifest.from_dict(data, theme_folder)


type _UseRoot = Callable[[Traversable | None], None]


def test_loader_reads_theme_with_and_without_mixer(
    theme_folder: Path, themes_root: _UseRoot
) -> None:
    themes_root(theme_folder.parent)
    pygame.mixer.quit()
    theme = ThemeLoader.load("sample")
    assert theme.sprite_sheet.get_size() == (16, 16)
    assert theme.font.get_size() == (8 * len(_CHARSET), 8)
    assert theme.manifest.animations["player.death"].frames == ((0, 0),)
    assert theme.colors["wall"] == (18, 52, 86)
    assert theme.sound_paths["death"] == theme_folder / "silence.wav"
    assert not theme.sounds

    pygame.mixer.init()
    try:
        with_sound = ThemeLoader.load("sample")
        assert set(with_sound.sounds) == set(_SOUNDS)
        assert with_sound.sounds["death"].get_length() > 0
    finally:
        pygame.mixer.quit()


def test_loader_handles_zipped_resources(theme_folder: Path, themes_root: _UseRoot) -> None:
    archive_path = theme_folder.parent / "themes.zip"
    with ZipFile(archive_path, "w") as archive:
        for asset in theme_folder.iterdir():
            archive.write(asset, asset.relative_to(theme_folder.parent))

    with ZipFile(archive_path) as archive:
        themes_root(ZipPath(archive))
        theme = ThemeLoader.load("sample")
        assert theme.sprite_sheet.get_size() == (16, 16)
        assert theme.sound_paths["death"].read_bytes().startswith(b"RIFF")


def test_loads_every_local_theme(themes_root: _UseRoot) -> None:
    # Every theme folder present in the package loads (none in a fresh clone).
    themes_root(None)
    for name in ThemeLoader.available():
        assert ThemeLoader.load(name).manifest.name


def test_loads_the_synthetic_test_theme_as_the_default() -> None:
    assert ThemeLoader.available() == (DEFAULT_THEME_NAME,)
    assert ThemeLoader.load(DEFAULT_THEME_NAME).manifest.name == "Synthetic"


def test_cli_loads_selected_theme(
    theme_folder: Path, tmp_path: Path, themes_root: _UseRoot
) -> None:
    themes_root(theme_folder.parent)
    screenshot = tmp_path / "capture.png"
    args = ["--theme", "sample", "--screenshot", str(screenshot), "--ticks", "0"]
    assert main(args) == 0
    assert screenshot.is_file()

    (theme_folder / "sprites.png").unlink()
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2


def test_cli_explains_how_to_create_a_theme_when_there_is_none(
    tmp_path: Path, themes_root: _UseRoot, capsys: pytest.CaptureFixture[str]
) -> None:
    # A fresh clone ships no theme.
    themes_root(tmp_path)
    shot = ["--screenshot", str(tmp_path / "x.png"), "--ticks", "0"]  # never opens a window
    for args in (["--theme", "missing", *shot], shot):
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code == 1
        assert NO_THEME_MESSAGE in capsys.readouterr().err
    assert "tools.make_theme" in NO_THEME_MESSAGE


def test_test_pattern_runs_without_any_theme(tmp_path: Path, themes_root: _UseRoot) -> None:
    themes_root(tmp_path)
    shot = tmp_path / "pattern.png"
    assert main(["--test-pattern", "--screenshot", str(shot), "--ticks", "0"]) == 0
    assert shot.is_file()


def test_a_missing_default_falls_back_to_another_local_theme(
    tmp_path: Path, themes_root: _UseRoot, caplog: pytest.LogCaptureFixture
) -> None:
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, tmp_path / "mine")
    themes_root(tmp_path)
    app = App()
    assert app.theme is not None
    assert "'mine'" in caplog.text


def test_theme_maze_image_is_optional(themes_root: _UseRoot, tmp_path: Path) -> None:
    # maze.png in a theme folder is optional.
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, tmp_path / "mine")
    (tmp_path / "mine" / "maze.png").unlink()
    themes_root(tmp_path)
    assert ThemeLoader.load("mine").maze_image is None
    image = pygame.Surface((224, 288), pygame.SRCALPHA)
    pygame.image.save(image, str(tmp_path / "mine" / "maze.png"))
    assert ThemeLoader.load("mine").maze_image is not None


def test_synthetic_maze_png_is_the_generated_wall_art() -> None:
    # The test theme's maze.png is the generated wall art, pixel for pixel.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    assert theme.maze_image is not None
    expected = render_wall_art(Maze.classic(), theme.colors["wall"])
    assert pygame.image.tobytes(theme.maze_image, "RGBA") == pygame.image.tobytes(expected, "RGBA")


def test_manifest_points_are_optional_and_validated(theme_folder: Path) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    assert not ThemeManifest.from_dict(data, theme_folder).points
    data["points"] = {"200": [0, 0, 15, 7]}
    assert ThemeManifest.from_dict(data, theme_folder).points == {"200": (0, 0, 15, 7)}
    for bad in ({"201": [0, 0, 1, 1]}, {"200": [0, 0, 17, 7]}, {"200": [0, 0, 1]}):
        data["points"] = bad
        with pytest.raises(ThemeError, match="points"):
            ThemeManifest.from_dict(data, theme_folder)


def test_synthetic_sheet_holds_popups_round_frame_and_pellet_cells() -> None:
    # Score popups, the round frame and pellet pictures are on the sheet.
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    sprites = theme.manifest.pellet_sprites
    assert sprites.dot is not None and sprites.energizer is not None
    # Both pellets are whole 8 x 8 tile cells drawn at the tile's origin; the dot is
    # the 2 x 2 block in the middle of its cell and the cells do not overlap.
    assert tuple(sprites.dot.rect[2:]) == (8, 8) and tuple(sprites.dot.offset) == (0, 0)
    assert tuple(sprites.energizer.rect[2:]) == (8, 8)
    assert not pygame.Rect(sprites.dot.rect).colliderect(sprites.energizer.rect)
    cell = theme.sprite_sheet.subsurface(sprites.dot.rect)
    lit = {(x, y) for x in range(8) for y in range(8) if cell.get_at((x, y)).a}
    assert lit == {(x, y) for x in (3, 4) for y in (3, 4)}
    assert "player.round" in theme.manifest.animations
    for rect in theme.manifest.points.values():
        popup = theme.sprite_sheet.subsurface(rect)
        assert any(popup.get_at((x, y)).a for x in range(rect[2]) for y in range(rect[3]))
    assert set(theme.manifest.points) == {"200", "400", "800", "1600", "100", "300", "500"} | {
        "700",
        "1000",
        "2000",
        "3000",
        "5000",
    }


def test_manifest_pellet_sprites_are_optional_and_validated(theme_folder: Path) -> None:
    # The manifest's `pellet_sprites` section is optional.
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    assert ThemeManifest.from_dict(data, theme_folder).pellet_sprites == PelletSprites()
    data["pellet_sprites"] = {
        "dot": {"rect": [0, 0, 2, 2], "offset": [3, 3]},
        "energizer": {"rect": [8, 0, 8, 8]},
    }
    sprites = ThemeManifest.from_dict(data, theme_folder).pellet_sprites
    assert sprites.dot == PelletSprite((0, 0, 2, 2), (3, 3))
    assert sprites.energizer == PelletSprite((8, 0, 8, 8), (0, 0))
    bad_tables: list[dict[str, object]] = [
        {"dot": {"rect": [0, 0, 2]}},
        {"dot": {"rect": [0, 0, 2, 2], "offset": [7, 0]}},
        {"energizer": {"rect": [0, 0, 9, 8]}},
        {"dot": {"rect": [0, 0, 2, 2], "offset": "x"}},
        {"ring": {"rect": [0, 0, 2, 2]}},
    ]
    for bad in bad_tables:
        data["pellet_sprites"] = bad
        with pytest.raises(ThemeError, match="pellet_sprites"):
            ThemeManifest.from_dict(data, theme_folder)


def test_missing_theme_falls_back_to_default_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = App(theme="no_such_local_theme")
    assert app.theme is not None
    assert app.theme.manifest.name == ThemeLoader.load(DEFAULT_THEME_NAME).manifest.name
    assert "no_such_local_theme" in caplog.text


def test_manifest_accepts_font_blocks_and_rejects_bad_ones(theme_folder: Path) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["font"]["blocks"] = {"#ffffff": 0}
    assert ThemeManifest.from_dict(data, theme_folder).font.blocks == {"#FFFFFF": 0}

    data["font"]["blocks"] = {"white": 0, "#000000": 5}
    with pytest.raises(ThemeError, match=r"(?s)font\.blocks\.white.*font\.blocks\.#000000"):
        ThemeManifest.from_dict(data, theme_folder)
