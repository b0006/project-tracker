"""Layering rules checked on the source (D-08, D-31):

- services only `flush()`: no `.commit()` or `.rollback()` call anywhere in `src/services/` (the
  REST handler, MCP tool or CLI command owns the transaction; a service undoes its own failed write
  with a savepoint, WR-13);
- the MCP package never imports the REST layer (`src.api` or a relative `..api`); both adapters
  call the same services instead.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1]
SERVICES = sorted((SRC / "services").glob("*.py"))
MCP_FILES = sorted((SRC / "mcp_server").rglob("*.py"))


def _rel(p: Path) -> str:
    return str(p.relative_to(SRC))


def test_the_globs_find_the_layers():
    assert any(p.name == "user_service.py" for p in SERVICES)
    assert any(p.name == "comment_service.py" for p in SERVICES)
    assert any(p.parts[-2:] == ("tools", "users.py") for p in MCP_FILES)


@pytest.mark.parametrize("path", SERVICES, ids=_rel)
@pytest.mark.parametrize("method", ["commit", "rollback"])
def test_services_never_end_the_transaction(path: Path, method: str):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == method
    ]
    assert not calls, f"{_rel(path)} calls {method}() at lines {calls}"


def _is_rest(parts: list[str]) -> bool:
    """`parts` is a module path relative to `src/`, e.g. ["api", "v1", "search"]."""
    return parts[:1] == ["api"]


def _imports_rest_layer(node: ast.AST, path: Path) -> bool:
    if isinstance(node, ast.Import):
        return any(_is_rest(a.name.split(".")[1:]) for a in node.names if a.name.startswith("src."))
    if not isinstance(node, ast.ImportFrom):
        return False
    module = (node.module or "").split(".") if node.module else []
    if node.level == 0:
        return module[:1] == ["src"] and _is_rest(module[1:])
    # Resolve the relative import against the file's package inside src/: level 1 is the
    # file's own package, each extra dot goes one package up.
    package = list(path.relative_to(SRC).parent.parts)
    base = package[: len(package) - (node.level - 1)]
    if module:
        return _is_rest([*base, *module])
    # `from ... import api`
    return any(_is_rest([*base, a.name]) for a in node.names)


@pytest.mark.parametrize("path", MCP_FILES, ids=_rel)
def test_mcp_never_imports_the_rest_layer(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = [node.lineno for node in ast.walk(tree) if _imports_rest_layer(node, path)]
    assert not bad, f"{_rel(path)} imports src.api at lines {bad}"
