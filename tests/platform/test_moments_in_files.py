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

"""A file for a spreadsheet gives moments by the clocks in the city, as the screens do."""

import csv
import io
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.answers.csv_utils import csv_moment, safe_csv_writer
from tests.support.payments import make_permit, ok, sql

_LATE = datetime(2026, 12, 25, 1, 30, tzinfo=UTC)


def test_a_moment_in_the_evening_stays_on_its_day_in_the_city():
    assert csv_moment(_LATE, ZoneInfo("America/Chicago")) == "2026-12-24 7:30 PM"
    assert csv_moment(None, ZoneInfo("UTC")) == ""


def test_a_moment_that_nobody_put_in_city_time_is_refused():
    with pytest.raises(TypeError):
        safe_csv_writer(io.StringIO()).writerow(["PRM-1", _LATE])


def test_the_permits_file_uses_the_clocks_in_the_city(admin_client, applicant_client):
    ok(admin_client.put("/api/branding", json={"city_timezone": "America/Chicago"}))
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET issued_at = NULL WHERE id = %s", permit["id"])
    sql("UPDATE permit_activity_log SET created_at = %s WHERE permit_id = %s", _LATE, permit["id"])
    [line] = csv.DictReader(io.StringIO(admin_client.get("/api/permits/export.csv").text))
    assert (line["Submitted At"], line["Issued At"], line["Payment Status"]) == ("2026-12-24 7:30 PM", "", "Unpaid")
