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

"""Which function of the server uses which, read from the code without running it.

It follows names and imports. It does not follow a function kept in a table, such as what one module offers another.
"""

import ast
import re
from functools import cache

from tests.support.paths import REPO

APP = REPO / "api" / "app"
_Function = ast.FunctionDef | ast.AsyncFunctionDef


def _functions() -> dict[str, tuple[_Function, dict[str, str]]]:
    """Every function at the top of a file, by "file.py:name", with what the names in that file stand for."""
    return _read_app()[0]


def _names() -> dict[str, dict[str, str]]:
    """What the names in each file stand for."""
    return _read_app()[1]


@cache
def _read_app():
    found, names_of = {}, {}
    for path in sorted(APP.rglob("*.py")):
        name, tree = path.relative_to(APP).as_posix(), ast.parse(path.read_text(encoding="utf-8"))
        here = [node for node in tree.body if isinstance(node, _Function)]
        names = {node.name: f"{name}:{node.name}" for node in here}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                folder = path.parents[node.level - 1] / (node.module or "").replace(".", "/")
                for alias in node.names:
                    module, inside = folder.with_suffix(".py"), folder / f"{alias.name}.py"
                    if inside.is_file():
                        names[alias.asname or alias.name] = inside.relative_to(APP).as_posix()
                    elif module.is_file():
                        names[alias.asname or alias.name] = f"{module.relative_to(APP).as_posix()}:{alias.name}"
                    elif (folder / "__init__.py").is_file():
                        names[alias.asname or alias.name] = f"{(folder / '__init__.py').relative_to(APP).as_posix()}:{alias.name}"
        found.update({f"{name}:{node.name}": (node, names) for node in here})
        names_of[name] = names
    return found, names_of


def _where_it_is_written(name: str) -> str:
    """Follow a function through files that only pass it on."""
    while name not in _functions() and (passed_on := _names().get(name.partition(":")[0], {}).get(name.partition(":")[2])):
        name = passed_on
    return name


@cache
def calls(function: str) -> frozenset[str]:
    """The functions of the app that this one uses itself."""
    node, names = _functions()[function]
    called = set()
    for part in ast.walk(node):
        if isinstance(part, ast.Name) and part.id in names:
            called.add(names[part.id])
        elif isinstance(part, ast.Attribute) and isinstance(part.value, ast.Name) and part.value.id in names:
            called.add(f"{names[part.value.id]}:{part.attr}")
    return frozenset({_where_it_is_written(name) for name in called} & _functions().keys())


@cache
def reached_from(function: str, leaving_out: frozenset[str] = frozenset()) -> frozenset[str]:
    """The function itself, and every function it uses, directly or through others, apart from `leaving_out`."""
    seen, waiting = set(leaving_out), [function]
    while waiting:
        now = waiting.pop()
        if now not in seen:
            seen.add(now)
            waiting += calls(now) if now in _functions() else ()
    return frozenset(seen - leaving_out)


def reaches(function: str, target: str, *, leaving_out: frozenset[str] = frozenset()) -> bool:
    """Whether `function` uses `target`, itself or through the functions it calls, apart from `leaving_out`."""
    return target in reached_from(function, leaving_out)


@cache
def _fields_by_class() -> dict[str, tuple[frozenset[str], tuple[str, ...]]]:
    """The fields that each class in the app adds, and the names in its bases, by the name of the class."""
    found = {}
    for path in sorted(APP.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef):
                fields, bases = found.get(node.name, (frozenset(), ()))
                own = {part.target.id for part in node.body if isinstance(part, ast.AnnAssign) and isinstance(part.target, ast.Name)}
                found[node.name] = (fields | own, (*bases, *_words(*node.bases)))
    return found


def _words(*nodes: ast.expr | None) -> list[str]:
    return [name for node in nodes if node for name in re.findall(r"\w+", ast.unparse(node))]


def takes(function: str) -> set[str]:
    """What a route can be sent: its own parameters, and the fields of the classes they are read into."""
    arguments = _functions()[function][0].args
    given = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    names, seen, waiting = {argument.arg for argument in given}, set(), _words(*(argument.annotation for argument in given))
    while waiting:
        now = waiting.pop()
        if now not in seen and now in _fields_by_class():
            seen.add(now)
            fields, bases = _fields_by_class()[now]
            names |= fields
            waiting += bases
    return names


def name_of(function) -> str:
    """The name here of a function that was imported."""
    module = function.__module__.removeprefix("app.").replace(".", "/")
    file = f"{module}.py" if (APP / f"{module}.py").is_file() else f"{module}/__init__.py"
    return f"{file}:{function.__name__}"


def functions() -> dict[str, _Function]:
    """Every function at the top of a file, by "file.py:name"."""
    return {name: node for name, (node, _) in _functions().items()}


@cache
def routes() -> dict[str, str]:
    """Every route by its function, "file.py:name", with its method and the address as written there."""
    found = {}
    for function, (node, _) in _functions().items():
        for decorator in node.decorator_list:
            if match := re.match(r"\w*router\.(get|post|put|patch|delete)\('([^']*)'", ast.unparse(decorator)):
                found[function] = f"{match[1].upper()} {match[2]}"
    return found
