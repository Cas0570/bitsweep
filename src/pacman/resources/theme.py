"""Find local theme folders and load them into ready-to-draw assets."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import ClassVar

import pygame

from pacman.resources.manifest import ThemeError, ThemeManifest

_THEME_PACKAGE = "pacman.assets.themes"
_MAZE_IMAGE = "maze.png"
NO_THEME_MESSAGE = "No theme found: create one with `uv run python -m tools.make_theme your.zip`"


class ThemeNotFoundError(ThemeError):
    """Report that the requested packaged theme folder does not exist."""


class NoThemeError(ThemeNotFoundError):
    """Report that no theme folder exists at all (the repository ships none)."""

    def __init__(self) -> None:
        super().__init__([NO_THEME_MESSAGE])


@dataclass(frozen=True, slots=True)
class Theme:
    """Provide the validated manifest and the theme's loaded assets."""

    manifest: ThemeManifest
    sprite_sheet: pygame.Surface
    font: pygame.Surface
    colors: Mapping[str, tuple[int, int, int]]
    sound_paths: Mapping[str, Traversable]
    sounds: Mapping[str, pygame.mixer.Sound]
    maze_image: pygame.Surface | None = None


class ThemeLoader:
    """Load themes from resources in the installed package.

    Theme folders are local and gitignored; the repository ships none.
    """

    _root: ClassVar[Traversable | None] = None

    @classmethod
    def use_root(cls, root: Traversable | None) -> None:
        """Read theme folders from ``root`` instead of the package (``None`` restores it).

        Tests point the loader at a synthetic theme folder with this.
        """
        cls._root = root

    @classmethod
    def root(cls) -> Traversable:
        """Return the folder that holds the theme folders."""
        return files(_THEME_PACKAGE) if cls._root is None else cls._root

    @classmethod
    def available(cls) -> tuple[str, ...]:
        """Return the names of the theme folders that hold a manifest, sorted.

        Themes are local folders, so the result may be empty.
        """
        root = cls.root()
        if not root.is_dir():
            return ()
        return tuple(
            sorted(
                entry.name
                for entry in root.iterdir()
                if entry.is_dir() and entry.joinpath("manifest.json").is_file()
            )
        )

    @classmethod
    def load(cls, name: str) -> Theme:
        """Load a theme, decoding sounds only when the mixer is ready.

        A theme folder may hold an optional ``maze.png`` with transparent wall
        artwork that replaces the generated maze walls. Local, gitignored themes
        live in the same themes folder.
        """
        folder = cls._folder(name)
        manifest = ThemeManifest.from_dict(_read_manifest(folder, name), folder)
        problems: list[str] = []
        sheet = _load_image(folder.joinpath(manifest.sprite_sheet.file), "sprite_sheet", problems)
        font = _load_image(folder.joinpath(manifest.font.file), "font", problems)
        maze_image: pygame.Surface | None = None
        if folder.joinpath(_MAZE_IMAGE).is_file():
            maze_image = _load_image(folder.joinpath(_MAZE_IMAGE), "maze_image", problems)
        colors = {key: _rgb(value) for key, value in manifest.colors.items()}
        sound_paths = {key: folder.joinpath(value) for key, value in manifest.sounds.items()}
        sounds = _load_sounds(sound_paths, problems) if pygame.mixer.get_init() is not None else {}
        # A failed image load always records a problem; the None checks only narrow the types.
        if problems or sheet is None or font is None:
            raise ThemeError(problems)
        return Theme(
            manifest,
            sheet,
            font,
            MappingProxyType(colors),
            MappingProxyType(sound_paths),
            MappingProxyType(sounds),
            maze_image,
        )

    @classmethod
    def _folder(cls, name: str) -> Traversable:
        """Return the theme's folder; ``name`` must be one existing folder name.

        Raises:
            ThemeError: ``name`` is empty, a path or holds a NUL (no path traversal).
            ThemeNotFoundError: No folder has that name.
        """
        if (
            not name
            or name in {".", ".."}
            or PurePosixPath(name).name != name
            or PureWindowsPath(name).name != name
            or "\0" in name
        ):
            raise ThemeError([f"theme name must be a single folder name: {name!r}"])
        folder = cls.root().joinpath(name)
        if not folder.is_dir():
            raise ThemeNotFoundError([f"theme folder {name!r} was not found"])
        return folder


def _read_manifest(folder: Traversable, name: str) -> object:
    try:
        return json.loads(folder.joinpath("manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:  # RecursionError: nested too deeply
        raise ThemeError([f"{name}/manifest.json: {exc}"]) from exc


def _load_sounds(
    paths: Mapping[str, Traversable], problems: list[str]
) -> dict[str, pygame.mixer.Sound]:
    sounds: dict[str, pygame.mixer.Sound] = {}
    for key, path in paths.items():
        try:
            with path.open("rb") as stream:
                sounds[key] = pygame.mixer.Sound(file=stream)
        except (OSError, pygame.error) as exc:
            problems.append(f"sounds.{key} ({path.name}): {exc}")
    return sounds


def _load_image(path: Traversable, label: str, problems: list[str]) -> pygame.Surface | None:
    try:
        with path.open("rb") as stream:
            return pygame.image.load(stream, path.name)
    except (OSError, pygame.error) as exc:
        problems.append(f"{label}.file ({path.name}): {exc}")
        return None


def _rgb(value: str) -> tuple[int, int, int]:
    color = pygame.Color(value)
    return color.r, color.g, color.b
