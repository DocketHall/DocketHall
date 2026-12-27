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

"""Which requests a screen of the web app sends after it has asked with `confirmAction`, read from its code.

It follows the function that asks, or that calls one that only asks, and the functions of the same file which that calls
afterwards. It does not see a request whose address comes from another file.
"""

import re

_REQUEST = re.compile(r"\b(?:api|apiFetch|uploadFile)(?:<[^()]*?>)?\(")
_LITERAL = re.compile(r"'([^'\n]*)'|`([^`]*)`")


def _matching(text: str, start: int) -> int:
    """Where the bracket that opens at `start` closes."""
    depth = 0
    for at in range(start, len(text)):
        depth += (text[at] in "([{") - (text[at] in ")]}")
        if not depth:
            return at
    return len(text)


def _head(text: str, start: int) -> str | None:
    """What stands before the parameters of the function whose body opens at `start`, or None when it is another block."""
    before = text[:start].rstrip()
    is_arrow = before.endswith("=>")
    before = before.removesuffix("=>").rstrip()
    if closing := re.search(r"\)(?:\s*:\s*[^(){};=]*)?$", before):
        depth, at = 0, closing.start()
        while at >= 0 and (depth := depth + (before[at] == ")") - (before[at] == "(")):
            at -= 1
        before = before[:max(at, 0)]
    return before if is_arrow or re.search(r"\bfunction\b(?: \w+)?(?:<[^()]*>)?\s*$", before) else None


def _function_around(text: str, at: int) -> tuple[int, int, str]:
    """The body of the innermost function that holds this place, and its name or ""."""
    if re.search(r"=>\s*(?:await )?$", text[max(0, at - 30):at]):  # an arrow function that is only this call
        start, end = at, _matching(text, text.index("(", at)) + 1
        head = _head(text, text.rindex("=>", 0, at) + 2)
    else:
        start, depth, head = at, 0, None
        while start > 0 and head is None:
            start -= 1
            depth += (text[start] == "}") - (text[start] == "{")
            if depth < 0:
                depth, head = 0, _head(text, start)
        end = _matching(text, start) if head is not None else len(text)
    name = re.search(r"(?:\bfunction (\w+)(?:<[^()]*>)?|\bconst (\w+)[^=;]*=\s*(?:useCallback\()?(?:async)?)\s*$", head or "")
    return start, end, (name[1] or name[2]) if name else ""


def _definition(text: str, name: str) -> str:
    """What `name` stands for in this file: the text of a constant or the body of a function."""
    if found := re.search(rf"\bfunction {re.escape(name)}\b[^{{]*", text):
        return text[found.end():_matching(text, found.end())]
    if not (found := re.search(rf"\bconst {re.escape(name)}\b[^=\n]*=(?!=)\s*", text)):
        return ""
    at = found.end()
    while at < len(text) and text[at] != ";":
        at = _matching(text, at) + 1 if text[at] in "([{" else at + 1
    return text[found.end():at]


def _addresses(text: str, wanted: str, tries: int = 3) -> set[str]:
    """The addresses that an argument can stand for, each part that is known only later as `*`."""
    found = {single or template for single, template in _LITERAL.findall(wanted)}
    addresses = set()
    for literal in found:
        for name in re.findall(r"\$\{(\w+)\}", literal):
            if value := re.fullmatch(r"\s*'(/api[^']*)'\s*", _definition(text, name)):
                literal = literal.replace(f"${{{name}}}", value[1])
        if literal.startswith("/api/"):
            addresses.add(re.sub(r"\$\{[^}]*\}", "*", literal).split("?")[0])
    if not addresses and tries and (name := re.match(r"\s*(\w+)", wanted)):
        return _addresses(text, _definition(text, name[1]), tries - 1)
    return addresses


def _requests(text: str, body: str, seen: set[str]) -> set[tuple[str, str]]:
    found = set()
    for call in _REQUEST.finditer(body):
        arguments = body[call.end():_matching(body, call.end() - 1)]
        methods = set(re.findall(r"'(POST|PUT|PATCH|DELETE)'", arguments)) or ({"POST"} if call[0].startswith("uploadFile") else set())
        first = re.split(r",\s*\{", arguments)[0]
        found |= {(method, address) for method in methods for address in _addresses(text, first) or {"unknown"}}
    for name in set(re.findall(r"(?<![.\w])(\w+)\(", body)) - seen:
        seen.add(name)
        found |= _requests(text, _definition(text, name), seen)
    return found


def requests_after_a_question(text: str, asks: frozenset[str] = frozenset({"confirmAction"})) -> list[tuple[int, str, set[tuple[str, str]]]]:
    """For each call of one of `asks`: its line, the function it is in, and the method and address of what can follow it."""
    found = []
    for ask in re.finditer(rf"(?<!function )(?<![.\w])(?:{'|'.join(sorted(asks))})\(", text):
        _, end, name = _function_around(text, ask.start())
        after = text[_matching(text, ask.end() - 1):end]
        found.append((text.count("\n", 0, ask.start()) + 1, name, _requests(text, after, set())))
    return found


def questions_of(text: str) -> tuple[frozenset[str], frozenset[str]]:
    """The functions of a file that ask with `confirmAction` and leave the request to their caller: all, and the exported ones."""
    only_ask = {name for _, name, requests in requests_after_a_question(text) if name and not requests}
    return frozenset(only_ask), frozenset(name for name in only_ask if re.search(rf"\bexport (?:async )?(?:function|const) {name}\b", text))


def matches(address: str, route: str) -> bool:
    """Whether a request to `address` can reach the route with this path."""
    pattern = "".join(
        (".+" if ":path" in part else "[^/]+") if part.startswith("{") else re.escape(part) for part in re.split(r"(\{[^}]+\})", route)
    )
    return re.fullmatch(pattern, address) is not None
