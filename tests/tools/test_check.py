"""Tests for the quality-gate runner; no real step is started."""

import subprocess
import sys

import pytest

from tools import check


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the names of the steps ``main`` runs; every step passes."""
    names: list[str] = []

    def fake_step(name: str, module_args: list[str]) -> bool:
        names.append(name)
        return True

    monkeypatch.setattr(check, "run_step", fake_step)
    return names


def test_check_only_runs_the_check_steps(ran: list[str]) -> None:
    assert check.main([]) == 0
    assert ran == [name for name, _ in check.CHECK_STEPS]


def test_fix_runs_the_fix_steps_first(ran: list[str]) -> None:
    assert check.main(["--fix"]) == 0
    assert ran == [name for name, _ in check.FIX_STEPS + check.CHECK_STEPS]


def test_every_step_runs_and_one_failure_fails_the_gate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    names: list[str] = []

    def fake_step(name: str, module_args: list[str]) -> bool:
        names.append(name)
        return name != "lint"

    monkeypatch.setattr(check, "run_step", fake_step)
    assert check.main([]) == 1
    assert names == [name for name, _ in check.CHECK_STEPS]
    assert "FAIL  lint" in capsys.readouterr().out


@pytest.mark.parametrize(("returncode", "ok"), [(0, True), (3, False)])
def test_run_step_runs_the_module_with_this_interpreter(
    monkeypatch: pytest.MonkeyPatch, returncode: int, ok: bool
) -> None:
    calls: list[list[str]] = []

    def fake_run(args: list[str], check: bool) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        return subprocess.CompletedProcess(args, returncode)

    monkeypatch.setattr("tools.check.subprocess.run", fake_run)
    assert check.run_step("lint", ["ruff", "check", "."]) is ok
    assert calls == [[sys.executable, "-m", "ruff", "check", "."]]


def test_unknown_arguments_are_reported(ran: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert check.main(["--fxi"]) == 0
    assert "check: ignoring unknown argument(s): --fxi" in capsys.readouterr().err
    assert ran == [name for name, _ in check.CHECK_STEPS]
