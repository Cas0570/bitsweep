"""Theme pictures converted to the window's pixel format draw exactly the same pixels."""

import hashlib
import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pygame
import pytest

from bitsweep.app import App
from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.data.high_score_store import HighScoreStore
from bitsweep.data.replay_store import ReplayStore
from bitsweep.rendering.screen import VirtualScreen
from tests.conftest import SYNTHETIC_ROOT
from tests.support.app_state import app_theme
from tests.support.local_themes import UseRoot
from tests.support.pygame_events import key_down

# A copy of the synthetic theme whose pictures have soft, see-through edges.
_SOFT = "soft"
_MOVES = (pygame.K_LEFT, pygame.K_UP, pygame.K_RIGHT, pygame.K_DOWN)


@pytest.fixture
def window() -> Iterator[pygame.Surface]:
    """Open a window: converting a picture needs one to take the pixel format from."""
    window = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    yield window
    pygame.display.quit()


def _soften(image: pygame.Surface) -> None:
    """Give the picture's pixels many different alpha values; clear pixels stay clear."""
    width, height = image.get_size()
    shades = pygame.Surface((width, height), pygame.SRCALPHA)
    for x in range(width):
        shades.fill((255, 255, 255, 40 + x * 37 % 216), (x, 0, 1, height))
    image.blit(shades, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)


def _soft_theme(folder: Path) -> None:
    """Copy the synthetic theme with soft pictures and a pre-coloured block for the text colour."""
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, folder)
    for name in ("sprites.png", "maze.png"):
        image = pygame.image.load(folder / name)
        _soften(image)
        pygame.image.save(image, folder / name)
    font = pygame.image.load(folder / "font.png")
    width, height = font.get_size()
    with_block = pygame.Surface((width, 2 * height), pygame.SRCALPHA)
    with_block.blit(font, (0, 0))
    with_block.blit(font, (0, height))
    with_block.fill((255, 140, 60), (0, height, width, height), special_flags=pygame.BLEND_RGB_MULT)
    _soften(with_block)
    pygame.image.save(with_block, folder / "font.png")
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    glyph_height = manifest["font"]["glyph_size"][1]
    manifest["font"]["blocks"] = {manifest["colors"]["text"]: height // glyph_height}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _app(tmp_path: Path, label: str, theme: str, *, maze_preview: bool = False) -> App:
    """Return an app with its own high score and replays, so two runs start out the same."""
    return App(
        theme=theme,
        maze_preview=maze_preview,
        replay_store=ReplayStore(tmp_path / label / "replays"),
        high_score_store=HighScoreStore(tmp_path / label / "high_score.dat"),
    )


def _frames(app: App) -> list[str]:
    """Drive the app's screens through one fixed script; return a fingerprint of each frame."""
    canvas = VirtualScreen().surface
    shots: list[str] = []

    def shoot(ticks: int = 0) -> None:
        for _ in range(ticks):
            app._scenes.update()
        app._scenes.draw(canvas)
        shots.append(hashlib.sha256(pygame.image.tobytes(canvas, "RGB")).hexdigest())

    theme = app_theme(app)
    shoot()
    shoot(30)  # main menu
    app._show_settings(theme)
    shoot()
    app._show_replay_list(theme)
    shoot()
    app._show_title(theme)
    for ticks in (0, 200, 300, 400, 500):  # title and its attract sequence
        shoot(ticks)
    app._start_game(theme)
    shoot()
    for key in _MOVES * 4:  # a game: ready, moving actors, pellets, HUD
        app._scenes.handle_event(key_down(key))
        for _ in range(4):
            shoot(40)
    return shots


@pytest.mark.parametrize("theme_name", [DEFAULT_THEME_NAME, _SOFT])
def test_converted_pictures_draw_every_screen_identically(
    theme_name: str, tmp_path: Path, themes_root: UseRoot, window: pygame.Surface
) -> None:
    root = tmp_path / "themes"
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, root / DEFAULT_THEME_NAME)
    _soft_theme(root / _SOFT)
    themes_root(root)
    plain = _app(tmp_path, "plain", theme_name)
    converted = _app(tmp_path, "converted", theme_name)
    converted._use_window_format()

    loaded, ready = app_theme(plain), app_theme(converted)
    for before, after in (
        (loaded.sprite_sheet, ready.sprite_sheet),
        (loaded.font, ready.font),
        (loaded.maze_image, ready.maze_image),
    ):
        assert before is not None and after is not None
        assert after.get_masks()[:3] == window.get_masks()[:3]
        # A loaded PNG keeps the file's byte order, so this really is another pixel format.
        assert before.get_masks() != after.get_masks()
    assert _frames(converted) == _frames(plain)


@pytest.mark.parametrize("theme_name", [DEFAULT_THEME_NAME, _SOFT])
def test_converted_pictures_draw_the_maze_preview_identically(
    theme_name: str, tmp_path: Path, themes_root: UseRoot, window: pygame.Surface
) -> None:
    root = tmp_path / "themes"
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, root / DEFAULT_THEME_NAME)
    _soft_theme(root / _SOFT)
    themes_root(root)
    frames: list[bytes] = []
    for label in ("plain", "converted"):
        app = _app(tmp_path, label, theme_name, maze_preview=True)
        if label == "converted":
            app._use_window_format()
        canvas = VirtualScreen().surface
        app._scenes.draw(canvas)
        frames.append(pygame.image.tobytes(canvas, "RGB"))
    assert frames[0] == frames[1]


def test_soft_theme_really_has_partly_see_through_pixels(
    tmp_path: Path, themes_root: UseRoot
) -> None:
    # Keeps the comparisons above honest: blending, not just copying, is what they compare.
    _soft_theme(tmp_path / _SOFT)
    themes_root(tmp_path)
    app = _app(tmp_path, "check", _SOFT)
    theme = app_theme(app)
    for picture in (theme.sprite_sheet, theme.font):
        alphas = {
            picture.get_at((x, y)).a
            for x in range(picture.get_width())
            for y in range(picture.get_height())
        }
        assert len(alphas - {0, 255}) > 10
    assert theme.manifest.font.blocks
