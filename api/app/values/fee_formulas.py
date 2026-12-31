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

"""Prices that a city writes as a formula, such as "$150 + $100 per hour" or "$50 + 1.5% of value".

A formula adds, subtracts, multiplies and divides amounts, numbers and what the fee is measured by: a ``Measure``, such
as the hours of a rental. It also knows ``min(…)``, ``max(…)`` and ``round_up(…)``. ``read_formula`` reads it here, with
nothing passed to Python or the database to run, and refuses what it does not understand instead of guessing.

``Formula.text`` is the formula as people read it, and the text to store: reading that text again gives the same formula.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
import re

from .field_errors import field_error
from .money import MAX_ENTERED_CENTS, format_cents, format_dollars, is_free_word

FORMULA_LENGTH = 200


class FormulaError(ValueError):
    """What is wrong with a formula, in words for the person who typed it."""


@dataclass(frozen=True)
class Measure:
    """Something a fee can depend on, such as ``hours``."""

    name: str
    # As in "$25 per hour".
    one: str
    also: tuple[str, ...] = ()
    # A dollar amount, such as the value of a project.
    is_money: bool = False
    # Values to try a new formula with, smallest to largest.
    samples: tuple[int | Fraction, ...] = (1,)


@dataclass(frozen=True)
class _Number:
    value: Fraction
    digits: str
    kind: str = ""  # "$", "%", or "" as typed without either


@dataclass(frozen=True)
class _Name:
    measure: Measure


@dataclass(frozen=True)
class _Sum:
    sign: str  # + or -
    left: _Node
    right: _Node


@dataclass(frozen=True)
class _Product:
    sign: str  # × or /
    left: _Node
    right: _Node


@dataclass(frozen=True)
class _Per:
    """"$5 per hour", or "$5 per $1,000 of value" with a ``step``."""

    left: _Node
    step: _Number | None
    measure: Measure


@dataclass(frozen=True)
class _Call:
    name: str
    parts: tuple[_Node, ...]


_Node = _Number | _Name | _Sum | _Product | _Per | _Call

_CALLS = ("min", "max", "round_up")
_TOKEN_RE = re.compile(
    r"\s*(?:(?P<number>(?P<dollar>\$\s*)?(?P<digits>[0-9]{1,3}(?:,[0-9]{3})+(?![0-9])(?:\.[0-9]{1,4})?|[0-9]{1,12}(?:\.[0-9]{1,4})?|\.[0-9]{1,4})"
    r"(?![0-9.])\s*(?P<percent>%)?)|(?P<word>[A-Za-z_]+)|(?P<sign>[-+*×/(),]))"
)


# ------------------------------------------------------------------ reading


@dataclass(frozen=True)
class _Token:
    kind: str  # "number", "word", "sign" or "end"
    text: str
    number: _Number | None = None


_END = _Token("end", "")


def _tokens(typed: str) -> list[_Token]:
    found, at, typed = [], 0, typed.strip()
    while at < len(typed):
        match = _TOKEN_RE.match(typed, at)
        if not match:
            raise FormulaError(f"“{typed[at:].strip()[:20]}” cannot be read as part of a formula")
        at = match.end()
        if match["number"]:
            digits = match["digits"]
            kind = "$" if match["dollar"] else "%" if match["percent"] else ""
            if match["dollar"] and match["percent"]:
                raise FormulaError("Write either $ or %, not both")
            value = Fraction(digits.replace(",", "")) / (100 if kind == "%" else 1)
            found.append(_Token("number", match["number"].strip(), _Number(value, digits, kind)))
        elif match["word"]:
            found.append(_Token("word", match["word"].lower()))
        else:
            found.append(_Token("sign", match["sign"].replace("*", "×")))
    return found


class _Reader:
    """Reads the tokens from left to right."""

    def __init__(self, typed: str, measures: Sequence[Measure]) -> None:
        self._tokens = _tokens(typed)
        self._at = 0
        self._in_call = 0
        self._measures = measures
        self._by_word = {word: m for m in measures for word in (m.name, m.one, *m.also)}

    @property
    def _next(self) -> _Token:
        return self._tokens[self._at] if self._at < len(self._tokens) else _END

    def _take(self) -> _Token:
        token = self._next
        self._at += 1
        return token

    def _takes(self, *texts: str) -> str:
        """The next token when it is one of these, taken. Otherwise ""."""
        if self._next.kind in ("sign", "word") and self._next.text in texts:
            return self._take().text
        return ""

    def whole(self) -> _Node:
        node = self._sum()
        if self._next is not _END:
            text = self._next.text
            if self._next.kind == "word":
                self._measure(self._take())  # refuses a word that means nothing here
            raise FormulaError(f"Something is missing before “{text}”, such as + or ×")
        return node

    def _sum(self) -> _Node:
        node = self._product()
        while sign := self._takes("+", "-"):
            node = _Sum(sign, node, self._product())
        return node

    def _product(self) -> _Node:
        node = self._single()
        while sign := self._takes("×", "/", "of", "per"):
            if sign == "per" or (sign == "/" and self._next.kind == "word" and self._next.text not in _CALLS):
                node = self._per(node)
            else:
                node = _Product("/" if sign == "/" else "×", node, self._single())
        return node

    def _per(self, left: _Node) -> _Node:
        step = self._next.number
        if step:
            self._take()
            self._number(step)
            if not step.value or step.kind == "%":
                raise FormulaError("After “per”, write what is counted, such as “per hour” or “per 1000 of value”")
            self._takes("of")
        return _Per(left, step, self._measure(self._take()))

    def _measure(self, token: _Token) -> Measure:
        if token.kind == "word" and token.text in self._by_word:
            return self._by_word[token.text]
        if token.kind == "word" and token.text in _CALLS:
            raise FormulaError(f"Write {token.text} with brackets, such as {token.text}($50, $20)")
        names = ", ".join(m.name for m in self._measures)
        known = f"This formula can use: {names}" if names else "This fee is an amount, such as $75 or $50 + $25"
        raise FormulaError(f"“{token.text}” means nothing here. {known}" if token.text else f"The formula stops too early. {known}")

    def _number(self, number: _Number) -> _Number:
        # "min(1,000)" may be one number or two. An amount as this module writes it is clear.
        if self._in_call and "," in number.digits and not ("." in number.digits and number.kind == "$"):
            raise FormulaError(f"In brackets, write “{number.digits}” without the comma, or put a space after the comma between two numbers")
        return number

    def _single(self) -> _Node:
        token = self._take()
        if token.number:
            return self._number(token.number)
        if token.text == "(":
            node = self._sum()
            self._close()
            return node
        if token.kind == "word" and token.text in _CALLS and self._next.text == "(":
            return self._call(token.text)
        if token.kind == "sign":
            raise FormulaError(f"An amount is missing before “{token.text}”")
        return _Name(self._measure(token))

    def _close(self) -> None:
        if not self._takes(")"):
            raise FormulaError("A closing bracket “)” is missing")

    def _call(self, name: str) -> _Node:
        self._take()
        self._in_call += 1
        parts = [self._sum()]
        while self._takes(","):
            parts.append(self._sum())
        self._in_call -= 1
        self._close()
        if name == "round_up" and len(parts) != 1:
            raise FormulaError("round_up takes one number, such as round_up(hours / 2)")
        if name != "round_up" and len(parts) < 2:
            raise FormulaError(f"{name} compares two or more amounts, such as {name}($50, $20 per hour)")
        return _Call(name, tuple(parts))


# ------------------------------------------------------------------ amounts and numbers


def _parts(node: _Node) -> tuple[_Node, ...]:
    if isinstance(node, _Sum | _Product):
        return node.left, node.right
    if isinstance(node, _Per):
        return node.left, *((node.step,) if node.step else ()), _Name(node.measure)
    return node.parts if isinstance(node, _Call) else ()


def _measures_in(node: _Node) -> set[str]:
    own = {node.measure.name} if isinstance(node, _Name) else set()
    return own.union(*(_measures_in(part) for part in _parts(node)))


def _kind(node: _Node) -> str:
    """"$" for an amount, "#" for a number, and "" for digits that may be either."""
    if isinstance(node, _Number):
        return {"$": "$", "%": "#"}.get(node.kind, "")
    if isinstance(node, _Name):
        return "$" if node.measure.is_money else "#"
    if isinstance(node, _Per):
        return _kind(node.left)
    kinds = [_kind(part) for part in _parts(node)]
    if isinstance(node, _Product) and node.sign == "/" and kinds == ["$", "$"]:
        return "#"
    return "$" if "$" in kinds else "#" if "#" in kinds else ""


def _as_amount(node: _Node) -> _Node:
    """The same with its dollar signs filled in. Refuses what is no amount of money, such as hours alone."""
    match node:
        case _Number(kind="" | "$"):
            return replace(node, kind="$")
        case _Name() if node.measure.is_money:
            return node
        case _Sum():
            return replace(node, left=_as_amount(node.left), right=_as_amount(node.right))
        case _Call():
            return replace(node, parts=tuple(_as_amount(part) for part in node.parts))
        case _Per():
            return replace(node, left=_as_amount(node.left), step=_as_step(node))
        case _Product(sign="/"):
            return replace(node, left=_as_amount(node.left), right=_as_number(node.right))
        case _Product():
            return _as_multiplied(node)
    raise _no_amount(node)


def _as_multiplied(node: _Product) -> _Node:
    """An amount times a number, whichever comes first."""
    if _kind(node.left) != "#" and _counts(node.right):
        return replace(node, left=_as_amount(node.left), right=_as_number(node.right))
    if _kind(node.right) != "#" and _counts(node.left):
        return replace(node, left=_as_number(node.left), right=_as_amount(node.right))
    if "#" not in (_kind(node.left), _kind(node.right)):
        raise FormulaError("Two amounts cannot be multiplied. Multiply an amount by a number, such as $10 × 2")
    raise _no_amount(node)


def _no_amount(node: _Node) -> FormulaError:
    shown = _text(node)
    return FormulaError(f"“{shown}” is not an amount of money. Multiply it by one, such as $10 × {shown}")


def _counts(node: _Node) -> bool:
    """Whether this can be a number that multiplies an amount."""
    try:
        _as_number(node)
    except FormulaError:
        return False
    return True


def _as_step(node: _Per) -> _Number | None:
    if not node.step:
        return None
    if node.step.kind == "$" and not node.measure.is_money:
        raise FormulaError(f"“{node.measure.name}” is not an amount of money, so write “per {node.step.digits} {node.measure.name}” without the $")
    return replace(node.step, kind="$" if node.measure.is_money else "")


def _as_number(node: _Node) -> _Node:
    match node:
        case _Number(kind="" | "%"):
            return node
        case _Name() if not node.measure.is_money:
            return node
        case _Sum() | _Product(sign="×"):
            return replace(node, left=_as_number(node.left), right=_as_number(node.right))
        case _Product():
            read = _as_amount if _kind(node.left) == "$" else _as_number  # "value / 1000" counts thousands
            return replace(node, left=read(node.left), right=read(node.right))
        case _Call():
            return replace(node, parts=tuple(_as_number(part) for part in node.parts))
    raise FormulaError(f"“{_text(node)}” is an amount of money where a number is needed")


def _check_divisors(node: _Node) -> None:
    """A formula divides only by fixed numbers, so that no booking can divide by zero."""
    if isinstance(node, _Product) and node.sign == "/":
        if _measures_in(node.right):
            raise FormulaError(f"Divide by a number, such as 2, and not by “{_text(node.right)}”")
        if not _value(node.right, {}):
            raise FormulaError("Nothing can be divided by zero")
    for part in _parts(node):
        _check_divisors(part)


# ------------------------------------------------------------------ writing


def _number_text(number: _Number) -> str:
    digits = number.digits.replace(",", "")
    if number.kind != "$":
        return f"{digits}{number.kind}"
    # Part of a cent is kept as typed: "$0.005 per gallon".
    return format_dollars(Decimal(digits)) if (number.value * 100).denominator == 1 else f"${digits}"


def _in_brackets(node: _Node, *kinds: type) -> str:
    return f"({_text(node)})" if isinstance(node, kinds) else _text(node)


def _text(node: _Node) -> str:
    match node:
        case _Number():
            return _number_text(node)
        case _Name():
            return node.measure.name
        case _Call():
            return f"{node.name}({', '.join(_text(part) for part in node.parts)})"
        case _Per():
            left = _in_brackets(node.left, _Sum)
            return f"{left} per {_number_text(node.step)} of {node.measure.name}" if node.step else f"{left} per {node.measure.one}"
        case _Sum():
            return f"{_text(node.left)} {node.sign} {_in_brackets(node.right, _Sum)}"
        case _Product():
            sign = "of" if isinstance(node.left, _Number) and node.left.kind == "%" and node.sign == "×" else node.sign
            return f"{_in_brackets(node.left, _Sum)} {sign} {_in_brackets(node.right, _Sum, _Product, _Per)}"


# ------------------------------------------------------------------ working it out


def _value(node: _Node, values: Mapping[str, Fraction]) -> Fraction:
    match node:
        case _Number():
            return node.value
        case _Name():
            return values[node.measure.name]
        case _Per():
            return _value(node.left, values) * values[node.measure.name] / (node.step.value if node.step else 1)
    found = [_value(part, values) for part in _parts(node)]
    if isinstance(node, _Call):
        return Fraction(-(-found[0] // 1)) if node.name == "round_up" else (min if node.name == "min" else max)(found)
    left, right = found
    if isinstance(node, _Sum):
        return left + right if node.sign == "+" else left - right
    return left * right if node.sign == "×" else left / right


@dataclass(frozen=True)
class Formula:
    """A fee as the city wrote it."""

    text: str
    _node: _Node

    def uses(self, measure: Measure) -> bool:
        return measure.name in _measures_in(self._node)

    @property
    def is_one_amount(self) -> bool:
        return isinstance(self._node, _Number)

    def each(self, measure: Measure) -> Formula:
        """This amount for each of them: "$25" as "$25.00 per hour"."""
        return _checked(_Per(self._node, None, measure))

    def cents(self, **values: int | Fraction) -> int:
        """What it comes to, with half a cent rounded up. Raises FormulaError below zero and above the largest charge."""
        exact = _value(self._node, {name: Fraction(value) for name, value in values.items()}) * 100
        if exact < 0:
            raise FormulaError("This formula comes to less than nothing")
        cents = int((exact * 2 + 1) // 2)
        if cents > MAX_ENTERED_CENTS:
            raise FormulaError(f"This formula comes to more than {format_cents(MAX_ENTERED_CENTS)}, the most that can be charged at once")
        return cents


def _checked(node: _Node) -> Formula:
    node = _as_amount(node)
    _check_divisors(node)
    return Formula(_text(node), node)


def _try_out(formula: Formula, measures: Sequence[Measure]) -> None:
    """Refuse a formula that would pay people, or ask for more than can be charged, at any of the sample values."""
    used = [m for m in measures if formula.uses(m)]
    for n in range(max((len(m.samples) for m in used), default=1)):
        values = {m.name: Fraction(m.samples[min(n, len(m.samples) - 1)]) for m in used}
        if _value(formula._node, values) < 0:
            at = " and ".join(f"{name} is {float(value):g}" for name, value in values.items())
            raise FormulaError(f"This comes to less than nothing{f' when {at}' if at else ''}. Put max($0, …) around it if that should be free")
        formula.cents(**values)


def read_formula(typed: str, measures: Sequence[Measure] = ()) -> Formula:
    """The formula in a text. "Free" is $0. Raises FormulaError, which says what is wrong."""
    clean = typed.strip()
    if len(clean) > FORMULA_LENGTH:
        raise FormulaError(f"A formula can have at most {FORMULA_LENGTH} characters")
    formula = _checked(_Number(Fraction(0), "0") if is_free_word(clean) else _Reader(clean, measures).whole())
    _try_out(formula, measures)
    return formula


def require_formula(typed: str, field: str, measures: Sequence[Measure] = ()) -> Formula:
    """`read_formula` for a route: the error names the field for the form."""
    try:
        return read_formula(typed, measures)
    except FormulaError as exc:
        raise field_error(str(exc), field) from None
