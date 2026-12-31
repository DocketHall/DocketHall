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

"""Works out the text of every query in the app, without running the code around it.

The function around each ``execute()`` is followed from its first line to the query, once for each way through it, with
the real constants of the app. What comes from a request or from the database is ``Unknown``: an ``if`` that depends on
it is followed both ways, and a loop over it is gone through once. When a parameter becomes part of the text, each call
of the function is followed in the same way to see what it gives.

Only the text is worked out. A query is never sent from here, and the app's own functions are read, not called.
"""

from __future__ import annotations

import ast
import builtins
import importlib
import inspect
import operator
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, is_dataclass
from functools import cache
from types import FunctionType, ModuleType
from typing import Any, NamedTuple

from psycopg import sql
from pydantic import BaseModel

from sql_text import Module, Parsed, Scope, SqlTexts

MOST_WAYS = 12  # combinations of answers through one function
DEEPEST = 12  # functions calling functions


class Place(NamedTuple):
    file: str
    line: int
    function: str


@dataclass(frozen=True)
class Unknown:
    """A value that only a running app has. ``of`` names the parameters it came from, ``where`` any other source."""

    of: frozenset[str] = frozenset()
    where: frozenset[Place] = frozenset()
    record: type | None = None  # the request model or named tuple that it is, and which of its fields were given
    sent: tuple[str, ...] = ()


class OneOf(list):
    """An answer that is each of these in turn."""


class Query(NamedTuple):
    place: Place
    text: str
    has_values: bool


class _Reached(Exception):  # noqa: N818 - not an error: the way through the function got to where it was going
    pass


class _Returned(Exception):  # noqa: N818
    def __init__(self, value: Any) -> None:
        self.value = value


class _Left(Exception):  # noqa: N818 - break or continue
    pass


class _Ended(Exception):  # noqa: N818 - this way never gets there
    pass


class _Choices:
    """The ways through a function. A way is the answer to each question met on it: 0 for yes, 1 for no.

    Every answer to every question is tried at least once. Every combination is, up to MOST_WAYS of them.
    """

    def __init__(self, *, open_minded: bool = False) -> None:
        self.open_minded = open_minded  # ask also what is known, because this server's settings may have decided it
        self.way: list[int] = []
        self.met: list[tuple[Any, int]] = []  # each question on this way, and how many answers it has
        self.answers: dict[Any, int] = {}
        self.tried: set[tuple[Any, int]] = set()
        self.new: list[list[int]] = []  # ways to an answer that was not tried yet
        self.combinations: list[list[int]] = []
        self.followed = 0
        self.decided_by: set[str] = set()  # parameters that a question was about

    def pick(self, question: Any, options: int) -> int:
        """The same question gets the same answer until the next way."""
        if question not in self.answers:
            at = len(self.met)
            self.met.append((question, options))
            if at == len(self.way):
                self.way.append(0)
            self.answers[question] = self.way[at]
        return self.answers[question]

    def next(self) -> bool:
        """Go on to a way that was not followed yet, if there is one."""
        self.tried |= {(question, answer) for (question, _), answer in zip(self.met, self.way, strict=True)}
        for at in range(self.fixed, len(self.met)):
            question, options = self.met[at]
            for answer in range(1, options):
                (self.combinations if (question, answer) in self.tried else self.new).append([*self.way[:at], answer])
                self.tried.add((question, answer))
        self.followed += 1
        if not self.new and (not self.combinations or self.followed >= MOST_WAYS):
            return False
        self.way = (self.new or self.combinations).pop()
        self.fixed = len(self.way)
        self.met, self.answers = [], {}
        return True

    fixed = 0


@dataclass
class _Frame:
    """A function that is being followed, with what its names hold."""

    scope: Scope
    choices: _Choices
    names: dict[str, Any]
    depth: int = 0
    target: ast.AST | None = None
    wanted: set[str] = field(default_factory=set)
    outer: _Frame | None = None
    guards: frozenset[str] = frozenset()  # names that decide whether a wanted name changes


_PURE = {
    len, str, int, bool, list, tuple, set, frozenset, dict, sorted, reversed, enumerate, zip, range, min, max, sum, any, all, repr, abs,
    isinstance, issubclass, hasattr, callable,
    dict.fromkeys, sql.SQL, sql.Identifier, sql.Placeholder, sql.Literal, sql.Composed,
}
_PLAIN = (str, int, bytes, list, tuple, dict, set, frozenset, sql.Composable, type({}.keys()), type({}.values()), type({}.items()))
_OPERATORS: dict[type, Callable] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Mod: operator.mod, ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_, ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
    ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Is: operator.is_, ast.IsNot: operator.is_not,
    ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
}
_CHANGES = {"append", "add", "insert", "extend", "update", "setdefault", "remove", "discard", "pop"}


def _unknown_in(values: Iterable[Any]) -> Unknown | None:
    """What is not known in these values or, for lists and tuples, in what they hold."""
    of: set[str] = set()
    where: set[Place] = set()
    found = False
    for value in values:
        inside = _unknown_in(value) if isinstance(value, (list, tuple, set, frozenset)) and not isinstance(value, Unknown) else value
        if isinstance(inside, Unknown):
            found = True
            of |= inside.of
            where |= inside.where
    return Unknown(frozenset(of), frozenset(where)) if found else None


@cache
def _fields(kind: Any) -> tuple[str, ...]:
    if not inspect.isclass(kind):
        return ()
    return tuple(kind.model_fields) if issubclass(kind, BaseModel) else getattr(kind, "_fields", ())


def _each(items: Any) -> list[Any]:
    """The items to go through: for a request model its fields, and for what is not known one that stands for all."""
    if not isinstance(items, Unknown):
        return list(items or ())
    if items.record and not items.of and issubclass(items.record, BaseModel):
        return [(field, Unknown()) for field in items.sent or _fields(items.record)]
    return [Unknown(items.of, items.where)]


@cache
def _names_in(node: ast.AST) -> frozenset[str]:
    return frozenset(n.id for n in ast.walk(node) if isinstance(n, ast.Name))


@cache
def _parts(node: ast.AST) -> frozenset[ast.AST]:
    return frozenset(ast.walk(node))


def _within(node: ast.AST, inside: ast.AST) -> bool:
    return node in _parts(inside)


@cache
def _comprehensions(node: ast.AST) -> list[Any]:
    return [n for n in ast.walk(node) if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp))]


def _bound_names(target: ast.AST) -> set[str]:
    """The names an assignment changes, such as ``values`` for ``values["title"] = title``."""
    while isinstance(target, (ast.Subscript, ast.Attribute, ast.Starred)):
        target = target.value
    if isinstance(target, (ast.Tuple, ast.List)):
        return set().union(*(_bound_names(t) for t in target.elts)) if target.elts else set()
    return {target.id} if isinstance(target, ast.Name) else set()


@cache
def _conditionals(node: ast.AST) -> list[ast.IfExp]:
    return [n for n in ast.walk(node) if isinstance(n, ast.IfExp)]


@cache
def _changes(node: ast.AST) -> list[tuple[set[str], list[ast.AST]]]:
    return list(_find_changes(node))


def _find_changes(node: ast.AST) -> Iterator[tuple[set[str], list[ast.AST]]]:
    """Each change of a name anywhere in a statement: which names, and what they are given."""
    for n in ast.walk(node):
        if isinstance(n, ast.Assign):
            yield set().union(*(_bound_names(t) for t in n.targets)), [n.value, *n.targets]
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and n.value:
            yield _bound_names(n.target), [n.value, n.target]
        elif isinstance(n, (ast.For, ast.AsyncFor)):
            yield _bound_names(n.target), [n.iter]
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in _CHANGES:
            yield _bound_names(n.func.value), [*n.args, *(k.value for k in n.keywords)]


@cache
def _written(node: ast.AST) -> str:
    return ast.unparse(node)


@cache
def _is_generator(node: ast.AST) -> bool:
    return any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(node))


@cache
def _leaves(node: ast.AST) -> bool:
    return any(isinstance(n, (ast.Return, ast.Raise, ast.Break, ast.Continue)) for n in ast.walk(node))


class QueryTexts:
    """The queries of a program, given its source files.

    ``examples`` gives values for the parameters of a function, by file and name, where its calls do not tell them.
    ``answers`` says what a function returns, given its arguments by name, where following it would not tell.
    """

    def __init__(
        self, sources: list[Parsed], examples: dict[tuple[str, str], list[dict[str, Any]]] | None = None,
        answers: dict[tuple[str, str], Callable[[dict[str, Any]], Any]] | None = None,
    ) -> None:
        self.program = SqlTexts(sources)
        self.scopes = [s for m in self.program.modules.values() for s in m.scopes]
        self.by_name: dict[tuple[str, str], list[Scope]] = defaultdict(list)
        for scope in self.scopes:
            if not isinstance(scope, Module):
                self.by_name[scope.module.dotted, scope.name].append(scope)
        self.calls: dict[Scope, list[tuple[Scope, ast.Call]]] = defaultdict(list)
        for scope in self.scopes:
            for call in scope.calls:
                for function in self.program.functions_called(scope, call):
                    self.calls[function].append((scope, call))
        self.examples = examples or {}
        self.answers = answers or {}
        for key in {*self.examples, *self.answers} - {(s.module.rel, s.name) for s in self.scopes}:
            raise ValueError(f"{key[0]} has no function {key[1]}")
        self._given: dict[tuple, list[dict[str, Any]]] = {}
        self._cut_short = False
        self._wanted: dict[tuple, set[str]] = {}

    # ---- queries

    def queries(self, files: Callable[[str], bool] = lambda _: True) -> tuple[set[Query], dict[Place, set[Place]]]:
        """Every text, and for each query with text that could not be worked out, where that part came from."""
        found: set[Query] = set()
        unread: dict[Place, set[Place]] = defaultdict(set)
        for scope in self.scopes:
            if not files(scope.module.rel):
                continue
            for call in scope.calls:
                if not (isinstance(call.func, ast.Attribute) and call.func.attr in ("execute", "executemany") and call.args):
                    continue
                place = self.place(scope, call)
                has_values = len(call.args) > 1 or bool(call.keywords)
                texts = 0
                for (value,) in self.values(scope, call, [call.args[0]]):
                    if isinstance(value, Unknown):
                        unread[place] |= value.where or {place}
                        continue
                    texts += 1
                    text = value.as_string(None) if isinstance(value, sql.Composable) else value
                    found.add(Query(place, text, has_values))
                if not texts and place not in unread:
                    unread[place].add(place)
        return found, unread

    @staticmethod
    def place(scope: Scope, node: ast.AST) -> Place:
        return Place(scope.module.rel, getattr(node, "lineno", 0), scope.name)

    def values(self, scope: Scope, target: ast.AST, wanted: list[ast.AST], callers: tuple = (), needed_first: int | None = None) -> list[tuple]:
        """What these expressions can hold when the function gets to ``target``. Parameters are looked up at the calls.

        Only the first ``needed_first`` of them have to be known. The others only tell apart the ways through a function.
        """
        first = needed_first or len(wanted)
        # When no way gets there, a setting of this server decided against it, such as demo mode. Then all are followed.
        return self._values(scope, target, wanted, callers, first, open_minded=False) or self._values(
            scope, target, wanted, callers, first, open_minded=True
        )

    def _values(
        self, scope: Scope, target: ast.AST, wanted: list[ast.AST], callers: tuple, needed_first: int, *, open_minded: bool
    ) -> list[tuple]:
        waiting: list[dict[str, Any]] = [{}]
        done: dict[str, tuple] = {}
        looked_up: set[frozenset[str]] = set()
        while waiting:
            given = waiting.pop()
            needed: set[str] = set()
            also: set[str] = set()
            choices = _Choices(open_minded=open_minded)
            for result in self.ways(scope, target, wanted, given, choices):
                also |= (_unknown_in(result[needed_first:]) or Unknown()).of
                known = tuple(
                    Unknown() if place >= needed_first and _unknown_in([value]) else value
                    for place, value in enumerate(result)
                )
                unknown = _unknown_in(known)
                if unknown and unknown.of:
                    needed |= unknown.of
                else:
                    done.setdefault(repr(known), known)
            if needed:
                needed |= {name for name in given if name in needed or not isinstance(given[name], Unknown)}
                names = frozenset(needed)
                if names not in looked_up:
                    looked_up.add(names)
                    waiting += self.given_by_callers(scope, names, frozenset(choices.decided_by | also) - names, callers)
        return list(done.values())

    def given_by_callers(self, scope: Scope, names: frozenset[str], others: frozenset[str], callers: tuple) -> list[dict[str, Any]]:
        """What each call of the function gives for these parameters, and for ``others`` where that is known."""
        examples = self.examples.get((scope.module.rel, scope.name), [])
        if any("self" in given for given in examples):  # the calls of a method are only known by its name
            return examples
        key = (scope, names, others)
        if key in self._given:
            return self._given[key]
        if scope in callers or len(callers) > DEEPEST:
            self._cut_short = True  # a function that calls itself: what it gives here is found on another way
            return []
        was_cut, self._cut_short = self._cut_short, False
        found: dict[str, dict[str, Any]] = {}
        for caller, call in self.calls[scope]:
            order = [*sorted(names), *sorted(others)]
            wanted = [self.argument(scope, call, name) for name in order]
            for values in self.values(caller, call, wanted, (*callers, scope), len(names)):
                given = dict(zip(order, values, strict=True))
                found.setdefault(repr(given), given)
        if examples:
            found = {key: given for key, given in found.items() if not _unknown_in(given[name] for name in names)}
            found |= {repr(given): given for given in examples}
        if not found:
            nowhere = Unknown(where=frozenset({self.place(scope, scope.node)}))
            found[""] = dict.fromkeys(names, nowhere)
        if not callers or not self._cut_short:
            self._given[key] = list(found.values())
        self._cut_short = self._cut_short or was_cut
        return list(found.values())

    def argument(self, function: Scope, call: ast.Call, name: str) -> ast.AST:
        for keyword in call.keywords:
            if keyword.arg == name:
                return keyword.value
        names = function.positional
        if names[:1] in (["self"], ["cls"]):
            if name == names[0] and isinstance(call.func, ast.Attribute):
                return call.func.value
            names = names[1:]
        if name in names and names.index(name) < len(call.args) and not any(isinstance(a, ast.Starred) for a in call.args):
            return call.args[names.index(name)]
        if name in function.rest:
            return self._rest(function, call, name)
        if name in function.defaults:
            return _In(function, function.defaults[name])
        return ast.Name(id="*", ctx=ast.Load(), lineno=call.lineno)

    @staticmethod
    def _rest(function: Scope, call: ast.Call, name: str) -> ast.AST:
        """What a call gives to ``*values`` or ``**values``."""
        arguments = function.node.args  # type: ignore[attr-defined]
        if arguments.vararg and arguments.vararg.arg == name:
            return ast.Tuple(elts=call.args[len(function.positional):], ctx=ast.Load(), lineno=call.lineno)
        more = [k for k in call.keywords if k.arg not in function.parameters]
        return ast.Dict(
            keys=[ast.Constant(value=k.arg) if k.arg else None for k in more], values=[k.value for k in more], lineno=call.lineno,
        )

    # ---- the ways through a function

    def ways(
        self, scope: Scope, target: ast.AST, wanted: list[ast.AST], given: dict[str, Any], choices: _Choices
    ) -> Iterator[tuple]:
        while True:
            frame = self.enter(scope, target, wanted, given, choices)
            if frame:
                try:
                    result = tuple(self.value(frame, node) for node in wanted)
                    yield result
                except _Ended:
                    pass
            if not choices.next():
                return

    def enter(self, scope: Scope, target: ast.AST, wanted: list[ast.AST], given: dict, choices: _Choices) -> _Frame | None:
        """The function on its way through, stopped at the target, or None when this way does not get there."""
        outer = None
        if scope.outer and not isinstance(scope.outer, Module):
            outer = self.enter(scope.outer, scope.node, [scope.node], {}, choices)
            if not outer:
                return None
        frame = _Frame(scope, choices, self.parameters(scope, given), target=target, outer=outer)
        frame.wanted = self.names_needed(scope, wanted, target)
        frame.guards = self.names_that_decide(scope, frame.wanted)
        try:
            self.run(frame, scope.node.body)
        except _Reached:
            return frame
        except (_Returned, _Ended, _Left):
            return None
        return None

    def parameters(self, scope: Scope, given: dict[str, Any]) -> dict[str, Any]:
        def unknown(name: str) -> Unknown:
            record = self.record_type(scope, name)
            # Nobody calls a route: what a visitor sends is all that its request model allows.
            return Unknown(record=record) if record and not self.calls[scope] else Unknown(of=frozenset({name}), record=record)

        return {name: given[name] if name in given else unknown(name) for name in scope.parameters}

    def record_type(self, scope: Scope, name: str) -> type | None:
        """The request model or named tuple that a parameter such as ``body: BillIn`` is declared to be."""
        arguments = getattr(scope.node, "args", None)
        everything = (*arguments.args, *arguments.kwonlyargs) if arguments else ()
        declared = next((a.annotation for a in everything if a.arg == name), None)
        if isinstance(declared, ast.BinOp):  # BillIn | None
            declared = declared.left
        if not isinstance(declared, ast.Name):
            return None
        kind = vars(self.module(scope.module)).get(declared.id)
        return kind if _fields(kind) else None

    def names_needed(self, scope: Scope, wanted: list[ast.AST], target: ast.AST | None) -> set[str]:
        """The names that the wanted expressions depend on, however far back."""
        key = (scope, *(id(w) for w in wanted), id(target))
        if key not in self._wanted:
            names = set().union(*(_names_in(w) for w in wanted if not isinstance(w, _In)))
            if target is not None:
                for around in _comprehensions(scope.node):
                    if _within(target, around):
                        names |= _names_in(around)
            changes = _changes(scope.node)
            while True:
                more = names.union(*(set().union(*map(_names_in, sources)) for bound, sources in changes if bound & names))
                if more == names:
                    break
                names = more
            self._wanted[key] = names
        return self._wanted[key]

    @staticmethod
    def names_that_decide(scope: Scope, wanted: set[str]) -> frozenset[str]:
        arguments = getattr(scope.node, "args", None)
        everything = (*arguments.args, *arguments.kwonlyargs) if arguments else ()
        flags = [a.arg for a in everything if a.annotation and _written(a.annotation) == "bool"]
        tests = [n.test for n in _parts(scope.node) if isinstance(n, ast.If) and any(bound & wanted for bound, _ in _changes(n))]
        return frozenset(flags).union(*map(_names_in, tests))

    # ---- statements

    def run(self, frame: _Frame, statements: list[ast.stmt]) -> None:
        for statement in statements:
            has_target = frame.target is not None and _within(frame.target, statement)
            matters = has_target or isinstance(statement, (ast.Return, ast.Raise, ast.Break, ast.Continue)) or any(
                bound & frame.wanted for bound, _ in _changes(statement)
            ) or (_leaves(statement) and self._leaving_matters(frame, statement))
            if statement is frame.target:
                raise _Reached
            if matters:
                getattr(self, f"_run_{type(statement).__name__}", self._run_simple)(frame, statement, has_target)

    @staticmethod
    def _leaving_matters(frame: _Frame, statement: ast.stmt) -> bool:
        if frame.target is None:  # following a function to what it returns
            return True
        return isinstance(statement, ast.If) and bool(_names_in(statement.test) & (frame.wanted | frame.guards))

    def _run_simple(self, frame: _Frame, statement: ast.stmt, has_target: bool) -> None:
        if has_target:
            self._reach(frame, statement)
        if isinstance(statement, (ast.Assign, ast.AnnAssign)) and statement.value:
            value = self.value(frame, statement.value)
            for target in statement.targets if isinstance(statement, ast.Assign) else [statement.target]:
                self.bind(frame, target, value)
        elif isinstance(statement, ast.AugAssign):
            self._run_added(frame, statement)
        elif isinstance(statement, ast.Expr):
            self.value(frame, statement.value)

    def _run_added(self, frame: _Frame, statement: ast.AugAssign) -> None:
        now = self.value(frame, ast.BinOp(left=_loaded(statement.target), op=statement.op, right=statement.value))
        self.bind(frame, statement.target, now)

    def _reach(self, frame: _Frame, node: ast.AST) -> None:
        """Stop at the target, if a condition in the same statement allows it. A comprehension around it gives one item."""
        for choice in _conditionals(node):
            for part, wanted in ((choice.body, True), (choice.orelse, False)):
                if _within(frame.target, part) and self.holds(frame, choice.test) is not wanted:  # type: ignore[arg-type]
                    raise _Ended
        for around in _comprehensions(node):
            if _within(frame.target, around):
                for generator in around.generators:
                    self.bind(frame, generator.target, self._one_of(frame, generator, self.value(frame, generator.iter)))
        raise _Reached

    def _one_of(self, frame: _Frame, at: ast.AST, items: Any) -> Any:
        if isinstance(items, Unknown):
            return items
        items = list(items or ())
        if not items and frame.choices.open_minded:
            return self.unknown(frame, at)
        if not items:
            raise _Ended
        return items[frame.choices.pick((frame.depth, id(at)), len(items))]

    def _run_FunctionDef(self, frame: _Frame, statement: ast.FunctionDef, _has_target: bool) -> None:
        return

    _run_AsyncFunctionDef = _run_ClassDef = _run_FunctionDef

    def _run_Return(self, frame: _Frame, statement: ast.Return, has_target: bool) -> None:
        if has_target:
            self._reach(frame, statement)
        raise _Returned(self.value(frame, statement.value) if statement.value and frame.target is None else None)

    def _run_Raise(self, frame: _Frame, statement: ast.Raise, has_target: bool) -> None:
        if has_target:
            self._reach(frame, statement)
        raise _Ended

    def _run_Break(self, *_args) -> None:
        raise _Left

    _run_Continue = _run_Break

    def _run_If(self, frame: _Frame, statement: ast.If, _has_target: bool) -> None:
        if frame.target is not None and _within(frame.target, statement.test):
            self._reach(frame, statement.test)
        self.run(frame, statement.body if self.holds(frame, statement.test) else statement.orelse)

    def _run_For(self, frame: _Frame, statement: ast.For, _has_target: bool) -> None:
        if frame.target is not None and _within(frame.target, statement.iter):
            self._reach(frame, statement.iter)
        items = self.value(frame, statement.iter)
        inside = frame.target is not None and any(_within(frame.target, s) for s in statement.body)
        if inside:
            items = [self._one_of(frame, statement, items)]
        elif isinstance(items, Unknown) and not items.record:
            items = [items] if frame.choices.pick((frame.depth, id(statement)), 2) == 0 else []
        for item in _each(items):
            self.bind(frame, statement.target, item)
            try:
                self.run(frame, statement.body)
            except _Left:
                continue
        self.run(frame, statement.orelse)

    _run_AsyncFor = _run_For

    def _run_While(self, frame: _Frame, statement: ast.While, _has_target: bool) -> None:
        if frame.target is not None and _within(frame.target, statement.test):
            self._reach(frame, statement.test)
        try:
            self.run(frame, statement.body)
        except _Left:
            return

    def _run_With(self, frame: _Frame, statement: ast.With, _has_target: bool) -> None:
        for item in statement.items:
            if frame.target is not None and _within(frame.target, item.context_expr):
                self._reach(frame, item.context_expr)
            if item.optional_vars:
                self.bind(frame, item.optional_vars, self.value(frame, item.context_expr))
        self.run(frame, statement.body)

    _run_AsyncWith = _run_With

    def _run_Try(self, frame: _Frame, statement: ast.Try, _has_target: bool) -> None:
        for handler in statement.handlers:
            if frame.target is not None and _within(frame.target, handler):
                self.run(frame, handler.body)
        self.run(frame, [*statement.body, *statement.orelse, *statement.finalbody])

    def _run_Match(self, frame: _Frame, statement: ast.Match, _has_target: bool) -> None:
        self.run(frame, statement.cases[frame.choices.pick((frame.depth, id(statement)), len(statement.cases))].body)

    def bind(self, frame: _Frame, target: ast.AST, value: Any) -> None:
        if isinstance(target, ast.Name):
            frame.names[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            self._bind_parts(frame, target, value)
        elif isinstance(target, ast.Subscript):
            holder, key = self.value(frame, target.value), self.value(frame, target.slice)
            if isinstance(holder, (dict, list)):
                if (unknown := _unknown_in([key])) or isinstance(holder, list):
                    self._forget(frame, target.value, unknown or Unknown(where=frozenset({self.place(frame.scope, target)})))
                else:
                    holder[key] = value

    def _bind_parts(self, frame: _Frame, target: ast.Tuple | ast.List, value: Any) -> None:
        if value is None:
            raise _Ended
        starred = next((n for n, t in enumerate(target.elts) if isinstance(t, ast.Starred)), None)
        if isinstance(value, Unknown) or starred is not None or len(list(value)) != len(target.elts):
            unknown = _unknown_in([value]) or Unknown(where=frozenset({self.place(frame.scope, target)}))
            for part in target.elts:
                self.bind(frame, part.value if isinstance(part, ast.Starred) else part, unknown)
            return
        for part, item in zip(target.elts, value, strict=True):
            self.bind(frame, part, item)

    def _forget(self, frame: _Frame, node: ast.AST, unknown: Unknown) -> None:
        if isinstance(node, ast.Name):
            frame.names[node.id] = unknown

    # ---- expressions

    def holds(self, frame: _Frame, test: ast.AST) -> bool:
        """Whether a condition is met on this way. Each part of it is a question of its own."""
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            return not self.holds(frame, test.operand)
        if isinstance(test, ast.BoolOp):
            return (all if isinstance(test.op, ast.And) else any)(self.holds(frame, part) for part in test.values)
        value = self.value(frame, test)
        if not isinstance(value, Unknown) and not frame.choices.open_minded:
            return bool(value)
        if isinstance(value, Unknown) and not frame.depth:
            frame.choices.decided_by |= value.of
        return frame.choices.pick((frame.scope, frame.depth, _written(test)), 2) == 0

    def value(self, frame: _Frame, node: ast.AST) -> Any:
        if isinstance(node, _In):
            return self.value(_Frame(node.scope, frame.choices, {}, frame.depth), node.node)
        how = getattr(self, f"_value_{type(node).__name__}", None)
        return how(frame, node) if how else self.unknown(frame, node)

    def unknown(self, frame: _Frame, node: ast.AST) -> Unknown:
        return Unknown(where=frozenset({self.place(frame.scope, node)}))

    def _value_Constant(self, _frame: _Frame, node: ast.Constant) -> Any:
        return node.value

    def _value_Name(self, frame: _Frame, node: ast.Name) -> Any:
        at: _Frame | None = frame
        while at:
            if node.id in at.names:
                return at.names[node.id]
            if node.id in at.scope.bindings and not isinstance(at.scope, Module):
                return self.unknown(frame, node)
            at = at.outer
        scope: Scope | None = frame.scope
        while scope and not isinstance(scope, Module):
            if node.id in scope.functions:
                return scope.functions[node.id]
            if node.id in scope.imports:
                base, name = scope.imports[node.id]
                return self._imported(frame, node, base, name)
            scope = scope.outer
        of = vars(self.module(frame.scope.module))
        return of[node.id] if node.id in of else getattr(builtins, node.id, self.unknown(frame, node))

    @staticmethod
    def module(module: Module) -> ModuleType:
        return importlib.import_module(f"app.{module.dotted}" if module.dotted else "app")

    def _imported(self, frame: _Frame, node: ast.AST, base: str, name: str) -> Any:
        if base == "?":
            return self.unknown(frame, node)
        home = importlib.import_module(f"app.{base}" if base else "app")
        return getattr(home, name) if hasattr(home, name) else importlib.import_module(f"{home.__name__}.{name}")

    def _value_Attribute(self, frame: _Frame, node: ast.Attribute) -> Any:
        on = self.value(frame, node.value)
        if isinstance(on, Scope):
            return self.unknown(frame, node)
        if isinstance(on, Unknown):
            if on.record and not on.of and node.attr == "model_fields_set":
                return list(on.sent or _fields(on.record))
            return Unknown(on.of, on.where)
        try:
            return getattr(on, node.attr)
        except Exception:  # noqa: BLE001 - a property may work something out from values that are not known here
            return self.unknown(frame, node)

    def _value_JoinedStr(self, frame: _Frame, node: ast.JoinedStr) -> Any:
        parts = [self.value(frame, v.value if isinstance(v, ast.FormattedValue) else v) for v in node.values]
        return _unknown_in(parts) or "".join(map(str, parts))

    def _value_BinOp(self, frame: _Frame, node: ast.BinOp) -> Any:
        left, right = self.value(frame, node.left), self.value(frame, node.right)
        if isinstance(node.op, ast.Mult) and isinstance(left, (str, list)) and isinstance(right, Unknown):
            return left  # ["%s"] * len(names)
        if isinstance(node.op, ast.Add) and isinstance(left, (list, tuple)) and type(left) is type(right):
            return left + right  # what is not known may be a value beside the text
        return self._operate(frame, node, type(node.op), left, right)

    def _operate(self, frame: _Frame, node: ast.AST, how: type, left: Any, right: Any) -> Any:
        if isinstance(left, Unknown) or isinstance(right, Unknown):
            return _unknown_in([left, right])
        if how is ast.BitOr and isinstance(left, (list, set, frozenset)):
            return list(dict.fromkeys([*left, *right]))  # sets are kept as lists
        try:
            return _OPERATORS[how](left, right)
        except (TypeError, KeyError, ValueError):
            return self.unknown(frame, node)

    def _value_Compare(self, frame: _Frame, node: ast.Compare) -> Any:
        parts = [self.value(frame, part) for part in (node.left, *node.comparators)]
        results = [self._operate(frame, node, type(op), a, b) for op, a, b in zip(node.ops, parts, parts[1:], strict=False)]
        return _unknown_in(results) or all(results)

    def _value_UnaryOp(self, frame: _Frame, node: ast.UnaryOp) -> Any:
        value = self.value(frame, node.operand)
        if isinstance(value, Unknown):
            return value
        return not value if isinstance(node.op, ast.Not) else self.unknown(frame, node)

    def _value_BoolOp(self, frame: _Frame, node: ast.BoolOp) -> Any:
        """The first value that settles it. One that is not known might not have."""
        settles = isinstance(node.op, ast.Or)
        unknown = []
        value: Any = None
        for part in node.values:
            value = self.value(frame, part)
            if isinstance(value, Unknown):
                unknown.append(value)
            elif bool(value) is settles:
                return value if not unknown or not settles else _unknown_in(unknown)
        return _unknown_in(unknown) or value

    def _value_IfExp(self, frame: _Frame, node: ast.IfExp) -> Any:
        return self.value(frame, node.body if self.holds(frame, node.test) else node.orelse)

    def _value_NamedExpr(self, frame: _Frame, node: ast.NamedExpr) -> Any:
        value = self.value(frame, node.value)
        self.bind(frame, node.target, value)
        return value

    def _items(self, frame: _Frame, nodes: list[ast.expr]) -> list | Unknown:
        items: list = []
        for node in nodes:
            value = self.value(frame, node.value if isinstance(node, ast.Starred) else node)
            if not isinstance(node, ast.Starred) or isinstance(value, Unknown):
                items.append(value)
            else:
                items += value
        return items

    def _value_List(self, frame: _Frame, node: ast.List) -> Any:
        return self._items(frame, node.elts)

    def _value_Tuple(self, frame: _Frame, node: ast.Tuple) -> Any:
        return tuple(self._items(frame, node.elts))

    def _value_Set(self, frame: _Frame, node: ast.Set) -> Any:
        return list(dict.fromkeys(self._items(frame, node.elts)))  # in the order written, so the text is the same each time

    def _value_Dict(self, frame: _Frame, node: ast.Dict) -> Any:
        made: dict = {}
        for key, value in zip(node.keys, node.values, strict=True):
            given = self.value(frame, value)
            name = self.value(frame, key) if key else given
            if isinstance(name, Unknown):
                return name
            made.update(given if key is None else {name: given})
        return made

    def _comprehended(self, frame: _Frame, node: Any, parts: list[ast.AST]) -> list[tuple]:
        """The parts for each item. An item is kept unless its condition is known not to hold."""
        inner = _Frame(frame.scope, frame.choices, dict(frame.names), frame.depth, outer=frame.outer)
        found: list[tuple] = []

        def go(generators: list[ast.comprehension]) -> None:
            if not generators:
                found.append(tuple(self.value(inner, part) for part in parts))
                return
            items = self.value(inner, generators[0].iter)
            for item in _each(items):
                self.bind(inner, generators[0].target, item)
                tests = [self.value(inner, test) for test in generators[0].ifs]
                if all(isinstance(test, Unknown) or test for test in tests):
                    go(generators[1:])

        go(node.generators)
        return found

    def _value_ListComp(self, frame: _Frame, node: ast.ListComp) -> Any:
        return [value for (value,) in self._comprehended(frame, node, [node.elt])]

    _value_GeneratorExp = _value_SetComp = _value_ListComp

    def _value_DictComp(self, frame: _Frame, node: ast.DictComp) -> Any:
        pairs = self._comprehended(frame, node, [node.key, node.value])
        return _unknown_in(key for key, _ in pairs) or dict(pairs)

    def _value_Subscript(self, frame: _Frame, node: ast.Subscript) -> Any:
        on = self.value(frame, node.value)
        if isinstance(on, Unknown):
            return on
        if isinstance(node.slice, ast.Slice):
            ends = [self.value(frame, e) if e else None for e in (node.slice.lower, node.slice.upper, node.slice.step)]
            return _unknown_in(ends) or on[slice(*ends)]
        key = self.value(frame, node.slice)
        if isinstance(key, Unknown):
            return self._one_of(frame, node, on.values() if isinstance(on, dict) else on) if isinstance(on, (dict, list, tuple)) else key
        try:
            return on[key]
        except (LookupError, TypeError):
            if frame.choices.open_minded:
                return self.unknown(frame, node)
            raise _Ended from None

    # ---- calls

    def _value_Call(self, frame: _Frame, node: ast.Call) -> Any:
        if isinstance(node.func, ast.Attribute):
            on = self.value(frame, node.func.value)
            if isinstance(on, Unknown):
                return self._ask_record(frame, node, on)
            if inspect.isclass(on) and issubclass(on, BaseModel):
                given = self.value(frame, node.args[0]) if node.args else None  # BillIn.model_validate({...})
                return Unknown(record=on, sent=tuple(given) if isinstance(given, dict) else ())
            if isinstance(on, _PLAIN):
                return self._method(frame, node, on)
        function = self.value(frame, node.func)
        if isinstance(function, Unknown):
            return function
        args = self._items(frame, node.args)
        given = {k.arg: self.value(frame, k.value) for k in node.keywords}
        if None in given:
            rest = given.pop(None)
            if not isinstance(rest, dict) and inspect.isclass(function) and _fields(function):
                return Unknown(record=function)
            if not isinstance(rest, dict):
                return _unknown_in([rest]) or self.unknown(frame, node)
            given |= rest
        return self.call(frame, node, function, args, given)

    def _ask_record(self, frame: _Frame, node: ast.Call, on: Unknown) -> Any:
        """``body.model_dump()`` gives all the fields that a request may send, each with a value that is not known."""
        name = node.func.attr  # type: ignore[attr-defined]
        kind = on.record
        if on.of or not kind or name not in ("model_dump", "_asdict"):
            return on
        given = {k.arg: self.value(frame, k.value) for k in node.keywords}
        if unknown := _unknown_in([given.get("include"), given.get("exclude")]):
            return unknown
        fields = _fields(kind)
        if on.sent and (given.get("exclude_none") or given.get("exclude_unset")):
            fields = on.sent
        kept = given.get("include") or fields
        return {field: Unknown() for field in fields if field in kept and field not in (given.get("exclude") or ())}

    def call(self, frame: _Frame, node: ast.AST, function: Any, args: list, given: dict) -> Any:
        if function is map:
            if isinstance(args[1], Unknown):
                return [self.call(frame, node, args[0], [args[1]], {})]
            return [self.call(frame, node, args[0], [item], {}) for item in args[1]]
        if function is getattr and isinstance(args[0], Unknown):
            return Unknown(args[0].of, args[0].where)
        if inspect.isclass(function) and issubclass(function, BaseModel):
            return Unknown(record=function, sent=tuple(given))
        if function is isinstance and isinstance(args[0], Unknown):
            composed = inspect.isclass(args[1]) and issubclass(args[1], sql.Composable)
            return False if composed else args[0]  # SQL is always written in the code, so it is known
        if function in (list, tuple, sorted, reversed, enumerate, zip) and not any(isinstance(a, Unknown) for a in args):
            return self._really(frame, node, function, args, given)
        if function in _PURE if isinstance(function, (type, type(len))) else False:
            return _unknown_in([*args, *given.values()]) or self._really(frame, node, function, args, given)
        if inspect.isclass(function) and (is_dataclass(function) or issubclass(function, tuple)):
            return self._really(frame, node, function, args, given)
        return self._app_function(frame, node, function, args, given)

    def _really(self, frame: _Frame, node: ast.AST, function: Callable, args: list, given: dict) -> Any:
        try:
            made = function(*args, **given)
        except Exception:  # noqa: BLE001 - it was given something that only makes sense in a running app
            return _unknown_in([*args, *given.values()]) or self.unknown(frame, node)
        return list(made) if isinstance(made, (enumerate, zip, reversed)) else made

    def _method(self, frame: _Frame, node: ast.Call, on: Any) -> Any:
        name = node.func.attr  # type: ignore[attr-defined]
        if not hasattr(on, name):
            return self.unknown(frame, node)
        args = self._items(frame, node.args)
        given: dict = {}
        for keyword in node.keywords:
            value = self.value(frame, keyword.value)
            if keyword.arg:
                given[keyword.arg] = value
            elif isinstance(value, dict):
                given |= value
            else:
                return _unknown_in([value]) or self.unknown(frame, node)
        if name in _CHANGES or name in ("copy", "items", "values", "keys"):
            if name in ("update", "extend") and args and isinstance(args[0], Unknown):
                self._forget(frame, node.func.value, args[0])  # type: ignore[attr-defined]
                return None
            made = self._really(frame, node, getattr(on, name), args, given)
            return list(made) if name in ("items", "values", "keys") else made
        if name == "get" and isinstance(on, dict) and isinstance(args[0], Unknown):
            return self._one_of(frame, node, [*on.values(), *args[1:]])
        if name == "get":
            return self._really(frame, node, on.get, args, given)
        return _unknown_in([*args, *given.values()]) or self._really(frame, node, getattr(on, name), args, given)

    def _app_function(self, frame: _Frame, node: ast.AST, function: Any, args: list, given: dict) -> Any:
        """What one of the app's functions returns, found by following it."""
        scope = function if isinstance(function, Scope) else self.scope_of(function)
        if not scope or _is_generator(scope.node) or frame.depth > DEEPEST:
            return self.unknown(frame, node)
        if hasattr(function, "__self__"):
            args = [function.__self__, *args]
        names = {name: _missing(scope, name) for name in scope.parameters}
        names |= dict(zip(scope.positional, args, strict=False)) | {k: v for k, v in given.items() if k in names}
        arguments = scope.node.args  # type: ignore[attr-defined]
        if arguments.vararg:
            names[arguments.vararg.arg] = tuple(args[len(scope.positional):])
        if arguments.kwarg:
            names[arguments.kwarg.arg] = {k: v for k, v in given.items() if k not in scope.parameters}
        if answer := self.answers.get((scope.module.rel, scope.name)):
            found = answer(names)
            return self._one_of(frame, node, found) if isinstance(found, OneOf) else found
        inner = _Frame(scope, frame.choices, names, frame.depth + 1, outer=frame if scope.outer is frame.scope else None)
        for name, value in names.items():
            if isinstance(value, _In):
                names[name] = self.value(inner, value)
        inner.wanted = self.names_needed(scope, scope.returns, None)
        try:
            self.run(inner, scope.node.body)  # type: ignore[attr-defined]
        except _Returned as returned:
            return returned.value
        return None

    def scope_of(self, function: Any) -> Scope | None:
        function = inspect.unwrap(getattr(function, "__func__", function)) if callable(function) else function
        if not isinstance(function, FunctionType) or not function.__module__.startswith("app"):
            return None
        dotted = function.__module__.removeprefix("app").removeprefix(".")
        # The first line of a function that has a decorator is the decorator's.
        lines = self.by_name.get((dotted, function.__name__), [])
        return next((s for s in lines if s.node.lineno >= function.__code__.co_firstlineno), None)  # type: ignore[attr-defined]


@dataclass(eq=False)
class _In(ast.AST):
    """An expression to work out in another function than the one being followed, such as a default."""

    scope: Scope
    node: ast.AST


def _missing(scope: Scope, name: str) -> Any:
    if name in scope.defaults:
        return _In(scope.outer or scope, scope.defaults[name])
    return Unknown(where=frozenset({Place(scope.module.rel, scope.node.lineno, scope.name)}))


def _loaded(target: ast.AST) -> ast.AST:
    return target
