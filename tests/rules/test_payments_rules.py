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
"""Source rules for billing that no request could show."""

from tests.support.paths import REPO


def test_spreadsheets_are_written_only_with_the_writer_that_disarms_formulas():
    app = REPO / "api" / "app"
    raw = [str(p.relative_to(app)) for p in app.rglob("*.py") if "csv.writer(" in p.read_text(encoding="utf-8")]
    assert raw == ["csv_utils.py"]
