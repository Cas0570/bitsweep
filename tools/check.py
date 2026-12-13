"""Run the full quality gate: format, lint, type-check, tests.

Usage:
    uv run python tools/check.py          # check only (what review uses)
    uv run python tools/check.py --fix    # auto-format and auto-fix lint first

Exits non-zero if any step fails. Every step runs even if an earlier one fails,
so one run shows all problems.
"""

from __future__ import annotations

import subprocess
import sys

CHECK_STEPS: list[tuple[str, list[str]]] = [
    ("format", ["ruff", "format", "--check", "."]),
    ("lint", ["ruff", "check", "."]),
    ("types", ["mypy"]),
    ("tests", ["pytest"]),
]

FIX_STEPS: list[tuple[str, list[str]]] = [
    ("format (fix)", ["ruff", "format", "."]),
    ("lint (fix)", ["ruff", "check", "--fix", "."]),
]


def run_step(name: str, module_args: list[str]) -> bool:
    print(f"\n=== {name}: python -m {' '.join(module_args)}", flush=True)
    result = subprocess.run([sys.executable, "-m", *module_args], check=False)
    return result.returncode == 0


def main(argv: list[str]) -> int:
    unknown = [arg for arg in argv if arg != "--fix"]
    if unknown:
        # A typo such as ``--fxi`` would otherwise run the check-only gate without a word.
        print(f"check: ignoring unknown argument(s): {' '.join(unknown)}", file=sys.stderr)
    steps = (FIX_STEPS if "--fix" in argv else []) + CHECK_STEPS
    results = [(name, run_step(name, args)) for name, args in steps]
    print("\n=== summary")
    for name, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
