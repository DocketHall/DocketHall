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


def _app_files(folder: str = ""):
    root = REPO / "api" / "app"
    return ((str(p.relative_to(root)), p.read_text(encoding="utf-8")) for p in (root / folder).rglob("*.py"))


def test_what_a_permit_owes_is_worked_out_in_one_place():
    copies = [name for name, text in _app_files() if "asked_for(" in text and name.startswith("modules/permits/")]
    assert copies == ["modules/permits/fees.py"], "Use permit_fee_totals()"


def test_the_reconciliation_report_only_adds_up():
    """What counts as billed or outstanding is decided by whoever keeps the record, bill by bill and permit by permit."""
    text = dict(_app_files("payments"))["payments/reconciliation.py"]
    assert "rolled_over" not in text and "parse_fee_cents" not in text and "max(0" not in text
