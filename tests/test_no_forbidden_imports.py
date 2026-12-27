"""X1: AST-based check forbidding library data-structure imports in W3 core modules."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_MODULES = {
    "heapq",
    "queue",
    "networkx",
    "sortedcontainers",
    "bisect",
}
FORBIDDEN_COLLECTIONS_NAMES = {"deque", "OrderedDict"}

CHECKED_PATHS = [
    ROOT / "structures" / "min_heap.py",
    ROOT / "structures" / "graph.py",
    ROOT / "structures" / "linked_list.py",
    ROOT / "planner" / "routing.py",
    ROOT / "planner" / "recommend.py",
    ROOT / "planner" / "itinerary.py",
]


def _scan_forbidden(path: Path) -> list[str]:
    if not path.exists():
        return []
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in FORBIDDEN_MODULES or alias.name in ("collections.deque", "collections.OrderedDict"):
                    violations.append(f"{path.name}:{node.lineno}: import {alias.name}")
                if top == "collections":
                    violations.append(f"{path.name}:{node.lineno}: import collections (check deque/OrderedDict)")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if mod in FORBIDDEN_MODULES:
                violations.append(f"{path.name}:{node.lineno}: from {node.module} import ...")
            elif mod == "collections":
                for alias in node.names:
                    if alias.name in FORBIDDEN_COLLECTIONS_NAMES or alias.name == "*":
                        violations.append(
                            f"{path.name}:{node.lineno}: from collections import {alias.name}"
                        )
    return violations


def test_X1_no_forbidden_imports() -> None:
    """No graded W3 module (or anywhere in planner/) may import forbidden DS libraries."""
    paths = sorted(set(CHECKED_PATHS) | set((ROOT / "planner").rglob("*.py")) | set((ROOT / "structures").glob("*.py")))
    violations: list[str] = []
    for path in paths:
        violations.extend(_scan_forbidden(path))
    assert violations == [], f"Forbidden imports detected: {violations}"


def test_X1_no_fastapi_in_planner_package() -> None:
    """planner/ must contain no web framework imports (only api_planner.py imports FastAPI)."""
    planner_dir = ROOT / "planner"
    violations: list[str] = []
    for path in planner_dir.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in ("fastapi", "starlette", "uvicorn"):
                        violations.append(f"{path}:{node.lineno}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if (node.module or "").split(".")[0] in ("fastapi", "starlette", "uvicorn"):
                    violations.append(f"{path}:{node.lineno}: from {node.module} import ...")
    assert violations == [], f"Web framework imports found in planner/: {violations}"
