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

"""Turning parts of the site on and off is for administrators, and each change is in the audit log."""
"""What a Notice of Violation says about when the violation happened and when the notice was issued."""

import io
from datetime import datetime, timedelta

import pytest
from pypdf import PdfReader

from tests.support.payments import ok, sql


@pytest.fixture()
def case(admin_client):
    """The address of a new complaint, in a city five or six hours behind UTC."""
    ok(admin_client.put("/api/branding", json={"city_timezone": "America/Chicago"}))
    made = ok(admin_client.post("/api/complaints", json={"subject_property_address": "12 Elm St", "conduct_description": "Debris"}))
    return f"/api/complaints/{made['id']}"


def issue(client, case, happened):
    from app.civic_time import city_today

    return client.post(f"{case}/nov", json={
        "issuing_official": "Code Officer", "required_action": "Remove debris", "violation_datetime": happened,
        "compliance_deadline": (city_today() + timedelta(days=14)).isoformat()})


def printed(client, case) -> str:
    res = client.get(f"{case}/nov-pdf")
    assert res.status_code == 200, res.text
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(res.content)).pages).split())


@pytest.mark.parametrize(("happened", "shown"), [("2026-01-05T14:30", "2026-01-05 at 14:30"), ("2026-01-05", "2026-01-05")])
def test_the_notice_says_when_the_violation_happened(admin_client, case, happened, shown):
    assert ok(issue(admin_client, case, happened))["nov_violation_datetime"] == happened
    assert f"Date of Violation {shown}" in printed(admin_client, case)


@pytest.mark.parametrize("happened", ["", "yesterday", "01/05/2026", "2026-02-30", "2026-01-05T25:00", "2026-01-05T14:30Z"])
def test_a_notice_needs_a_real_date(admin_client, case, happened):
    assert issue(admin_client, case, happened).status_code == 400
    assert ok(admin_client.get(case))["nov_issued_at"] in (None, "")


def test_the_violation_cannot_be_later_than_now_in_the_city(admin_client, case):
    from app.civic_time import city_now

    now = city_now().replace(tzinfo=None)
    for ahead in (timedelta(minutes=2), timedelta(days=1)):
        assert issue(admin_client, case, (now + ahead).isoformat(timespec="minutes")).status_code == 400
    ok(issue(admin_client, case, now.isoformat(timespec="minutes")))


def test_a_notice_printed_again_keeps_the_day_it_was_issued(admin_client, case):
    """The time to ask for a hearing runs from that day."""
    assert "Date Issued: Not issued" in printed(admin_client, case)
    ok(issue(admin_client, case, "2026-01-05"))
    # An evening in the city, which is already the next day in UTC.
    sql("UPDATE complaints SET nov_issued_at = %s", datetime.fromisoformat("2026-02-11T03:00:00+00:00"))
    assert "Date Issued: 2026-02-10" in printed(admin_client, case)
