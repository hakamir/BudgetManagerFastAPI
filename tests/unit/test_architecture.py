"""
Dependency rules between layers (docs/CONVENTIONS.md, "Layers"), checked on the
source: a forbidden import fails the suite instead of waiting for a review.
"""
import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "app"

# layer -> module prefixes it must never import
FORBIDDEN_IMPORTS = {
    "domain": ("sqlalchemy", "fastapi", "starlette", "app.repositories", "app.services", "app.serializers",
               "app.schemas", "app.routers", "app.api"),
    "repositories": ("fastapi", "starlette", "app.services", "app.serializers", "app.routers", "app.api"),
    "serializers": ("fastapi", "starlette", "app.repositories", "app.services", "app.routers", "app.api"),
    "services": ("fastapi", "starlette", "app.routers", "app.api"),
    "schemas": ("app.repositories", "app.services", "app.serializers", "app.routers"),
    "routers": ("app.repositories",),
}


def _modules(layer: str) -> list[Path]:
    return sorted((APP / layer).rglob("*.py"))


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
    return names


@pytest.mark.parametrize("layer", FORBIDDEN_IMPORTS)
def test_layer_dependencies(layer):
    violations = [
        f"{path.relative_to(APP.parent)} imports {name}"
        for path in _modules(layer)
        for name in _imports(path)
        if name.startswith(FORBIDDEN_IMPORTS[layer])
    ]

    assert violations == []


def test_only_services_commit():
    committing = [
        str(path.relative_to(APP.parent))
        for layer in ("domain", "repositories", "serializers", "routers")
        for path in _modules(layer)
        if ".commit()" in path.read_text(encoding="utf-8")
    ]

    assert committing == []
