"""The installable package: version, commands, licence and what a build ships."""

import importlib.metadata
import os
import subprocess
import sys
import tomllib
from importlib import import_module
from pathlib import Path

import pygame
import pytest

import bitsweep
from bitsweep.resources.theme_builder import TEMPLATE_NAME, TEMPLATE_PACKAGE

_ROOT = Path(__file__).resolve().parents[1]
_PYPROJECT = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
_COMMANDS = ("bitsweep", "bitsweep-make-theme")


def test_package_has_version() -> None:
    assert bitsweep.__version__.count(".") == 2


def test_the_version_is_set_once_in_the_package_and_the_metadata_agrees() -> None:
    assert bitsweep.__version__ == "1.1.0"
    assert "version" in _PYPROJECT["project"]["dynamic"]
    assert importlib.metadata.version("bitsweep") == bitsweep.__version__


def test_every_command_points_at_a_function() -> None:
    scripts = _PYPROJECT["project"]["scripts"]
    assert tuple(sorted(scripts)) == _COMMANDS
    for target in scripts.values():
        module, _, name = target.partition(":")
        assert callable(getattr(import_module(module), name))


def test_wheels_carry_the_theme_template_where_the_theme_command_reads_it() -> None:
    force_include = _PYPROJECT["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    source = f"theme_template/{TEMPLATE_NAME}"
    assert (_ROOT / source).is_file()
    assert force_include[source] == f"{TEMPLATE_PACKAGE.replace('.', '/')}/{TEMPLATE_NAME}"


def test_the_licence_file_and_the_metadata_agree() -> None:
    project = _PYPROJECT["project"]
    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    text = (_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    assert "Copyright (c) 2026 Cas Doorn" in text


def _quiet_environment() -> dict[str, str]:
    """Return the environment without the switch that hides pygame's greeting."""
    env = {key: value for key, value in os.environ.items() if key != "PYGAME_HIDE_SUPPORT_PROMPT"}
    return {**env, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}


@pytest.mark.parametrize(
    "command",
    [
        [sys.executable, "-c", "import bitsweep.app"],
        [sys.executable, "-m", "bitsweep", "--help"],
        [sys.executable, "-m", "tools.make_theme", "--help"],
        [sys.executable, "-m", "tools.build_default_theme", "--help"],
        *([str(Path(sys.executable).with_name(name)), "--help"] for name in _COMMANDS),
    ],
)
def test_no_entry_point_prints_the_pygame_greeting(command: list[str]) -> None:
    result = subprocess.run(
        command,
        env=_quiet_environment(),
        cwd=_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    greeting = f"pygame-ce {pygame.version.ver}"
    assert greeting not in result.stdout
    assert greeting not in result.stderr
