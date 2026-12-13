"""Tests for the doc reader's commands, run against a small board and spec in a temp folder."""

from pathlib import Path

import pytest

from tools import doc

_BOARD = """\
| ID | Title | Status | Needs |
|---|---|---|---|
| T101 | First | done | — |
| T102 | Second | {second} | T101 |
| T103 | Third | todo | T102 |
"""

_TASKS = """\
### T101 — First
Body one.

### T102 — Second
Body two.

### T103 — Third
Body three.
"""

_SPEC = """\
# Rules
## 1 Movement
Moves one tile.
### 1.1 Turns
Turns early.
## 2 Scoring
"""


@pytest.fixture
def docs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the reader at a temp ``tasks`` and ``spec`` folder; return the board path."""
    tasks, spec = tmp_path / "tasks", tmp_path / "spec"
    tasks.mkdir()
    spec.mkdir()
    (tasks / "P1.md").write_text(_TASKS, encoding="utf-8")
    (spec / "RULES.md").write_text(_SPEC, encoding="utf-8")
    monkeypatch.setattr(doc, "ROOT", tmp_path)
    monkeypatch.setattr(doc, "TASKS_DIR", tasks)
    monkeypatch.setattr(doc, "SPEC_DIR", spec)
    monkeypatch.setattr(doc, "BOARD", tasks / "BOARD.md")
    return tasks / "BOARD.md"


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = doc.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def test_read_board_parses_rows(docs: Path) -> None:
    docs.write_text(_BOARD.format(second="review"), encoding="utf-8")
    rows = [tuple(row) for row in doc.read_board()]
    assert rows == [
        ("T101", "First", "done", []),
        ("T102", "Second", "review", ["T101"]),
        ("T103", "Third", "todo", ["T102"]),
    ]


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        pytest.param("in-progress", "T102 is already in progress", id="in-progress"),
        pytest.param("done", "### T103 — Third", id="ready"),
        pytest.param("review", "No task is ready. Waiting for review: T102", id="waiting"),
    ],
)
def test_next(docs: Path, capsys: pytest.CaptureFixture[str], second: str, expected: str) -> None:
    docs.write_text(_BOARD.format(second=second), encoding="utf-8")
    code, out, _ = _run(["next"], capsys)
    assert code == 0
    assert expected in out


def test_board_counts_statuses(docs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    docs.write_text(_BOARD.format(second="review"), encoding="utf-8")
    assert _run(["board"], capsys) == (0, "done: 1, review: 1, todo: 1\n", "")


def test_task_prints_one_block(docs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(["task", "t102"], capsys)
    assert code == 0
    assert out.splitlines()[1:] == ["### T102 — Second", "Body two."]
    code, _, err = _run(["task", "T999"], capsys)
    assert code == 1 and "Task T999 not found" in err


def test_spec_prints_one_section_with_its_subsections(
    docs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = _run(["spec", "rules", "1"], capsys)
    assert code == 0
    assert out == "## 1 Movement\nMoves one tile.\n### 1.1 Turns\nTurns early.\n"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        pytest.param(["spec", "nope", "1"], "No spec named 'nope'", id="spec-file"),
        pytest.param(["spec", "rules", "9"], "Section '9' not found in RULES.md", id="section"),
        pytest.param(["toc", "nope"], "No spec named 'nope'", id="toc-file"),
    ],
)
def test_unknown_spec_or_section_is_an_error(
    docs: Path, capsys: pytest.CaptureFixture[str], argv: list[str], message: str
) -> None:
    code, _, err = _run(argv, capsys)
    assert code == 1 and message in err


def test_toc_indents_headings_by_level(docs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(["toc", "RULES"], capsys)
    assert code == 0
    assert out == "Rules\n  1 Movement\n    1.1 Turns\n  2 Scoring\n"


def test_unknown_command_prints_usage(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(["frobnicate"], capsys)
    assert code == 2 and out.startswith(doc.__doc__.splitlines()[0])
