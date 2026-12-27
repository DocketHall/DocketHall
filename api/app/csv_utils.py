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

"""CSV files: how one is offered for download, and cells that a spreadsheet would run as a formula made harmless."""
import csv
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from fastapi import Response

from .audit import record_audit

_NEG_NUM_RE = re.compile(r"-\d+(?:\.\d+)?")


def csv_safe(val: Any) -> Any:
    """Prefix an apostrophe to string cells starting with formula triggers (=, +, -, @, tab, CR, LF)."""
    if not isinstance(val, str):
        return val
    if not val:
        return val
    stripped = val.lstrip()
    if val[0] in ("=", "+", "-", "@") or val[0].isspace() or (stripped and stripped[0] in ("=", "+", "-", "@")):
        if val[0] == "-" and _NEG_NUM_RE.fullmatch(val):
            return val
        return "'" + val
    return val


class _SafeCsvWriter:
    def __init__(self, buf: Any) -> None:
        self._w = csv.writer(buf)

    def writerow(self, row: Iterable[Any]) -> Any:
        return self._w.writerow([csv_safe(c) for c in row])

    def writerows(self, rows: Iterable[Iterable[Any]]) -> None:
        for row in rows:
            self.writerow(row)


def safe_csv_writer(buf: Any) -> _SafeCsvWriter:
    """Return a csv.writer wrapper that neutralizes spreadsheet formula cells."""
    return _SafeCsvWriter(buf)


# One download holds no more, so that it cannot use up the server's memory. Ask the database for one more than this.
MOST_ROWS = 10_000
CUT_SHORT = f"This file is not complete: it stops at {MOST_ROWS:,} rows. Choose fewer records and export again to see the rest."


def rows_that_fit[T](rows: list[T]) -> tuple[list[T], bool]:
    """What one file holds, and whether anything is left out."""
    return rows[:MOST_ROWS], len(rows) > MOST_ROWS


@dataclass(frozen=True)
class Downloaded:
    """The line in the audit log about a file with people's details in it."""

    username: str
    action: str
    target_type: str
    target_id: str
    summary: str


def log_download(log: Downloaded) -> None:
    record_audit(log.username, log.action, log.target_type, log.target_id, log.summary)


def csv_download(filename: str, lines: Iterable[Iterable[Any]], *, log: Downloaded | None, cut_short: bool = False) -> Response:
    """The lines as a file to download, headings included.

    ``log`` is None only for a file that says nothing about a person. A file that is cut short says so in its last
    line, and in a header that the web app shows (core/CsvLink.tsx).
    """
    buf = io.StringIO()
    writer = safe_csv_writer(buf)
    writer.writerows(lines)
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
    if cut_short:
        writer.writerow([CUT_SHORT])
        headers["X-File-Note"] = CUT_SHORT
    if log:
        log_download(log)
    # Excel reads accents only after this mark.
    return Response(("\ufeff" + buf.getvalue()).encode("utf-8"), media_type="text/csv; charset=utf-8", headers=headers)
