"""Keeps the central docs consistent: task board, task files and spec references.

Claude edits these files every session; this test catches drift early.
"""

import re
from pathlib import Path

import pytest

from tools.doc import BOARD, SPEC_DIR, TASKS_DIR, find_section, read_board

VALID_STATUSES = {"todo", "in-progress", "review", "done", "blocked"}
TASK_HEADING = re.compile(r"^### (T\d{3}) — (.+)$", re.MULTILINE)
NEEDS_LINE = re.compile(r"^\*\*Needs:\*\* ([^·\n]+)", re.MULTILINE)
SPEC_LINE = re.compile(r"\*\*Spec:\*\* (.+)$", re.MULTILINE)
SPEC_REF = re.compile(r"(MECHANICS|ARCHITECTURE|ASSETS|CONVENTIONS)((?:[ ,]+\d+(?:\.\d+)?)+)")
TASK_ID = re.compile(r"T\d{3}")


def _task_blocks() -> dict[str, str]:
    blocks: dict[str, str] = {}
    for path in sorted(TASKS_DIR.glob("P*.md")):
        text = path.read_text(encoding="utf-8")
        for task_id, _title in TASK_HEADING.findall(text):
            assert task_id not in blocks, f"{task_id} defined twice"
            section = find_section(text, task_id)
            assert section is not None
            blocks[task_id] = section
    return blocks


def test_board_and_task_files_list_the_same_tasks() -> None:
    board_ids = [row.task_id for row in read_board()]
    assert len(board_ids) == len(set(board_ids)), "duplicate IDs on the board"
    assert set(board_ids) == set(_task_blocks()), "BOARD.md and docs/tasks/P*.md disagree"


def test_board_statuses_are_valid() -> None:
    bad = [(row.task_id, row.status) for row in read_board() if row.status not in VALID_STATUSES]
    assert not bad, f"invalid statuses in {BOARD.name}: {bad}"


def test_board_titles_and_needs_match_task_files() -> None:
    blocks = _task_blocks()
    for task_id, title, _, needs in read_board():
        block = blocks[task_id]
        assert block.splitlines()[0] == f"### {task_id} — {title}", task_id
        needs_match = NEEDS_LINE.search(block)
        assert needs_match, f"{task_id} has no **Needs:** line"
        assert TASK_ID.findall(needs_match.group(1)) == needs, f"{task_id} needs differ"


def test_dependencies_exist_and_have_no_cycles() -> None:
    graph = {row.task_id: row.needs for row in read_board()}
    for task_id, needs in graph.items():
        for dep in needs:
            assert dep in graph, f"{task_id} needs unknown task {dep}"

    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str) -> None:
        assert node not in visiting, f"dependency cycle through {node}"
        if node in done:
            return
        visiting.add(node)
        for dep in graph[node]:
            visit(dep)
        visiting.discard(node)
        done.add(node)

    for node in graph:
        visit(node)


@pytest.mark.parametrize("task_id", sorted(_task_blocks()))
def test_spec_references_resolve(task_id: str) -> None:
    block = _task_blocks()[task_id]
    spec_line = SPEC_LINE.search(block)
    assert spec_line, f"{task_id} has no **Spec:** line"
    for doc_name, numbers in SPEC_REF.findall(spec_line.group(1)):
        text = (SPEC_DIR / f"{doc_name}.md").read_text(encoding="utf-8")
        for number in re.findall(r"\d+(?:\.\d+)?", numbers):
            assert find_section(text, number), f"{task_id}: {doc_name} {number} does not exist"


def test_memory_files_exist() -> None:
    memory = Path(TASKS_DIR).parent / "memory"
    for name in ("STATE.md", "DECISIONS.md", "LESSONS.md", "SESSION_LOG.md"):
        assert (memory / name).is_file(), name
