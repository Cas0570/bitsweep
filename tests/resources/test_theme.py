import json
import os
import shutil
import wave
from dataclasses import replace
from pathlib import Path
from zipfile import Path as ZipPath
from zipfile import ZipFile

import pygame
import pytest

from bitsweep.app import App, main
from bitsweep.config import settings
from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.direction import Direction
from bitsweep.domain.enums import BonusKind, GhostId
from bitsweep.domain.maze import Maze
from bitsweep.rendering.maze_view import render_wall_art
from bitsweep.resources import theme as theme_module
from bitsweep.resources.manifest import (
    PelletSprite,
    PelletSprites,
    PelletStyle,
    ThemeError,
    ThemeManifest,
)
from bitsweep.resources.theme import ThemeLoader, ThemeNotFoundError, no_theme_message
from tests.conftest import SYNTHETIC_ROOT
from tests.support.app_state import app_theme
from tests.support.local_themes import UseRoot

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


def test_loader_reads_theme_with_and_without_mixer(
    theme_folder: Path, themes_root: UseRoot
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


def test_a_too_deeply_nested_manifest_is_a_theme_error(
    theme_folder: Path, themes_root: UseRoot
) -> None:
    # The JSON parser gives up on very deep nesting; that is a broken theme, not a crash.
    (theme_folder / "manifest.json").write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    themes_root(theme_folder.parent)
    with pytest.raises(ThemeError, match=r"manifest\.json"):
        ThemeLoader.load("sample")


def test_loader_handles_zipped_resources(theme_folder: Path, themes_root: UseRoot) -> None:
    archive_path = theme_folder.parent / "themes.zip"
    with ZipFile(archive_path, "w") as archive:
        for asset in theme_folder.iterdir():
            archive.write(asset, asset.relative_to(theme_folder.parent))

    with ZipFile(archive_path) as archive:
        themes_root(ZipPath(archive))
        theme = ThemeLoader.load("sample")
        assert theme.sprite_sheet.get_size() == (16, 16)
        assert theme.sound_paths["death"].read_bytes().startswith(b"RIFF")


def test_loads_every_local_theme(themes_root: UseRoot) -> None:
    # Every theme the game can find loads: the shipped one and any local or user theme.
    themes_root(None)
    for name in ThemeLoader.available():
        assert ThemeLoader.load(name).manifest.name


def test_loads_the_synthetic_test_theme_as_the_default() -> None:
    assert ThemeLoader.available() == (DEFAULT_THEME_NAME,)
    assert ThemeLoader.load(DEFAULT_THEME_NAME).manifest.name == "Synthetic"


def test_cli_loads_selected_theme(theme_folder: Path, tmp_path: Path, themes_root: UseRoot) -> None:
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
    tmp_path: Path, themes_root: UseRoot, capsys: pytest.CaptureFixture[str]
) -> None:
    # With no theme anywhere the game names the theme command and where its themes go.
    themes_root(tmp_path)
    shot = ["--screenshot", str(tmp_path / "x.png"), "--ticks", "0"]  # never opens a window
    for args in (["--theme", "missing", *shot], shot):
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code == 1
        assert no_theme_message() in capsys.readouterr().err
    assert "bitsweep-make-theme your.zip" in no_theme_message()
    assert str(settings.USER_THEMES_DIR) in no_theme_message()


def test_test_pattern_runs_without_any_theme(tmp_path: Path, themes_root: UseRoot) -> None:
    themes_root(tmp_path)
    shot = tmp_path / "pattern.png"
    assert main(["--test-pattern", "--screenshot", str(shot), "--ticks", "0"]) == 0
    assert shot.is_file()


def test_a_missing_default_falls_back_to_another_local_theme(
    tmp_path: Path, themes_root: UseRoot, caplog: pytest.LogCaptureFixture
) -> None:
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, tmp_path / "mine")
    themes_root(tmp_path)
    app = App()
    assert app.theme is not None
    assert "'mine'" in caplog.text


def test_theme_maze_image_is_optional(themes_root: UseRoot, tmp_path: Path) -> None:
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


@pytest.mark.parametrize("name", ["", ".", "..", "../x", "a/b", "a\\b", "C:x", "bad\0name"])
def test_loader_rejects_a_theme_name_that_is_not_a_single_folder(
    name: str, theme_folder: Path, themes_root: UseRoot
) -> None:
    themes_root(theme_folder.parent)
    with pytest.raises(ThemeError, match="single folder name") as error:
        ThemeLoader.load(name)
    assert not isinstance(error.value, ThemeNotFoundError)


def test_loader_reports_a_corrupt_manifest(theme_folder: Path, themes_root: UseRoot) -> None:
    themes_root(theme_folder.parent)
    (theme_folder / "manifest.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ThemeError, match=r"sample/manifest\.json"):
        ThemeLoader.load("sample")


def test_loader_reports_an_image_that_fails_to_load(
    theme_folder: Path, themes_root: UseRoot
) -> None:
    themes_root(theme_folder.parent)
    # Keep the PNG signature and size header the manifest checks; drop the pixel data.
    font = theme_folder / "font.png"
    font.write_bytes(font.read_bytes()[:33])
    (theme_folder / "maze.png").write_bytes(b"not a png either")
    with pytest.raises(ThemeError) as error:
        ThemeLoader.load("sample")
    assert "font.file (font.png)" in str(error.value)
    assert "maze_image.file (maze.png)" in str(error.value)
    assert "sprite_sheet" not in str(error.value)


def test_loader_reports_a_missing_image(theme_folder: Path, themes_root: UseRoot) -> None:
    themes_root(theme_folder.parent)
    (theme_folder / "sprites.png").unlink()
    with pytest.raises(ThemeError, match=r"sprite_sheet\.file.*sprites\.png"):
        ThemeLoader.load("sample")


def test_loader_reports_a_sound_that_fails_to_decode(
    theme_folder: Path, themes_root: UseRoot
) -> None:
    themes_root(theme_folder.parent)
    (theme_folder / "broken.wav").write_bytes(b"not a wav")
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["sounds"]["death"] = "broken.wav"
    (theme_folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
    pygame.mixer.init()
    try:
        with pytest.raises(ThemeError) as error:
            ThemeLoader.load("sample")
    finally:
        pygame.mixer.quit()
    assert "sounds.death (broken.wav)" in str(error.value)
    assert "sounds.munch_a" not in str(error.value)


@pytest.mark.parametrize(
    ("key", "value", "problem"),
    [
        ("name", "  ", "name: expected a non-empty string"),
        ("name", 3, "name: expected a non-empty string"),
        ("version", 2, "version: expected schema version 1"),
        ("version", True, "version: expected schema version 1"),
    ],
)
def test_manifest_rejects_a_bad_name_or_version(
    theme_folder: Path, key: str, value: object, problem: str
) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data[key] = value
    with pytest.raises(ThemeError, match=problem):
        ThemeManifest.from_dict(data, theme_folder)


def _attract_ghost(**changes: object) -> dict[str, object]:
    ghost: dict[str, object] = {
        "animation": "ghost.chaser.move.right",
        "color": "#ff0000",
        "lines": [["CHASER", "RED"]],
    }
    return {**ghost, **changes}


def test_manifest_reads_a_valid_attract_section(theme_folder: Path) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    assert ThemeManifest.from_dict(data, theme_folder).attract is None
    data["attract"] = {"header": "CHARACTER / NICKNAME", "ghosts": [_attract_ghost()]}
    attract = ThemeManifest.from_dict(data, theme_folder).attract
    assert attract is not None
    assert attract.header == "CHARACTER / NICKNAME"
    assert attract.ghosts[0].color == "#FF0000"
    assert attract.ghosts[0].animation == "ghost.chaser.move.right"
    assert [(line.name, line.nickname) for line in attract.ghosts[0].lines] == [("CHASER", "RED")]


@pytest.mark.parametrize(
    ("attract", "problem"),
    [
        ("x", "attract: expected an object"),
        ({"header": "HEADER", "ghosts": [_attract_ghost()]}, "attract.header: needs an M"),
        ({"header": "lower M", "ghosts": [_attract_ghost()]}, "attract.header: expected a non"),
        ({"header": "M", "ghosts": []}, "attract.ghosts: expected a non-empty list"),
        ({"header": "M", "ghosts": [3]}, r"attract.ghosts\[0\]: expected an object"),
        (
            {"header": "M", "ghosts": [_attract_ghost(animation="ghost.nobody")]},
            r"attract.ghosts\[0\].animation: expected a known animation key",
        ),
        (
            {"header": "M", "ghosts": [_attract_ghost(color="red")]},
            r"attract.ghosts\[0\].color: expected a #RRGGBB color",
        ),
        (
            {"header": "M", "ghosts": [_attract_ghost(lines=[])]},
            r"attract.ghosts\[0\].lines: expected a non-empty list",
        ),
        (
            {"header": "M", "ghosts": [_attract_ghost(lines=[["ONLY"]])]},
            r"attract.ghosts\[0\].lines\[0\]: expected \[name, nickname\]",
        ),
        (
            {"header": "M", "ghosts": [_attract_ghost(lines=[["A", '"B"']])]},
            r"attract.ghosts\[0\].lines\[0\]\[1\]: plain text only",
        ),
        (
            {
                "header": "M",
                "ghosts": [_attract_ghost(), _attract_ghost(lines=[["A", "B"], ["C", "D"]])],
            },
            "attract.ghosts: every ghost needs the same number of lines",
        ),
    ],
)
def test_manifest_rejects_a_bad_attract_section(
    theme_folder: Path, attract: object, problem: str
) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["attract"] = attract
    with pytest.raises(ThemeError, match=problem):
        ThemeManifest.from_dict(data, theme_folder)


@pytest.mark.parametrize(
    ("blocks", "problem"),
    [
        ([], "font.blocks: expected an object of #RRGGBB to glyph row"),
        ({"#000000": -1}, "font.blocks.#000000: expected a glyph row of 0 or more"),
        ({"#000000": True}, "font.blocks.#000000: expected a glyph row of 0 or more"),
    ],
)
def test_manifest_rejects_bad_font_block_shapes(
    theme_folder: Path, blocks: object, problem: str
) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["font"]["blocks"] = blocks
    with pytest.raises(ThemeError, match=problem):
        ThemeManifest.from_dict(data, theme_folder)


@pytest.mark.parametrize(
    "rect",
    [[0, 0, 2], [0, 0, 2.0, 2], [0, 0, True, 2], [-1, 0, 2, 2], [0, 0, 0, 2], [15, 0, 2, 2]],
)
def test_manifest_rejects_a_pellet_rect_outside_the_sheet(
    theme_folder: Path, rect: list[object]
) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["pellet_sprites"] = {"dot": {"rect": rect}}
    with pytest.raises(ThemeError, match=r"pellet_sprites\.dot\.rect"):
        ThemeManifest.from_dict(data, theme_folder)


@pytest.mark.parametrize(
    ("pellets", "problem"),
    [
        ({"dot_size": True}, "pellets.dot_size"),
        ({"dot_size": 9}, "pellets.dot_size"),
        ({"dot_offset": [-1, 0]}, "pellets.dot_offset"),
        ({"energizer_rows": [1, 2, 3, 4, 5, 6, 7, 8, 8]}, "pellets.energizer_rows"),
        ({"energizer_rows": "x"}, "pellets.energizer_rows"),
        ([], "pellets: expected an object"),
    ],
)
def test_manifest_rejects_more_bad_pellet_styles(
    theme_folder: Path, pellets: object, problem: str
) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["pellets"] = pellets
    with pytest.raises(ThemeError, match=problem):
        ThemeManifest.from_dict(data, theme_folder)


def test_manifest_keeps_a_valid_pellet_size_with_its_default_offset(theme_folder: Path) -> None:
    data = json.loads((theme_folder / "manifest.json").read_text(encoding="utf-8"))
    data["pellets"] = {"dot_size": 3}
    pellets = ThemeManifest.from_dict(data, theme_folder).pellets
    assert pellets.dot_size == 3
    assert pellets.dot_offset == PelletStyle().dot_offset
    assert pellets.energizer_rows is None


def _copy_theme(folder: Path, label: str) -> None:
    """Copy the synthetic theme to ``folder``, shown under the name ``label``."""
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, folder)
    manifest = folder / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["name"] = label
    manifest.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def two_places(
    tmp_path: Path, themes_root: UseRoot, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    """Read themes from a stand-in for the package's folder and from the user theme folder."""
    shipped, user = tmp_path / "shipped", tmp_path / "user"
    shipped.mkdir()
    user.mkdir()
    monkeypatch.setattr(theme_module, "files", lambda package: shipped)
    monkeypatch.setattr(settings, "USER_THEMES_DIR", user)
    themes_root(None)
    return shipped, user


def test_user_themes_are_listed_with_the_shipped_ones(two_places: tuple[Path, Path]) -> None:
    shipped, user = two_places
    _copy_theme(shipped / "arcade", "Shipped arcade")
    _copy_theme(shipped / "shared", "Shipped shared")
    _copy_theme(user / "shared", "User shared")
    _copy_theme(user / "mine", "User mine")
    (user / "notes").mkdir()  # a folder without a manifest is no theme
    # Sorted, and a name in both places is listed once.
    assert ThemeLoader.available() == ("arcade", "mine", "shared")
    assert ThemeLoader.load("arcade").manifest.name == "Shipped arcade"
    assert ThemeLoader.load("mine").manifest.name == "User mine"


def test_a_user_theme_is_used_instead_of_a_shipped_one_with_the_same_name(
    two_places: tuple[Path, Path],
) -> None:
    shipped, user = two_places
    _copy_theme(shipped / "shared", "Shipped shared")
    _copy_theme(user / "shared", "User shared")
    assert ThemeLoader.load("shared").manifest.name == "User shared"
    shutil.rmtree(user / "shared")
    assert ThemeLoader.load("shared").manifest.name == "Shipped shared"


def test_a_user_folder_without_a_manifest_does_not_hide_a_shipped_theme(
    two_places: tuple[Path, Path],
) -> None:
    shipped, user = two_places
    _copy_theme(shipped / "shared", "Shipped shared")
    (user / "shared").mkdir()
    assert ThemeLoader.load("shared").manifest.name == "Shipped shared"
    # When it is the only folder of that name, loading it says what is wrong.
    (user / "half").mkdir()
    with pytest.raises(ThemeError, match=r"manifest\.json") as error:
        ThemeLoader.load("half")
    assert not isinstance(error.value, ThemeNotFoundError)


def test_the_user_theme_folder_setting_is_read_each_time(
    two_places: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _copy_theme(tmp_path / "elsewhere" / "moved", "Moved")
    assert ThemeLoader.available() == ()
    monkeypatch.setattr(settings, "USER_THEMES_DIR", tmp_path / "elsewhere")
    assert ThemeLoader.available() == ("moved",)
    assert ThemeLoader.load("moved").manifest.name == "Moved"


def test_a_missing_user_theme_folder_is_simply_empty(
    two_places: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shipped, _ = two_places
    _copy_theme(shipped / "arcade", "Shipped arcade")
    monkeypatch.setattr(settings, "USER_THEMES_DIR", tmp_path / "never-made")
    assert ThemeLoader.available() == ("arcade",)
    with pytest.raises(ThemeNotFoundError):
        ThemeLoader.load("mine")


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs POSIX permissions")
def test_an_unreadable_user_theme_folder_holds_no_themes(
    two_places: tuple[Path, Path],
) -> None:
    shipped, user = two_places
    _copy_theme(shipped / "arcade", "Shipped arcade")
    _copy_theme(user / "mine", "User mine")
    user.chmod(0)
    try:
        assert ThemeLoader.available() == ("arcade",)
        assert ThemeLoader.load("arcade").manifest.name == "Shipped arcade"
        with pytest.raises(ThemeNotFoundError):
            ThemeLoader.load("mine")
    finally:
        user.chmod(0o755)


def test_a_chosen_root_is_the_only_folder_read(
    two_places: tuple[Path, Path], tmp_path: Path, themes_root: UseRoot
) -> None:
    _, user = two_places
    _copy_theme(user / "mine", "User mine")
    _copy_theme(tmp_path / "only" / "solo", "Solo")
    themes_root(tmp_path / "only")
    assert ThemeLoader.available() == ("solo",)
    with pytest.raises(ThemeNotFoundError):
        ThemeLoader.load("mine")


def test_searches_tells_where_the_game_finds_themes(
    two_places: tuple[Path, Path], tmp_path: Path, themes_root: UseRoot
) -> None:
    shipped, user = two_places
    assert ThemeLoader.searches(user)
    assert ThemeLoader.searches(user / ".." / "user")
    assert ThemeLoader.searches(shipped)
    assert not ThemeLoader.searches(tmp_path / "elsewhere")
    themes_root(tmp_path / "elsewhere")
    assert ThemeLoader.searches(tmp_path / "elsewhere")
    assert not ThemeLoader.searches(user)


def test_the_game_plays_a_theme_from_the_user_theme_folder(
    two_places: tuple[Path, Path], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _, user = two_places
    _copy_theme(user / "mine", "User mine")
    assert app_theme(App(theme="mine")).manifest.name == "User mine"
    assert not caplog.records  # no fallback warning
    shot = tmp_path / "mine.png"
    assert main(["--theme", "mine", "--screenshot", str(shot), "--ticks", "0"]) == 0
    assert shot.is_file()


def test_no_theme_anywhere_names_the_theme_command(
    two_places: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--screenshot", str(tmp_path / "unused.png"), "--ticks", "0"])
    assert error.value.code == 1
    assert no_theme_message() in capsys.readouterr().err


def test_converted_theme_keeps_everything_but_the_picture_format() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    window = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    try:
        converted = theme.converted()
        window_rgb = window.get_masks()[:3]
    finally:
        pygame.display.quit()
    assert converted.manifest is theme.manifest
    assert converted.colors is theme.colors
    assert converted.sounds is theme.sounds
    assert converted.sound_paths is theme.sound_paths
    pictures = (
        (theme.sprite_sheet, converted.sprite_sheet),
        (theme.font, converted.font),
        (theme.maze_image, converted.maze_image),
    )
    for before, after in pictures:
        assert before is not None and after is not None
        assert after.get_size() == before.get_size()
        assert after.get_flags() & pygame.SRCALPHA
        assert after.get_masks()[:3] == window_rgb
        assert pygame.image.tobytes(after, "RGBA") == pygame.image.tobytes(before, "RGBA")


def test_converting_a_theme_without_maze_artwork_keeps_it_without() -> None:
    theme = replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    try:
        assert theme.converted().maze_image is None
    finally:
        pygame.display.quit()
