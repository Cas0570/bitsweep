"""Build the browser version of the game with pygbag.

Usage:
    uv run --group web python -m tools.build_web [--out DIR]

The tool stages a clean app folder (``web/main.py``, the ``bitsweep`` package with only the
themes it ships, and a favicon drawn from the robot sprite), runs pygbag on it and copies the
finished page to ``build/web/`` (or ``--out``). The page loads the Python runtime and
pygame-ce from pygbag's CDN when it opens, so it needs no server of its own: any static host
such as GitHub Pages serves it.

Serve the result locally with ``python -m http.server -d build/web`` and open
http://localhost:8000.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pygame

from bitsweep.config.constants import SCREEN_HEIGHT, SCREEN_WIDTH
from bitsweep.config.settings import BROWSER_SCALE, DEFAULT_THEME_NAME, WINDOW_TITLE
from bitsweep.core.direction import Direction
from tools.build_default_theme import robot

ROOT: Final = Path(__file__).resolve().parents[1]
PACKAGE: Final = ROOT / "src" / "bitsweep"
ENTRY: Final = ROOT / "web" / "main.py"
TEMPLATE: Final = ROOT / "web" / "page.tmpl"
STAGE: Final = ROOT / "build" / "pygbag" / "bitsweep"  # pygbag names the app after this folder
DEFAULT_OUT: Final = ROOT / "build" / "web"
FAVICON: Final = "favicon.png"
FAVICON_SCALE: Final = 2  # the 16 px robot drawn at 32 px
THEMES: Final = PACKAGE / "assets" / "themes"
# Only these entries of the themes folder are shipped: local themes never leave the machine.
SHIPPED_THEME_ENTRIES: Final = frozenset({"__init__.py", DEFAULT_THEME_NAME})


class BuildError(Exception):
    """Raised when pygbag fails or writes no page."""


def _ignore(folder: str, names: list[str]) -> set[str]:
    """Leave out caches, and every theme but the shipped one."""
    skipped = {name for name in names if name == "__pycache__" or name.endswith(".pyc")}
    if Path(folder).resolve() == THEMES.resolve():
        skipped |= {name for name in names if name not in SHIPPED_THEME_ENTRIES}
    return skipped


def stage(folder: Path) -> Path:
    """Write a clean pygbag app folder to ``folder`` and return it."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    shutil.copy2(ENTRY, folder / "main.py")
    shutil.copytree(PACKAGE, folder / "bitsweep", ignore=_ignore)
    icon = robot(Direction.RIGHT, 1).to_surface()
    size = (icon.get_width() * FAVICON_SCALE, icon.get_height() * FAVICON_SCALE)
    pygame.image.save(pygame.transform.scale(icon, size), str(folder / FAVICON))
    return folder


def pygbag_command(folder: Path) -> list[str]:
    """Return the pygbag command line that builds ``folder`` without serving it."""
    return [
        sys.executable,
        "-m",
        "pygbag",
        "--build",
        # Keep the WAV sounds as they are: the optimizer would convert them with ffmpeg and
        # rewrite file names inside the Python sources.
        "--no_opt",
        # pygbag warns about WAV because some browsers decode it badly when it is compressed;
        # the theme's sounds are plain 16-bit PCM, which SDL_mixer plays everywhere.
        "--disable-sound-format-error",
        "--title",
        WINDOW_TITLE,
        "--package",
        f"web.{WINDOW_TITLE}",
        "--template",
        str(TEMPLATE),
        "--icon",
        str(folder / FAVICON),
        "--width",
        str(SCREEN_WIDTH * BROWSER_SCALE),
        "--height",
        str(SCREEN_HEIGHT * BROWSER_SCALE),
        str(folder),
    ]


def build_web(out: Path, folder: Path | None = None) -> Path:
    """Stage the app, build it with pygbag and copy the page to ``out``; return ``out``.

    Raises:
        BuildError: pygbag failed or wrote no ``index.html``.
    """
    folder = STAGE if folder is None else folder
    stage(folder)
    result = subprocess.run(pygbag_command(folder), cwd=folder.parent, check=False)
    page = folder / "build" / "web"
    if result.returncode != 0 or not (page / "index.html").is_file():
        raise BuildError(f"pygbag failed with exit code {result.returncode}")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(page, out)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and build the page."""
    parser = argparse.ArgumentParser(
        prog="python -m tools.build_web",
        description="Build the browser version of the game with pygbag.",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder for the page")
    args = parser.parse_args(argv)
    try:
        out = build_web(args.out)
    except (BuildError, OSError) as exc:
        sys.stderr.write(f"build_web: {exc}\n")
        return 1
    sys.stdout.write(f"wrote the browser page to {out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
