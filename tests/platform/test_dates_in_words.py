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

"""Dates in messages read as people write them."""

from datetime import date, datetime
import re

import pytest

from app.values.dates import date_and_time, dates_in, in_words

from tests.support.paths import REPO


@pytest.mark.parametrize(("stored", "said"), [
    ("2027-01-12", "12 Jan 2027"),
    (date(2026, 12, 1), "1 Dec 2026"),
    ("Upon receipt", "Upon receipt"),
    ("", ""),
    (None, ""),
])
def test_a_stored_date_is_put_in_words(stored, said):
    assert in_words(stored) == said


def test_a_moment_has_the_day_and_a_12_hour_clock():
    assert date_and_time(datetime(2027, 1, 6, 18, 0)) == "6 Jan 2027, 6:00 PM"
    assert date_and_time(datetime(2027, 9, 30, 0, 5)) == "30 Sep 2027, 12:05 AM"


def test_only_whole_dates_within_text_are_rewritten():
    assert dates_in("From 2027-01-02 to 2027-03-19.") == "From 2 Jan 2027 to 19 Mar 2027."
    assert dates_in("Case A-2027-01-02 or 2027-02-30") == "Case A-2027-01-02 or 2027-02-30"
    assert dates_in(None) == ""


def test_no_screen_paper_or_email_formats_a_date_for_itself():
    """Dates go through ``dates.py``. Listed: files for other programs, forms a state prescribes, and reading typed dates."""
    allowed = {
        "values/dates.py", "modules/calendar/files.py", "modules/calendar/public_month.py", "modules/permits/reports/doli_ledger.py",
        "modules/permits/reports/operational.py", "modules/permits/reports/common.py", "modules/spots/periods.py",
        "modules/codification/parser/ocr_and_clean.py", "modules/agendas/agenda_pdf/chart_numbers.py",
        "modules/agendas/minutes.py", "modules/communications/forms/definitions.py",
        "modules/communications/pages/content.py", "backup/archive.py", "backup/offsite.py",
    }
    app = REPO / "api" / "app"
    own = re.compile(r"strftime\(|\{[^{}]+:%[BbdmYpI][^{}]*\}")
    found = {p.relative_to(app).as_posix() for p in app.rglob("*.py") if own.search(p.read_text(encoding="utf-8"))}
    assert found <= allowed
