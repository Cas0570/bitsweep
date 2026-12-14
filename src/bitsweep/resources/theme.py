"""Find theme folders, shipped and the user's own, and load them into ready-to-draw assets."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import ClassVar

import pygame

from bitsweep.config import settings
from bitsweep.resources.manifest import ThemeError, ThemeManifest

_THEME_PACKAGE = "bitsweep.assets.themes"
_MANIFEST = "manifest.json"
_MAZE_IMAGE = "maze.png"


def no_theme_message() -> str:
    """Return what to tell the user when no theme can be found at all."""
    return (
        f"No theme found: build one with `{settings.MAKE_THEME_COMMAND} your.zip`; "
        f"it is saved in {settings.USER_THEMES_DIR}"
    )


class ThemeNotFoundError(ThemeError):
    """Report that no theme folder has the requested name."""


class NoThemeError(ThemeNotFoundError):
    """Report that no theme folder exists at all (neither shipped nor the user's)."""

    def __init__(self) -> None:
        super().__init__([no_theme_message()])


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

    def converted(self) -> Theme:
        """Return a copy whose pictures use the open window's pixel format.

        Pictures in the window's format draw several times faster; the pixels they draw
        stay exactly the same. Call it only while a window is open.
        """
        return replace(
            self,
            sprite_sheet=self.sprite_sheet.convert_alpha(),
            font=self.font.convert_alpha(),
            maze_image=None if self.maze_image is None else self.maze_image.convert_alpha(),
        )


class ThemeLoader:
    """Find themes in the package and in the user's theme folder, and load them.

    The package ships its themes; the user's theme folder holds the ones built with the
    theme command. A user theme with the same name as a shipped one is used instead of it.
    """

    _root: ClassVar[Traversable | None] = None

    @classmethod
    def use_root(cls, root: Traversable | None) -> None:
        """Read theme folders only from ``root`` (``None`` restores the usual two places).

        Tests point the loader at a synthetic theme folder with this.
        """
        cls._root = root

    @classmethod
    def root(cls) -> Traversable:
        """Return the folder set with ``use_root``, else the package's own theme folder."""
        return files(_THEME_PACKAGE) if cls._root is None else cls._root

    @classmethod
    def roots(cls) -> tuple[Traversable, ...]:
        """Return the folders that hold theme folders, the one that wins a shared name first.

        The user theme folder is read when the call is made, so a changed setting applies.
        """
        if cls._root is not None:
            return (cls._root,)
        return (Path(settings.USER_THEMES_DIR), files(_THEME_PACKAGE))

    @classmethod
    def searches(cls, folder: Path) -> bool:
        """Return whether the themes inside ``folder`` can be selected by name."""
        target = folder.resolve()
        return any(Path(str(root)).resolve() == target for root in cls.roots())

    @classmethod
    def available(cls) -> tuple[str, ...]:
        """Return the names of the theme folders that hold a manifest, sorted, each once.

        A folder that cannot be read counts as holding no themes.
        """
        return tuple(sorted({name for root in cls.roots() for name in _theme_names(root)}))

    @classmethod
    def load(cls, name: str) -> Theme:
        """Load a theme, decoding sounds only when the mixer is ready.

        A theme folder may hold an optional ``maze.png`` with transparent wall
        artwork that replaces the generated maze walls.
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

        The first folder of that name that holds a manifest wins. A folder without one does not
        hide a complete theme of the same name; when it is the only one, loading reports it.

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
        folders = [root.joinpath(name) for root in cls.roots()]
        for folder in folders:
            if _holds_manifest(folder):
                return folder
        for folder in folders:
            if _is_folder(folder):
                return folder
        raise ThemeNotFoundError([f"theme folder {name!r} was not found"])


def _theme_names(root: Traversable) -> set[str]:
    """Return the names of the folders in ``root`` that hold a manifest."""
    try:
        if not root.is_dir():
            return set()
        return {entry.name for entry in root.iterdir() if _holds_manifest(entry)}
    except OSError:  # an unreadable folder holds no themes
        return set()


def _holds_manifest(folder: Traversable) -> bool:
    """Return whether ``folder`` holds a theme manifest; an unreadable folder holds none."""
    try:
        return folder.joinpath(_MANIFEST).is_file()
    except OSError:
        return False


def _is_folder(path: Traversable) -> bool:
    """Return whether ``path`` is a folder; one that cannot be checked is not."""
    try:
        return path.is_dir()
    except OSError:
        return False


def _read_manifest(folder: Traversable, name: str) -> object:
    try:
        return json.loads(folder.joinpath(_MANIFEST).read_text(encoding="utf-8"))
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
