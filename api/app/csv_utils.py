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

"""CSV export helpers with spreadsheet formula-injection neutralization."""
import csv
import re
from typing import Any
from collections.abc import Iterable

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
