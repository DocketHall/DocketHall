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

"""Days and moments reach people through `app/dates.py`, and spreadsheets through `csv_moment`."""

import ast

from tests.support.paths import REPO

_APP = REPO / "api" / "app"
# What a person reads. A date in these is written with long_date() or in_words().
_READ = {"title", "subtitle", "description", "detail", "summary", "label", "folder", "because"}


def _has_iso(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Attribute) and n.attr == "isoformat" for n in ast.walk(node))


def _iso_in_text(source: str) -> list[int]:
    """Lines that put an ISO date in a sentence, or under a name that people read."""
    found = []
    for node in ast.walk(ast.parse(source)):
        written = "".join(str(part.value) for part in getattr(node, "values", []) if isinstance(part, ast.Constant))
        # Text without a space is a key or an address, not a sentence.
        if isinstance(node, ast.JoinedStr) and " " in written and any(
                isinstance(part, ast.FormattedValue) and _has_iso(part.value) for part in node.values):
            found.append(node.lineno)
        if isinstance(node, ast.Dict):
            found += [value.lineno for key, value in zip(node.keys, node.values, strict=True)
                      if isinstance(key, ast.Constant) and key.value in _READ and _has_iso(value)]
    return found


def _moments_in_rows(source: str) -> list[int]:
    """Lines that write the time of day in a file by the clock of the server."""
    if "safe_csv_writer" not in source:
        return []
    return [n.lineno for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call)
            and getattr(n.func, "attr", "") in ("writerow", "writerows")
            and any(isinstance(x, ast.Constant) and str(x.value).endswith(("created_at", "updated_at", "issued_at", "paid_at")) for a in n.args for x in ast.walk(a))
            and _has_iso(n) and not any(getattr(x, "id", "") == "csv_moment" for x in ast.walk(n))]


def test_the_checks_see_what_they_look_for():
    assert _iso_in_text('f"Hall ({day.isoformat()})"') == [1] and _iso_in_text('{"subtitle": day.isoformat()}') == [1]
    assert not _iso_in_text('{"created_at": day.isoformat()}') and not _iso_in_text('f"{day.isoformat()}"')
    assert _moments_in_rows('safe_csv_writer(b).writerow([r["created_at"].isoformat()])') == [1]


def test_no_iso_date_reaches_a_person():
    found = [f"{path.relative_to(_APP)}:{line}" for path in sorted(_APP.rglob("*.py"))
             for look in (_iso_in_text, _moments_in_rows) for line in look(path.read_text(encoding="utf-8"))]
    assert not found, "Use long_date(), in_words() or csv_moment()"
