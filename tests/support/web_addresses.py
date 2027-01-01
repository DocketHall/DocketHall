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

"""Finds the API addresses written in the web app, and checks them against the API's routes."""

from __future__ import annotations

import re
from pathlib import Path

# `const BASE = '/api/...'`, whose uses are written `${BASE}/...`.
_CONSTANT = re.compile(r"""^(?:export )?const (\w+) = (['"])(/api/[^'"]*)\2;""", re.MULTILINE)
# What to ask for again is named by how its addresses begin: `refresh('/api/blog', '/api/notices')`, or `area: '/api/blog'`
# for a hook that refreshes it.
_REFRESH = re.compile(r"""\b(?:refresh\(|area: )((?:\s*['"]/api/[^'"]*['"],?)+)\s*\)?""")
_START = re.compile(r"""(['"`])(?=/api/)""")


def _read_literal(text: str, pos: int, quote: str) -> str:
    """The path starting at ``pos``, without its query, with each ``${...}`` written as ``{}``."""
    out = []
    while pos < len(text) and text[pos] not in (quote, "?", "#", "\n", " "):
        if quote == "`" and text.startswith("${", pos):
            depth, pos = 1, pos + 2
            while pos < len(text) and depth:
                depth += {"{": 1, "}": -1}.get(text[pos], 0)
                pos += 1
            out.append("{}")
        else:
            out.append(text[pos])
            pos += 1
    return "".join(out)


def addresses_in(source: str) -> list[str]:
    """Every API address written in one JavaScript file."""
    source = _REFRESH.sub("", re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL))
    constants = {name: value for name, _, value in _CONSTANT.findall(source)}
    text = _CONSTANT.sub("", source)
    for name, value in constants.items():
        text = text.replace("`${" + name + "}", "`" + value)
    found = [_read_literal(text, m.end(), m.group(1)) for m in _START.finditer(text)]
    return [a for a in found if not a.endswith("...")]  # example text, such as a placeholder


def refreshed_in(source: str) -> list[str]:
    """How the addresses begin that a file asks for again."""
    return [start for given in _REFRESH.findall(source) for start in re.findall(r"/api/[^'\"]*", given)]


def web_addresses(src: Path, read=addresses_in) -> dict[str, list[str]]:
    """Address -> the files under ``src`` that call it. Tests are left out."""
    found: dict[str, list[str]] = {}
    for path in sorted(src.rglob("*.[jt]s*")):
        rel = path.relative_to(src)
        if rel.parts[0] == "test" or "__tests__" in rel.parts or ".test." in path.name:
            continue
        for address in read(path.read_text(encoding="utf-8")):
            found.setdefault(address, []).append(rel.as_posix())
    return found


def _segment_matches(web: str, route: str) -> bool:
    if route.startswith("{") or web == "{}":
        return True
    # A value glued to the end of a name is a query string or suffix, such as `receipt.pdf${proof}`.
    pattern = ".*".join(re.escape(part) for part in web.split("{}"))
    return re.fullmatch(pattern, route) is not None


def is_served(address: str, routes: list[str]) -> bool:
    """Whether some route answers ``address``. Methods are not compared."""
    web = address.rstrip("/").split("/")
    for route in routes:
        parts = route.rstrip("/").split("/")
        if len(parts) == len(web) and all(map(_segment_matches, web, parts)):
            return True
    return False
