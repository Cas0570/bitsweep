"""Command-line error handling of ``bitsweep.app.main``."""

import os
import shutil
from pathlib import Path

import pytest

from bitsweep.app import main
from bitsweep.config import settings
from bitsweep.config.settings import DEFAULT_THEME_NAME, Settings, save_settings
from tests.conftest import SYNTHETIC_ROOT
from tests.support.local_themes import UseRoot


def _exit_code(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int | str | None, str]:
    with pytest.raises(SystemExit) as raised:
        main(argv)
    return raised.value.code, capsys.readouterr().err


def _capture(path: Path) -> list[str]:
    return ["--test-pattern", "--screenshot", str(path), "--ticks", "0"]


def test_screenshot_to_missing_folder_is_a_clean_cli_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "missing" / "capture.png"
    code, err = _exit_code(_capture(target), capsys)
    assert code == 2
    assert "cannot write screenshot" in err
    assert str(target) in err
    assert "Traceback" not in err


def test_screenshot_to_a_directory_is_a_clean_cli_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, err = _exit_code(_capture(tmp_path), capsys)
    assert code == 2
    assert "cannot write screenshot" in err
    assert str(tmp_path) in err


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs POSIX permissions")
def test_screenshot_to_read_only_folder_is_a_clean_cli_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "read-only"
    folder.mkdir()
    folder.chmod(0o500)
    try:
        code, err = _exit_code(_capture(folder / "capture.png"), capsys)
    finally:
        folder.chmod(0o700)
    assert code == 2
    assert "cannot write screenshot" in err


def _themes_with_a_broken_one(root: Path, themes_root: UseRoot) -> None:
    """Point the loader at the default theme and a ``broken`` folder with an unreadable manifest."""
    shutil.copytree(SYNTHETIC_ROOT / DEFAULT_THEME_NAME, root / DEFAULT_THEME_NAME)
    (root / "broken").mkdir()
    (root / "broken" / "manifest.json").write_text("{not json", encoding="utf-8")
    themes_root(root)


@pytest.mark.parametrize("saved_theme", ["../x", "broken"])
def test_broken_saved_theme_falls_back_to_the_default(
    saved_theme: str,
    tmp_path: Path,
    themes_root: UseRoot,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _themes_with_a_broken_one(tmp_path / "themes", themes_root)
    save_settings(Settings(theme=saved_theme), settings.SETTINGS_PATH)
    shot = tmp_path / "capture.png"
    assert main(["--screenshot", str(shot), "--ticks", "0"]) == 0
    assert shot.is_file()
    assert repr(saved_theme) in caplog.text
    assert repr(DEFAULT_THEME_NAME) in caplog.text


@pytest.mark.parametrize("cli_theme", ["../x", "broken"])
def test_broken_theme_on_the_command_line_is_still_an_error(
    cli_theme: str,
    tmp_path: Path,
    themes_root: UseRoot,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _themes_with_a_broken_one(tmp_path / "themes", themes_root)
    shot = tmp_path / "capture.png"
    code, err = _exit_code(
        ["--theme", cli_theme, "--screenshot", str(shot), "--ticks", "0"], capsys
    )
    assert code == 2
    assert "Invalid theme" in err
    assert not shot.exists()


def test_saved_theme_with_every_theme_broken_is_an_error(
    tmp_path: Path, themes_root: UseRoot, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "themes"
    (root / "broken").mkdir(parents=True)
    (root / "broken" / "manifest.json").write_text("{not json", encoding="utf-8")
    themes_root(root)
    save_settings(Settings(theme="broken"), settings.SETTINGS_PATH)
    shot = tmp_path / "capture.png"
    code, err = _exit_code(["--screenshot", str(shot), "--ticks", "0"], capsys)
    assert code == 2
    assert "Invalid theme" in err
    assert not shot.exists()
