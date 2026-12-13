"""Guards the package layering rules.

Each top-level subpackage of ``pacman`` may only import the subpackages listed
for it below. The test parses source files with ``ast``; nothing is imported,
so it runs even before pygame is installed.
"""

import ast
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src" / "pacman"

# Which pacman subpackages each layer may import (itself is always allowed).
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
            if parts[0] != "pacman" or len(parts) < 2:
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
        f"New package(s) {on_disk - set(ALLOWED_INTERNAL)} need a rule in this test "
        "and in docs/spec/ARCHITECTURE.md"
    )
