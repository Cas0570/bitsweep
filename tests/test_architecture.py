"""Guards the package layering rules.

The packages form layers. ``core`` (directions, positions, timers, the random number
generator, the event bus) depends on nothing else in the game; ``config`` and ``domain`` (the
game rules) build on it. These three never import pygame, so the rules run and are tested
without a window or a sound device; ``data`` (the maze file, the replay and high-score
stores) stays free of pygame too. The domain also never imports ``random``, ``time`` or
``datetime``: it advances only when it is ticked, and all its randomness comes from the
``GameRng`` handed to it, so a seed and the player's inputs replay a game exactly. The
packages that read input, load themes, draw, play sound and run the scenes sit on top.

Each top-level subpackage of ``bitsweep`` may only import the subpackages listed for it below,
and never the modules listed as forbidden for it. The test parses source files with ``ast``;
nothing is imported, so it runs even before pygame is installed.
"""

import ast
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src" / "bitsweep"

# Which bitsweep subpackages each layer may import (itself is always allowed).
ALLOWED_INTERNAL: dict[str, set[str]] = {
    "core": set(),
    "config": {"core"},
    "data": {"core", "config", "domain"},
    "domain": {"core", "config"},
    "controls": {"core", "config"},
    "resources": {"core", "config"},
    "rendering": {"core", "config", "domain", "resources"},
    "audio": {"core", "config", "domain", "resources"},
    "scenes": {"core", "config", "domain", "resources", "rendering", "audio", "controls", "data"},
    "assets": set(),
}

# Third-party / stdlib modules a layer must never import.
FORBIDDEN_EXTERNAL: dict[str, set[str]] = {
    "core": {"pygame"},
    "config": {"pygame", "random", "time"},
    "data": {"pygame"},
    "domain": {"pygame", "random", "time", "datetime"},
}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


def _layer_files(layer: str) -> list[Path]:
    return sorted((PACKAGE_ROOT / layer).rglob("*.py"))


@pytest.mark.parametrize("layer", sorted(ALLOWED_INTERNAL))
def test_layer_only_imports_allowed_internal_packages(layer: str) -> None:
    allowed = ALLOWED_INTERNAL[layer] | {layer}
    violations: list[str] = []
    for path in _layer_files(layer):
        for module in _imported_modules(path):
            parts = module.split(".")
            if parts[0] != "bitsweep" or len(parts) < 2:
                continue
            if parts[1] not in allowed:
                violations.append(f"{path.relative_to(PACKAGE_ROOT)} imports {module}")
    assert not violations, "Layering violations:\n" + "\n".join(violations)


@pytest.mark.parametrize("layer", sorted(FORBIDDEN_EXTERNAL))
def test_layer_avoids_forbidden_modules(layer: str) -> None:
    forbidden = FORBIDDEN_EXTERNAL[layer]
    violations: list[str] = []
    for path in _layer_files(layer):
        for module in _imported_modules(path):
            if module.split(".")[0] in forbidden:
                violations.append(f"{path.relative_to(PACKAGE_ROOT)} imports {module}")
    assert not violations, "Forbidden imports:\n" + "\n".join(violations)


def test_every_layer_is_covered() -> None:
    on_disk = {p.name for p in PACKAGE_ROOT.iterdir() if p.is_dir() and not p.name.startswith("_")}
    assert on_disk <= set(ALLOWED_INTERNAL), (
        f"New package(s) {on_disk - set(ALLOWED_INTERNAL)} need a rule in this test: the "
        "packages they may import and, if any, the modules they must never import"
    )
