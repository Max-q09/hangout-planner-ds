"""The five structures use plain arrays only: no dict, set, deque, heapq or similar."""

import ast
from pathlib import Path

import pytest

FILES = sorted((Path(__file__).parent.parent / "structures").glob("*.py"))
ALLOWED_IMPORTS = {"__future__", "typing", "dataclasses", "collections.abc"}
BANNED_CALLS = {"dict", "set", "frozenset", "deque", "defaultdict", "OrderedDict", "Counter"}


def test_every_structure_has_a_file():
    assert {f.stem for f in FILES} == {
        "__init__", "errors", "hash_map", "bitmask", "graph", "min_heap", "linked_list",
    }


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_no_library_containers(path):
    for n in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
        assert not isinstance(n, (ast.Dict, ast.DictComp, ast.Set, ast.SetComp)), n.lineno
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            assert n.func.id not in BANNED_CALLS, n.lineno
        if isinstance(n, ast.Import):
            raise AssertionError(f"line {n.lineno}: unexpected import")
        if isinstance(n, ast.ImportFrom) and n.level == 0:
            assert n.module in ALLOWED_IMPORTS, n.lineno
