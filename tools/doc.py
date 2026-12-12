"""Token-saving doc reader for Claude sessions.

Prints only the part of the docs a session needs instead of whole files.

Usage:
    uv run python tools/doc.py next                 # first todo task whose deps are done
    uv run python tools/doc.py task T301            # one task block from docs/tasks/
    uv run python tools/doc.py spec mechanics 6.2   # one section of docs/spec/MECHANICS.md
    uv run python tools/doc.py toc mechanics        # headings of a spec file
    uv run python tools/doc.py board                # task counts per status

Spec keys are file names in docs/spec/ without ".md", case-insensitive.
"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
TASKS_DIR = ROOT / "docs" / "tasks"
SPEC_DIR = ROOT / "docs" / "spec"
BOARD = TASKS_DIR / "BOARD.md"

HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
BOARD_ROW = re.compile(r"^\|\s*(T\d{3})\s*\|([^|]*)\|\s*([\w-]+)\s*\|([^|]*)\|")
TASK_ID = re.compile(r"T\d{3}")
TOC_MAX_LEVEL = 3


def _heading_matches(title: str, key: str) -> bool:
    # "6" matches "6 Ghost AI" and "6. Ghost AI", but not "6.2 Ambusher" or "61 Foo".
    return title == key or title.startswith((f"{key} ", f"{key}. "))


def find_section(text: str, key: str) -> str | None:
    """Return the section whose heading title starts with ``key``, up to the next peer heading."""
    lines = text.splitlines()
    start: int | None = None
    level = 0
    for index, line in enumerate(lines):
        match = HEADING.match(line)
        if not match:
            continue
        hashes, title = match.groups()
        if start is None:
            if _heading_matches(title, key):
                start, level = index, len(hashes)
        elif len(hashes) <= level:
            return "\n".join(lines[start:index]).rstrip()
    return "\n".join(lines[start:]).rstrip() if start is not None else None


class BoardRow(NamedTuple):
    """One task row of the board: its ID, title, status and the IDs it needs."""

    task_id: str
    title: str
    status: str
    needs: list[str]


def read_board() -> list[BoardRow]:
    """Return the board's task rows in file order."""
    rows: list[BoardRow] = []
    for line in BOARD.read_text(encoding="utf-8").splitlines():
        match = BOARD_ROW.match(line)
        if match:
            task_id, title, status, needs = match.groups()
            rows.append(BoardRow(task_id, title.strip(), status, TASK_ID.findall(needs)))
    return rows


def cmd_task(task_id: str) -> int:
    for path in sorted(TASKS_DIR.glob("P*.md")):
        section = find_section(path.read_text(encoding="utf-8"), task_id.upper())
        if section:
            print(f"<!-- {path.relative_to(ROOT)} -->\n{section}")
            return 0
    print(f"Task {task_id} not found in {TASKS_DIR.relative_to(ROOT)}", file=sys.stderr)
    return 1


def _ready_task(board: list[BoardRow]) -> BoardRow | None:
    """Return the first ``todo`` row whose needed tasks are all ``done``."""
    status = {row.task_id: row.status for row in board}
    for row in board:
        if row.status == "todo" and all(status.get(dep) == "done" for dep in row.needs):
            return row
    return None


def cmd_next() -> int:
    board = read_board()
    for row in board:
        if row.status == "in-progress":
            print(f"{row.task_id} is already in progress; finish it first.\n")
            return cmd_task(row.task_id)
    ready = _ready_task(board)
    if ready is not None:
        return cmd_task(ready.task_id)
    waiting = [row.task_id for row in board if row.status == "review"]
    print("No task is ready." + (f" Waiting for review: {', '.join(waiting)}" if waiting else ""))
    return 0


def spec_path(key: str) -> Path | None:
    for path in SPEC_DIR.glob("*.md"):
        if path.stem.lower() == key.lower():
            return path
    return None


def cmd_spec(key: str, section_id: str) -> int:
    path = spec_path(key)
    if path is None:
        print(f"No spec named {key!r} in {SPEC_DIR.relative_to(ROOT)}", file=sys.stderr)
        return 1
    section = find_section(path.read_text(encoding="utf-8"), section_id)
    if section is None:
        print(f"Section {section_id!r} not found in {path.name}", file=sys.stderr)
        return 1
    print(section)
    return 0


def cmd_toc(key: str) -> int:
    path = spec_path(key)
    if path is None:
        print(f"No spec named {key!r}", file=sys.stderr)
        return 1
    for line in path.read_text(encoding="utf-8").splitlines():
        match = HEADING.match(line)
        if match and len(match.group(1)) <= TOC_MAX_LEVEL:
            print(f"{'  ' * (len(match.group(1)) - 1)}{match.group(2)}")
    return 0


def cmd_board() -> int:
    counts: dict[str, int] = {}
    for row in read_board():
        counts[row.status] = counts.get(row.status, 0) + 1
    print(", ".join(f"{state}: {n}" for state, n in sorted(counts.items())))
    return 0


def main(argv: list[str]) -> int:
    # Docs contain non-ASCII characters; Windows pipes default to a legacy code page.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    match argv:
        case ["next"]:
            return cmd_next()
        case ["task", task_id]:
            return cmd_task(task_id)
        case ["spec", key, section_id]:
            return cmd_spec(key, section_id)
        case ["toc", key]:
            return cmd_toc(key)
        case ["board"]:
            return cmd_board()
        case _:
            print(__doc__)
            return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
