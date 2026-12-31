#!/usr/bin/env python3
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

"""Finds SQL whose text is not fixed in the source code.

Every text given to ``execute()``, ``executemany()`` or ``sql.SQL()`` is traced back to where it was written. It may be
made of literals, constants, choices between them, and parts composed with ``sql.Identifier``, ``sql.Placeholder`` or
``sql.Literal``. A parameter that becomes SQL is traced to each place that calls the function, so helpers such as
``writes.update_row(returning=...)`` need no rule of their own. Anything that cannot be traced is reported.

It reads the source only and never imports it.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterator
from typing import NamedTuple

# Text that is safe but cannot be traced, by file and function, and why. Prefer changing the code to adding one.
SQL_TEXT_ALLOWLIST = {
    ("backup/storage_admin.py", "_add_column_refs"): "tables and columns that modules declare in StoredFiles",
    ("backup/storage_admin.py", "_saved_copies"): "tables that modules declare in SavedCopies",
    ("values/civic_time.py", "_default_timezone"): "a setting of the server, used only when it is a known time zone name",
    ("db/__init__.py", "_prepare_app_role_once"): "statements that Postgres made with format() and %I from its own list of tables",
    ("schema_changes/migration.py", "apply"): "the text of a migration, which is a constant in a schema module",
    ("registry/module_parts.py", "filename"): "the table and columns that a module declares in StoredPdfTable",
    ("registry/module_parts.py", "files"): "the table and columns that a module declares in StoredFiles",
    ("registry/module_parts.py", "find"): "the table and columns that a module declares in StoredFiles",
    ("registry/module_parts.py", "key"): "the table and columns that a module declares in StoredFiles",
    ("registry/module_parts.py", "replace"): "the table and columns that a module declares in StoredFiles",
    ("registry/module_parts.py", "stored_at"): "the table and columns that a module declares in StoredPdfTable",
    ("setup/new_city.py", "<module>"): "the TABLES constants of the schema modules",
    ("setup/new_city.py", "bring_up_to_date"): "the TABLES constant of a module's schema",
    ("schema_changes/text_to_cents.py", "_change"): "the types of the columns that a migration declares in OldAmount",
}

HOW_TO_FIX = (
    "is not fixed text. Pass values as %s parameters; compose names with sql.Identifier(); choose between literals "
    "with if/else or a constant dict. If it is always safe, add it to SQL_TEXT_ALLOWLIST in scripts/sql_text.py with the reason"
)

# A path says which part of a value is meant: EACH item of it, or the one at a position.
EACH = "each"
Path = tuple

_EXECUTES = {"execute", "executemany"}
_COMPOSED = {"SQL", "Identifier", "Placeholder", "Literal", "Composed"}
_NUMBERS = {"len", "int", "float", "bool", "round", "id", "range"}
_SAME_ITEMS = {"list", "tuple", "set", "frozenset", "sorted", "reversed", "iter", "str"}
_SAME_TEXT = {"strip", "lstrip", "rstrip", "lower", "upper", "title", "copy", "removeprefix", "removesuffix", "replace", "split"}
_ADDS_ONE = {"append", "add", "insert"}
_ADDS_MANY = {"extend", "update"}
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


class Parsed(NamedTuple):
    rel: str
    tree: ast.Module


class Problem(NamedTuple):
    """A part of some SQL that was not traced to fixed text."""

    rel: str
    line: int
    function: str
    text: str


class Need(NamedTuple):
    """A parameter that becomes SQL, so its value at each call must be fixed text."""

    name: str
    path: Path


class Binding(NamedTuple):
    value: ast.AST
    path: Path


class Scope:
    """A function, or a module when ``node`` is one, with what each of its names is given."""

    def __init__(self, module: Module, node: ast.AST, outer: Scope | None) -> None:
        self.module, self.node, self.outer = module, node, outer
        self.name = getattr(node, "name", "<module>")
        self.bindings: dict[str, list[Binding]] = defaultdict(list)
        self.functions: dict[str, Scope] = {}
        self.imports: dict[str, tuple[str, str]] = {}
        self.calls: list[ast.Call] = []
        self.mentions: list[ast.AST] = []  # names that are used and not called
        self.returns: list[ast.AST] = []
        args = getattr(node, "args", None)
        self.positional = [a.arg for a in args.posonlyargs + args.args] if args else []
        self.defaults: dict[str, ast.AST] = {}
        self.rest: set[str] = set()
        if args:
            self.defaults = dict(zip(reversed(self.positional), reversed(args.defaults)))  # noqa: B905
            self.defaults.update({a.arg: d for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None})  # noqa: B905
            self.rest = {a.arg for a in (args.vararg, args.kwarg) if a}
        self.parameters = {*self.positional, *(a.arg for a in args.kwonlyargs), *self.rest} if args else set()

    def bind(self, target: ast.AST, value: ast.AST, path: Path) -> None:
        if isinstance(target, ast.Name):
            self.bindings[target.id].append(Binding(value, path))
        elif isinstance(target, ast.Starred):
            self.bind(target.value, value, path[:-1])
        elif isinstance(target, (ast.Tuple, ast.List)):
            for place, part in enumerate(target.elts):
                self.bind(part, value, (*path, place))
        elif isinstance(target, ast.Subscript):  # names["key"] = value
            self.bind_item(target.value, value, path)

    def bind_item(self, owner: ast.AST, value: ast.AST, path: Path) -> None:
        if isinstance(owner, ast.Name) and owner.id not in self.imports:
            self.bindings[owner.id].append(Binding(ast.List(elts=[_part(value, path)], ctx=ast.Load()), ()))


def _part(value: ast.AST, path: Path) -> ast.AST:
    """The value that a path leads to, as a node of its own."""
    for step in path:
        value = ast.copy_location(ast.Subscript(value=value, slice=ast.Constant(value=step), ctx=ast.Load()), value)
    return value


class Module(Scope):
    def __init__(self, rel: str, tree: ast.Module) -> None:
        self.rel = rel
        parts = rel[: -len(".py")].split("/")
        self.is_package = parts[-1] == "__init__"
        self.dotted = ".".join(parts[:-1] if self.is_package else parts)
        self.methods: list[Scope] = []
        self.scopes: list[Scope] = [self]
        super().__init__(self, tree, None)
        _Reader(self).read(tree)


class _Reader(ast.NodeVisitor):
    """Fills in the scopes of a module."""

    def __init__(self, module: Module) -> None:
        self.module, self.scope, self.in_class = module, module, False

    def read(self, tree: ast.Module) -> None:
        self.generic_visit(tree)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for outside in (*node.decorator_list, *node.args.defaults, *filter(None, node.args.kw_defaults)):
            self.visit(outside)
        outer, was_in_class = self.scope, self.in_class
        scope = Scope(self.module, node, outer)
        self.module.scopes.append(scope)
        if was_in_class:
            self.module.methods.append(scope)
        else:
            outer.functions[node.name] = scope
        self.scope, self.in_class = scope, False
        for statement in node.body:
            self.visit(statement)
        self.scope, self.in_class = outer, was_in_class

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        was_in_class, self.in_class = self.in_class, True
        for statement in node.body:
            if isinstance(statement, (*_FUNCTIONS, ast.ClassDef)):
                self.visit(statement)
            else:
                self.scope.calls += [n for n in ast.walk(statement) if isinstance(n, ast.Call)]
        self.in_class = was_in_class

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if not node.level:
            base = (node.module or "").split(".")
            base = base[1:] if base[0] == "app" else ["?"]
        else:
            parts = self.module.dotted.split(".") if self.module.dotted else []
            up = node.level - (1 if self.module.is_package else 0)
            base = parts[: len(parts) - up] + (node.module.split(".") if node.module else [])
        for alias in node.names:
            self.scope.imports[alias.asname or alias.name] = (".".join(base), alias.name)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self.scope.bind(target, node.value, ())
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value:
            self.scope.bind(node.target, node.value, ())
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.scope.bind(node.target, node.value, ())
        self.generic_visit(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.scope.bind(node.target, node.value, ())
        self.generic_visit(node)

    def visit_For(self, node: ast.For | ast.AsyncFor | ast.comprehension) -> None:
        self.scope.bind(node.target, node.iter, (EACH,))
        self.generic_visit(node)

    visit_AsyncFor = visit_For
    visit_comprehension = visit_For

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            if item.optional_vars:
                self.scope.bind(item.optional_vars, item.context_expr, ())
        self.generic_visit(node)

    visit_AsyncWith = visit_With

    def visit_Return(self, node: ast.Return) -> None:
        if node.value:
            self.scope.returns.append(node.value)
        self.generic_visit(node)

    def visit_Yield(self, node: ast.Yield) -> None:
        if node.value:
            self.scope.returns.append(ast.copy_location(ast.List(elts=[node.value], ctx=ast.Load()), node))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        self.scope.calls.append(node)
        if isinstance(node.func, ast.Attribute) and node.args:
            if node.func.attr in _ADDS_ONE:
                self.scope.bind_item(node.func.value, node.args[-1], ())
            elif node.func.attr in _ADDS_MANY and isinstance(node.func.value, ast.Name):
                self.scope.bindings[node.func.value.id].append(Binding(node.args[0], ()))
        if isinstance(node.func, ast.Attribute):
            self.visit(node.func.value)
        elif not isinstance(node.func, ast.Name):
            self.visit(node.func)
        for given in (*node.args, *node.keywords):
            self.visit(given)

    def visit_Name(self, node: ast.Name) -> None:
        self.scope.mentions.append(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.scope.mentions.append(node)
        self.generic_visit(node)


Found = set  # of Problem and Need


class SqlTexts:
    """Traces the SQL of a whole program."""

    def __init__(self, sources: list[Parsed]) -> None:
        self.modules = {m.dotted: m for m in (Module(s.rel, s.tree) for s in sources)}
        self.methods: dict[str, list[Scope]] = defaultdict(list)
        for module in self.modules.values():
            for method in module.methods:
                self.methods[method.name].append(method)
        self._tracing: set[tuple] = set()

    # ---- what a name is

    def imported(self, scope: Scope, name: str, depth: int = 0) -> Module | tuple[Module, str] | None:
        """The module, or the module and name, that an imported name stands for."""
        base, original = scope.imports[name]
        if whole := self.modules.get(f"{base}.{original}" if base else original):
            return whole
        module = self.modules.get(base)
        if not module or depth > 5:
            return None
        if original in module.imports and original not in module.functions:
            return self.imported(module, original, depth + 1)
        return module, original

    def owner(self, scope: Scope | None, name: str) -> tuple[Scope, str] | None:
        """The scope that gives a name its value, following imports."""
        while scope:
            if name in scope.parameters or name in scope.bindings or name in scope.functions:
                return scope, name
            if name in scope.imports:
                found = self.imported(scope, name)
                return found if isinstance(found, tuple) else None
            scope = scope.outer
        return None

    def attribute_owner(self, scope: Scope, node: ast.Attribute) -> tuple[Scope, str] | None:
        """For ``queries.COLUMNS``, the module and the name in it."""
        if not isinstance(node.value, ast.Name):
            return None
        at: Scope | None = scope
        while at and node.value.id not in at.imports:
            at = at.outer
        found = self.imported(at, node.value.id) if at else None
        return self.owner(found, node.attr) if isinstance(found, Module) else None

    def functions_called(self, scope: Scope, call: ast.Call) -> list[Scope]:
        if isinstance(call.func, ast.Name):
            found = self.owner(scope, call.func.id)
        elif isinstance(call.func, ast.Attribute):
            found = self.attribute_owner(scope, call.func)
            if not found and not self._is_imported(scope, call.func.value):
                return self.methods.get(call.func.attr, [])
        else:
            return []
        function = found[0].functions.get(found[1]) if found else None
        return [function] if function else []

    def _is_imported(self, scope: Scope | None, node: ast.AST) -> bool:
        while scope and isinstance(node, ast.Name):
            if node.id in scope.imports:
                return True
            scope = scope.outer
        return False

    # ---- tracing

    def trace(self, scope: Scope, node: ast.AST, path: Path = ()) -> Found:
        """What stops this value, or the part of it that the path leads to, from being fixed text."""
        key = (id(scope), id(node), path)
        if key in self._tracing:
            return set()
        if len(path) > 6:
            return self._unknown(scope, node)
        self._tracing.add(key)
        try:
            how = getattr(self, f"_trace_{type(node).__name__}", None)
            return how(scope, node, path) if how else self._unknown(scope, node)
        finally:
            self._tracing.discard(key)

    def _all(self, scope: Scope, nodes, path: Path = ()) -> Found:
        return set().union(*(self.trace(scope, node, path) for node in nodes))

    def _unknown(self, scope: Scope, node: ast.AST) -> Found:
        return {Problem(scope.module.rel, getattr(node, "lineno", 0), scope.name, ast.unparse(node)[:80])}

    def _trace_Constant(self, *_args) -> Found:
        return set()

    _trace_Compare = _trace_Constant

    def _trace_JoinedStr(self, scope: Scope, node: ast.JoinedStr, _path: Path) -> Found:
        return self._all(scope, [v.value for v in node.values if isinstance(v, ast.FormattedValue)])

    def _trace_BinOp(self, scope: Scope, node: ast.BinOp, path: Path) -> Found:
        if isinstance(node.op, ast.Mult):  # ["%s"] * len(names)
            return self.trace(scope, node.left, path)
        return self._all(scope, [node.left, node.right], path)

    def _trace_BoolOp(self, scope: Scope, node: ast.BoolOp, path: Path) -> Found:
        return self._all(scope, node.values, path)

    def _trace_IfExp(self, scope: Scope, node: ast.IfExp, path: Path) -> Found:
        return self._all(scope, [node.body, node.orelse], path)

    def _trace_List(self, scope: Scope, node: ast.List | ast.Tuple | ast.Set, path: Path) -> Found:
        parts, rest = node.elts, path[1:]
        starred = any(isinstance(p, ast.Starred) for p in parts)
        if path and isinstance(path[0], int) and not starred and path[0] < len(parts):
            parts = [parts[path[0]]]
        return set().union(*(
            self.trace(scope, p.value, (EACH, *rest)) if isinstance(p, ast.Starred) else self.trace(scope, p, rest) for p in parts
        ))

    _trace_Tuple = _trace_Set = _trace_List

    def _trace_Starred(self, scope: Scope, node: ast.Starred, path: Path) -> Found:
        return self.trace(scope, node.value, (EACH, *path))

    def _trace_ListComp(self, scope: Scope, node: ast.ListComp | ast.SetComp | ast.GeneratorExp, path: Path) -> Found:
        return self.trace(scope, node.elt, path[1:])

    _trace_SetComp = _trace_GeneratorExp = _trace_ListComp

    def _trace_Dict(self, scope: Scope, node: ast.Dict, path: Path) -> Found:
        """Going through a dict gives its keys. A named item gives a value."""
        if path and path[0] == EACH:
            return self._all(scope, [k for k in node.keys if k], path[1:])
        return self._all(scope, node.values, path[1:])

    def _trace_DictComp(self, scope: Scope, node: ast.DictComp, path: Path) -> Found:
        return self.trace(scope, node.key if path and path[0] == EACH else node.value, path[1:])

    def _trace_Subscript(self, scope: Scope, node: ast.Subscript, path: Path) -> Found:
        if isinstance(node.slice, ast.Slice):
            return self.trace(scope, node.value, path)
        step = node.slice.value if isinstance(node.slice, ast.Constant) else "chosen"
        return self.trace(scope, node.value, (step, *path))

    def _trace_NamedExpr(self, scope: Scope, node: ast.NamedExpr, path: Path) -> Found:
        return self.trace(scope, node.value, path)

    def _trace_Name(self, scope: Scope, node: ast.Name, path: Path) -> Found:
        return self._trace_owner(self.owner(scope, node.id), scope, node, path)

    def _trace_Attribute(self, scope: Scope, node: ast.Attribute, path: Path) -> Found:
        return self._trace_owner(self.attribute_owner(scope, node), scope, node, path)

    def _trace_owner(self, found: tuple[Scope, str] | None, scope: Scope, node: ast.AST, path: Path) -> Found:
        if not found or found[1] in found[0].functions:
            return self._unknown(scope, node)
        home, name = found
        problems = set().union(*(self.trace(home, b.value, (*b.path, *path)) for b in home.bindings.get(name, [])))
        if name in home.parameters:
            needed = {Need(name, path)}
            # A parameter of the function being traced is its caller's concern. One of an outer function is not traced.
            return problems | (needed if home is scope else self._unknown(scope, node))
        return problems if name in home.bindings else self._unknown(scope, node)

    # ---- calls

    def _trace_Call(self, scope: Scope, node: ast.Call, path: Path) -> Found:
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name in _COMPOSED:  # the text given to sql.SQL() is checked where it is given
            return set()
        if isinstance(node.func, ast.Name) and (builtin := self._trace_builtin(scope, node, name, path)) is not None:
            return builtin
        if isinstance(node.func, ast.Attribute) and (method := self._trace_method(scope, node, name, path)) is not None:
            return method
        functions = self.functions_called(scope, node)
        if not functions:
            return self._unknown(scope, node)
        return set().union(*(self._trace_returned(scope, node, function, path) for function in functions))

    def _trace_builtin(self, scope: Scope, node: ast.Call, name: str, path: Path) -> Found | None:
        if name in _NUMBERS:
            return set()
        if name in _SAME_ITEMS:
            return self._all(scope, node.args[:1], path)
        if name == "cast":
            return self._all(scope, node.args[1:], path)
        if name == "map" and len(node.args) > 1:
            made = ast.copy_location(ast.Call(func=node.args[0], args=[ast.Starred(value=a) for a in node.args[1:]], keywords=[]), node)
            return self.trace(scope, made, path[1:])
        if name == "enumerate":
            counted = len(path) > 1 and path[1] == 0
            return set() if counted else self._all(scope, node.args[:1], (*path[:1], *path[2:]))
        if name == "zip":
            chosen = node.args[path[1]:path[1] + 1] if len(path) > 1 and isinstance(path[1], int) else node.args
            return self._all(scope, chosen, (*path[:1], *path[2:]))
        return None

    def _trace_method(self, scope: Scope, node: ast.Call, name: str, path: Path) -> Found | None:
        on = node.func.value
        if name in ("format", "join"):
            if self._is_composed(scope, on):  # it quotes what is not composed
                return set()
            step = (EACH,) if name == "join" else ()
            return self.trace(scope, on) | self._all(scope, [*node.args, *(k.value for k in node.keywords)], step)
        if name == "get" and node.args:
            return self.trace(scope, on, ("chosen", *path)) | self._all(scope, node.args[1:2], path)
        if name in ("items", "values", "keys") and not node.args:
            return self._trace_dict_view(scope, on, name, path)
        if name in _SAME_TEXT:
            return self.trace(scope, on, path) | (self._all(scope, node.args) if name == "replace" else set())
        return None

    def _trace_dict_view(self, scope: Scope, on: ast.AST, name: str, path: Path) -> Found:
        keys, values = (EACH, *path[1:]), ("chosen", *path[1:])
        if name != "items":
            return self.trace(scope, on, keys if name == "keys" else values)
        if len(path) > 1 and path[1] in (0, 1):
            return self.trace(scope, on, (EACH if path[1] == 0 else "chosen", *path[2:]))
        return self.trace(scope, on, (EACH,)) | self.trace(scope, on, ("chosen",))

    def _is_composed(self, scope: Scope, node: ast.AST) -> bool:
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            on = getattr(node.func, "value", None)
            return name in _COMPOSED or (name in ("format", "join") and on is not None and self._is_composed(scope, on))
        if isinstance(node, ast.Name) and (found := self.owner(scope, node.id)):
            given = found[0].bindings.get(found[1], [])
            return bool(given) and found[1] not in found[0].parameters and all(
                not b.path and not isinstance(b.value, ast.Name) and self._is_composed(found[0], b.value) for b in given
            )
        return False

    def _trace_returned(self, scope: Scope, call: ast.Call, function: Scope, path: Path) -> Found:
        found = self._all(function, function.returns, path) if function.returns else self._unknown(scope, call)
        problems = {f for f in found if isinstance(f, Problem)}
        needs = (f for f in found if isinstance(f, Need))
        return problems.union(*(self.trace_argument(scope, call, function, need) for need in needs))

    def trace_argument(self, scope: Scope, call: ast.Call, function: Scope, need: Need) -> Found:
        """Whether this call gives fixed text for a parameter that becomes SQL."""
        for keyword in call.keywords:
            if keyword.arg == need.name:
                return self.trace(scope, keyword.value, need.path)
        names = function.positional
        if names[:1] == ["self"] or names[:1] == ["cls"]:
            names = names[1:]
        place = names.index(need.name) if need.name in names else None
        given = call.args
        starred = next((n for n, a in enumerate(given) if isinstance(a, ast.Starred)), None)
        if place is not None and (starred is None or place < starred) and place < len(given):
            return self.trace(scope, given[place], need.path)
        if starred is not None or need.name in function.rest or any(k.arg is None for k in call.keywords):
            return self._all(scope, self._gathered(call), (EACH, *need.path))
        return self.trace(function, function.defaults[need.name], need.path) if need.name in function.defaults else set()

    @staticmethod
    def _gathered(call: ast.Call) -> Iterator[ast.AST]:
        """The arguments of a call that a parameter was not matched to one by one."""
        yield ast.copy_location(ast.List(elts=list(call.args), ctx=ast.Load()), call)
        yield from (ast.copy_location(ast.List(elts=[k.value], ctx=ast.Load()), call) for k in call.keywords)

    # ---- the whole program

    def _sql_given(self, scope: Scope) -> Iterator[ast.AST]:
        for call in scope.calls:
            name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
            text = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg in ("query", "obj")), None)
            if text and (name == "SQL" or (name in _EXECUTES and isinstance(call.func, ast.Attribute))):
                yield text

    def problems(self) -> set[Problem]:
        scopes = [scope for module in self.modules.values() for scope in module.scopes]
        calls: dict[Scope, list[tuple[Scope, ast.Call]]] = defaultdict(list)
        for scope in scopes:
            for call in scope.calls:
                for function in self.functions_called(scope, call):
                    calls[function].append((scope, call))
        found: set[Problem] = set()
        needs: set[tuple[Scope, Need]] = set()
        waiting = [(scope, self.trace(scope, text)) for scope in scopes for text in self._sql_given(scope)]
        while waiting:
            function, results = waiting.pop()
            found |= {f for f in results if isinstance(f, Problem)}
            for need in {f for f in results if isinstance(f, Need)}:
                if (function, need) not in needs:
                    needs.add((function, need))
                    waiting += [(scope, self.trace_argument(scope, call, function, need)) for scope, call in calls[function]]
        return found | self._called_from_elsewhere(scopes, needs)

    def _called_from_elsewhere(self, scopes: list[Scope], needs: set[tuple[Scope, Need]]) -> set[Problem]:
        """Functions with a parameter that becomes SQL, where not every call can be seen: routes, and those passed on."""
        names: dict[Scope, set[str]] = defaultdict(set)
        for function, need in needs:
            names[function].add(need.name)
        found = {
            Problem(function.module.rel, function.node.lineno, function.name, ", ".join(sorted(used)))
            for function, used in names.items()
            if any(_is_route(d) for d in function.node.decorator_list)
        }
        for scope in scopes:
            for node in scope.mentions:
                at = self.owner(scope, node.id) if isinstance(node, ast.Name) else self.attribute_owner(scope, node)
                if at and at[0].functions.get(at[1]) in names:
                    found.add(Problem(scope.module.rel, node.lineno, scope.name, ast.unparse(node)))
        return found


def _is_route(decorator: ast.AST) -> bool:
    """Whether the web framework calls the function, with what the visitor sent."""
    return (
        isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr in ("get", "post", "put", "patch", "delete", "api_route")
    )


def check_sql_text(sources: list[Parsed]) -> list[str]:
    return [
        f"{p.rel}:{p.line}: SQL in {p.function}() is made with `{p.text}`, which {HOW_TO_FIX}"
        for p in sorted(SqlTexts(sources).problems())
        if (p.rel, p.function) not in SQL_TEXT_ALLOWLIST
    ]
