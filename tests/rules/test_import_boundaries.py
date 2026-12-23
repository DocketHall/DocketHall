# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.


"""No new import cycles, and no new imports of another feature's private functions.

Imports inside functions count. A feature is a module or package directly under ``app``.
The two ``.txt`` files beside this one list what already breaks these rules. Delete a line
when you fix it; never add one.
"""

import ast
from functools import cache

from tests.support.paths import REPO

APP = REPO / "api" / "app"
RULES = REPO / "tests" / "rules"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@cache
def _modules():
    """Every module under app, by dotted name, as (syntax tree, is a package)."""
    found = {}
    for path in APP.rglob("*.py"):
        parts = path.relative_to(APP.parent).with_suffix("").parts
        package = parts[-1] == "__init__"
        found[".".join(parts[:-1] if package else parts)] = (ast.parse(path.read_text(encoding="utf-8")), package)
    return found


def _runtime_nodes(tree):
    """Walk a module, leaving out imports that only a type checker sees."""
    stack = [tree]
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, ast.If) and ast.unparse(node.test).endswith("TYPE_CHECKING"):
            stack.extend(node.orelse)
        else:
            stack.extend(ast.iter_child_nodes(node))


def _source(module, node):
    """The absolute module named by a ``from ... import`` statement in ``module``."""
    if not node.level:
        return node.module
    parts = module.split(".")
    keep = len(parts) - node.level + _modules()[module][1]
    return ".".join(parts[:keep] + ([node.module] if node.module else []))


def _imports(module):
    """(imported module, name or None) for each import of our own code in ``module``."""
    modules = _modules()
    for node in _runtime_nodes(modules[module][0]):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in modules:
                    yield alias.name, None
        elif isinstance(node, ast.ImportFrom):
            source = _source(module, node)
            for alias in node.names:
                if f"{source}.{alias.name}" in modules:
                    yield f"{source}.{alias.name}", None
                elif source in modules:
                    yield source, alias.name


def _is_function(module, name, seen=()):
    """Whether ``name`` in ``module`` is a function, following re-exports."""
    if module in seen or module not in _modules():
        return False
    tree = _modules()[module][0]
    if any(isinstance(node, FUNCTIONS) and node.name == name for node in tree.body):
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if (alias.asname or alias.name) == name or alias.name == "*":
                    original = name if alias.name == "*" else alias.name
                    if _is_function(_source(module, node), original, (*seen, module)):
                        return True
    return False


def _reachable(graph, start):
    seen, stack = set(), [start]
    while stack:
        for nxt in graph[stack.pop()]:
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def _cyclic_imports():
    """Every import that is part of a cycle: the imported module leads back to the importer."""
    graph = {module: {target for target, _ in _imports(module) if target != module} for module in _modules()}
    reach = {module: _reachable(graph, module) for module in graph}
    return {f"{module} -> {target}" for module, targets in graph.items() for target in targets if module in reach[target]}


def _private_imports():
    def feature(module):
        return module.split(".")[1:2]

    return {
        f"{module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if name and name.startswith("_") and not name.startswith("__")
        and feature(module) != feature(target) and _is_function(target, name)
    }


def _compare(found, baseline, problem):
    listed = set((RULES / baseline).read_text(encoding="utf-8").split("\n")) - {""}
    new = "".join(f"\n  {line}" for line in sorted(found - listed))
    assert not new, f"{problem}{new}"
    fixed = "".join(f"\n  {line}" for line in sorted(listed - found))
    assert not fixed, f"No longer true, so delete from tests/rules/{baseline}:{fixed}"


def test_no_new_import_cycles():
    _compare(
        _cyclic_imports(),
        "import_cycles.txt",
        "These imports make a new cycle (moving the import into a function does not break it):",
    )


def test_core_modules_import_no_features():
    core = {f"app.{name}" for name in ("audit", "civic_time", "constraints", "crypto", "db", "env", "field_errors", "locks", "migrations", "money", "rows", "tenancy", "tenant_state")}
    found = {f"{module} -> {target}" for module in core for target, _ in _imports(module) if target not in core}
    assert not found, f"Every feature may import these, so they must not import a feature: {sorted(found)}"


def test_no_new_imports_of_another_features_private_functions():
    _compare(
        _private_imports(),
        "private_imports.txt",
        "These import another feature's private function. Rename it without the underscore if it is meant to be shared:",
    )
