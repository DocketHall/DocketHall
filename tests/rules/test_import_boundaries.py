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


"""No loops, no imports of a higher layer, and no imports of another feature's routes or private functions.

Imports inside functions count. A feature is a module or package directly under ``app``.
"""

import ast
import os
import subprocess
import tomllib
from functools import cache

import grimp

from tests.support.paths import REPO

APP = REPO / "api" / "app"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

@cache
def layers():
    """The packages directly under ``app``, by layer: "app", "features", "services" and "core"."""
    contracts = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["importlinter"]["contracts"]
    found = next(contract["layers"] for contract in contracts if contract["type"] == "layers")
    return dict(zip(("app", "features", "services", "core"), ([name.strip() for name in line.split(":")] for line in found), strict=True))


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


def _private_imports():
    return {
        f"{module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if name and name.startswith("_") and not name.startswith("__")
        and _feature(module) != _feature(target) and _is_function(target, name)
    }


def _feature(module):
    """The module or package directly under ``app`` that ``module`` belongs to; "" for ``app`` itself."""
    return ".".join(module.split(".")[1:2])


def test_packages_import_only_what_they_may():
    """The rules are in pyproject.toml, under ``[tool.importlinter]``."""
    run = subprocess.run(
        ["lint-imports", "--no-cache"], cwd=REPO, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(REPO / "api")},
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "4 kept, 0 broken" in run.stdout


def test_no_two_files_import_each_other_in_a_loop():
    graph = grimp.build_graph("app", exclude_type_checking_imports=True, cache_dir=None)
    found = "".join(
        f"\n  {module} -> {target}"
        for module in sorted(graph.modules)
        for target in graph.find_modules_directly_imported_by(module)
        if graph.chain_exists(importer=target, imported=module)
    )
    assert not found, f"Moving an import into a function does not break a loop:{found}"


def test_no_imports_of_another_features_private_functions():
    found = "".join(f"\n  {line}" for line in sorted(_private_imports()))
    assert not found, f"Rename these without the underscore if they are meant to be shared:{found}"


def _is_route(node):
    return isinstance(node, FUNCTIONS) and any(
        isinstance(mark, ast.Call)
        and isinstance(mark.func, ast.Attribute)
        and mark.func.attr in {"get", "post", "put", "patch", "delete"}
        and "router" in ast.unparse(mark.func.value)
        for mark in node.decorator_list
    )


def test_no_imports_of_another_features_routes():
    routes = {f"{module}.{node.name}" for module, (tree, _) in _modules().items() for node in tree.body if _is_route(node)}
    assert routes, "No routes were found, so this checked nothing"
    found = "".join(
        f"\n  {module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if f"{target}.{name}" in routes and _feature(module) != _feature(target)
    )
    assert not found, f"These import a route. Move its work into a function that both can call:{found}"


def _is_route_file(module):
    return module.rpartition(".")[2] == "routes" or module.endswith("_routes")


def test_a_route_file_gives_away_only_its_router():
    """What a route does for others, such as the assistant, is in a module both can call."""
    assert any(_is_route_file(module) for module in _modules()), "No route files were found, so this checked nothing"
    found = "".join(
        f"\n  {module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if name and _is_route_file(target) and not name.endswith("router")
    )
    assert not found, f"Move these out of the route file, to the module that has its rules:{found}"
