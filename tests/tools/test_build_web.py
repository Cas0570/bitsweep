import subprocess
from pathlib import Path

import pytest

from tools import build_web
from tools.build_web import FAVICON, SHIPPED_THEME_ENTRIES, pygbag_command, stage


def test_the_stage_holds_the_entry_point_the_package_and_a_favicon(tmp_path: Path) -> None:
    folder = stage(tmp_path / "bitsweep")
    assert (folder / "main.py").read_bytes() == build_web.ENTRY.read_bytes()
    assert (folder / "bitsweep" / "web.py").is_file()
    assert (folder / "bitsweep" / "data" / "maze_classic.txt").is_file()
    assert (folder / FAVICON).stat().st_size > 0


def test_only_the_shipped_theme_and_no_caches_are_staged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A copy of the package with a local theme and a cache folder in it.
    package = tmp_path / "src" / "bitsweep"
    themes = package / "assets" / "themes"
    for name in [*sorted(SHIPPED_THEME_ENTRIES - {"__init__.py"}), "local"]:
        (themes / name).mkdir(parents=True)
        (themes / name / "manifest.json").write_text("{}", encoding="utf-8")
    (themes / "__init__.py").write_text("", encoding="utf-8")
    (package / "__pycache__").mkdir()
    (package / "__pycache__" / "app.cpython-313.pyc").write_bytes(b"")
    monkeypatch.setattr(build_web, "PACKAGE", package)
    monkeypatch.setattr(build_web, "THEMES", themes)

    folder = stage(tmp_path / "stage")
    staged = folder / "bitsweep" / "assets" / "themes"
    assert {path.name for path in staged.iterdir()} == SHIPPED_THEME_ENTRIES
    assert not (folder / "bitsweep" / "__pycache__").exists()


def test_the_pygbag_command_builds_without_serving_and_keeps_the_sounds(tmp_path: Path) -> None:
    command = pygbag_command(tmp_path)
    assert "--build" in command
    assert "--no_opt" in command
    assert "--disable-sound-format-error" in command
    assert command[command.index("--template") + 1] == str(build_web.TEMPLATE)
    assert command[-1] == str(tmp_path)
    assert build_web.TEMPLATE.is_file()


def test_a_failed_pygbag_run_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Result:
        returncode = 3

    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: Result())
    monkeypatch.setattr(build_web, "STAGE", tmp_path / "default-stage" / "bitsweep")
    with pytest.raises(build_web.BuildError, match="exit code 3"):
        build_web.build_web(tmp_path / "out", tmp_path / "stage" / "bitsweep")
    assert build_web.main(["--out", str(tmp_path / "out")]) == 1
