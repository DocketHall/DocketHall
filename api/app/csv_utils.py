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

"""CSV files: how one is offered for download, with cells that a spreadsheet would run as a formula made harmless, and
how one that somebody uploads is read."""
import csv
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Response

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


def csv_moment(moment: datetime | None, zone: ZoneInfo) -> str:
    """When something happened, by the clocks in the city, as a spreadsheet reads and sorts it: "2026-12-24 19:30"."""
    return moment.astimezone(zone).replace(tzinfo=None).isoformat(" ", "minutes") if moment else ""


class _SafeCsvWriter:
    def __init__(self, buf: Any) -> None:
        self._w = csv.writer(buf)

    def writerow(self, row: Iterable[Any]) -> Any:
        cells = list(row)
        if any(isinstance(cell, datetime) for cell in cells):
            raise TypeError("Write a moment with csv_moment(), or the file shows it by the clock of the server")
        return self._w.writerow([csv_safe(cell) for cell in cells])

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


MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_ROWS = 5000


def _decoded(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")  # what older versions of Excel save


def read_csv_upload(raw: bytes) -> list[dict[str, str]]:
    """The rows of an uploaded file, trimmed, by their headings in small letters. The first is row 2 of the file.

    Read ``MAX_UPLOAD_BYTES + 1`` bytes of the upload, so that a longer one is noticed without all of it in memory.
    What a cell means, such as an amount or a date, is for the caller to decide.
    """
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"CSV file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
    reader = csv.DictReader(io.StringIO(_decoded(raw), newline=""))
    rows: list[dict[str, str]] = []
    try:
        if not reader.fieldnames:
            raise HTTPException(status_code=400, detail="CSV header row is missing")
        for row in reader:
            if len(rows) >= MAX_UPLOAD_ROWS:
                raise HTTPException(status_code=400, detail=f"CSV import exceeds maximum of {MAX_UPLOAD_ROWS} rows")
            # DictReader puts the cells beyond the headings in a list under None. Values may have shifted, so do not guess.
            if any(cell.strip() for cell in row.pop(None, [])):
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {len(rows) + 2} has more columns than the header. Put quotes around values that contain a comma.",
                )
            rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in row.items()})
    except csv.Error as exc:
        raise HTTPException(status_code=400, detail=f"Row {len(rows) + 2} cannot be read as CSV: {exc}") from None
    return rows
