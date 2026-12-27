"""Rules that have one owner on the server: docs/decisions/0004-one-owner-per-rule.md. Each check fails on a new copy."""

import ast
from functools import cache

from tests.support.paths import REPO

APP = REPO / "api" / "app"


@cache
def _trees():
    return {path.relative_to(APP).as_posix(): ast.parse(path.read_text(encoding="utf-8")) for path in sorted(APP.rglob("*.py"))}


def _calls(tree, name):
    """Each call of a function of this name, by itself or on something."""
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] == name]


def test_modules_ask_whether_a_file_is_used_before_they_delete_it():
    """A copy that was made for a change that then failed is in no record yet, so an ``except`` may delete it at once."""
    found = []
    for name, tree in _trees().items():
        if not name.startswith("modules/"):
            continue
        after_failure = {id(node) for handler in ast.walk(tree) if isinstance(handler, ast.ExceptHandler) for node in ast.walk(handler)}
        found += [f"\n  {name}:{call.lineno}" for call in _calls(tree, "remove_storage_objects") if id(call) not in after_failure]
    assert _calls(_trees()["file_use.py"], "remove_storage_objects"), "The check no longer finds the calls"
    assert not found, f"Another record may name the same file. Use file_use.remove_unused_files:{''.join(found)}"
