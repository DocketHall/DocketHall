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

"""Notices app code that reads a row of several columns by position, where a new column would shift the values."""

import sys

from tests.support.paths import REPO

APP = str(REPO / "api" / "app")
by_position: list[str] = []


def watch_row_reads() -> None:
    from app.db.rows import Row

    read = Row.__getitem__

    def watched(self, key):
        if isinstance(key, int) and len(self) > 1:
            code = sys._getframe(1)
            if code.f_code.co_filename.startswith(APP):
                where = f"{code.f_code.co_filename.removeprefix(APP)}:{code.f_lineno}"
                by_position.append(f"{where} reads [{key}] of a row with {', '.join(self.keys())}")
        return read(self, key)

    Row.__getitem__ = watched
