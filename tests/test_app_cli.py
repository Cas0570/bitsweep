"""Command-line error handling of ``pacman.app.main``."""

import os
from pathlib import Path

import pytest

from pacman.app import main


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
