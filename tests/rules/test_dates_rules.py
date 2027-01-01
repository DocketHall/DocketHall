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

"""Days and moments reach people through `app/values/dates.py`, and spreadsheets through `csv_moment`."""

import ast
import re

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


_WEB = REPO / "web" / "src"
# 14:30, 08:00: how people do not read a time. A length such as 1:02:30 is not one.
_24_HOURS = r"(?<![\d:T-])(?:0\d|1[3-9]|2[0-3]):[0-5]\d(?![\d:])"


def _saved_time_in_text(source: str) -> list[int]:
    """Lines that put a saved time, such as `r["start_time"]`, in a sentence as it is."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.JoinedStr) or " " not in "".join(str(p.value) for p in node.values if isinstance(p, ast.Constant)):
            continue
        for part in node.values:
            value = getattr(part, "value", None)
            name = getattr(value, "attr", "") or getattr(getattr(value, "slice", None), "value", "")
            if isinstance(part, ast.FormattedValue) and str(name).endswith("_time"):
                found.append(node.lineno)
    return found


def _written_with_24_hours(source: str) -> bool:
    """A page that has its own way to write a time, shows a saved one as it is, or names one in its words."""
    code = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", source, flags=re.S)
    own = r"hourCycle|hour12|timeStyle|toLocaleTimeString|getHours\("
    as_saved = r">\s*\{[\w.?!]*_time\}|\$\{[\w.?!]*_time\}"
    in_words = rf"""placeholder="[^"]*{_24_HOURS}|>[^<>{{}}\n]*{_24_HOURS}[^<>{{}}\n]*<"""
    return bool(re.search(f"{own}|{as_saved}|{in_words}", code))


def test_the_checks_see_a_time_with_24_hours():
    assert _saved_time_in_text('f"From {r[\'start_time\']} on"') == [1] and _saved_time_in_text('f"At {a.meeting_time} on"') == [1]
    assert not _saved_time_in_text('f"From {clock_in_words(r[\'start_time\'])} on"') and not _saved_time_in_text('f"{r[\'start_time\']}"')
    for page in ("<td>{ev.start_time}</td>", "`At ${ev.start_time}`", 'placeholder="until 08:00"', "<p>Open at 14:30.</p>", "at.getHours()"):
        assert _written_with_24_hours(page), page
    for page in ("<td>{formatTime(ev.start_time)}</td>", "<p>Open at 2:30 PM.</p>", "useState('09:00')", 'placeholder="e.g. 12:30"'):
        assert not _written_with_24_hours(page), page


def test_a_time_reads_as_2_30_pm_everywhere():
    server = {str(path.relative_to(_APP)): path.read_text(encoding="utf-8") for path in sorted(_APP.rglob("*.py"))}
    # The value of a date and time box.
    assert {name for name, text in server.items() if "%H:%M" in text or "%I:%M" in text} == {"values/dates.py", "modules/spots/periods.py"}, "Use time_of_day()"
    assert [f"{name}:{line}" for name, text in server.items() for line in _saved_time_in_text(text)] == [], "Use clock_in_words()"
    pages = {str(p.relative_to(_WEB)): p.read_text(encoding="utf-8") for p in sorted(_WEB.rglob("*.ts*")) if "__tests__" not in p.parts}
    assert {name for name, text in pages.items() if _written_with_24_hours(text)} == {"core/cityTime.ts"}, "Use formatTime() or viewerTime()"
    guides = [p for p in _APP.rglob("help_docs/*.md") if re.search(_24_HOURS, p.read_text(encoding="utf-8"))]
    assert guides == [], "Write 2:30 PM"
