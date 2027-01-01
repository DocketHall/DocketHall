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

"""Deadlines follow the city's calendar, not the server's."""

from __future__ import annotations

import datetime as dt
import json

from tests.support.payments import make_permit, ok, sql


def test_a_deadline_is_still_today_at_11pm_in_the_city(admin_client, applicant_client, monkeypatch):
    from app.values import civic_time
    from app.modules.permits import loading
    from app.modules.permits.compliance import rows as compliance_rows

    deadline = dt.date(2026, 12, 21)
    late_evening = dt.datetime(2026, 12, 22, 5, 0, tzinfo=dt.UTC)  # 11 p.m. on the 21st in Chicago

    class CityClock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return late_evening.astimezone(tz)

    class ServerDate(dt.date):
        @classmethod
        def today(cls):
            return late_evening.date()  # a UTC server is already on the 22nd

    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING RETURNING id")
    sql("UPDATE site_settings SET city_timezone = 'America/Chicago' WHERE id = 1 RETURNING id")
    permit = make_permit(admin_client, applicant_client)
    complete = (deadline - dt.timedelta(days=60)).isoformat()  # the 60-day decision clock ends on the deadline
    sql("UPDATE permits SET planning_data = %s::jsonb WHERE id = %s RETURNING id",
        json.dumps({"complete_date": complete, "decision_days": 60}), permit["id"])
    program = ok(admin_client.post("/api/permits/compliance-programs", json={
        "program_type": "Rental Housing", "property_address": "1 Deadline Way",
        "next_inspection_date": deadline.isoformat()}), 201)

    monkeypatch.setattr(civic_time, "datetime", CityClock)
    for module in (loading, compliance_rows):
        monkeypatch.setattr(module, "date", ServerDate)

    clock = ok(admin_client.get(f"/api/permits/{permit['id']}"))["statutory_clock"]
    assert (clock["deadline_date"], clock["days_remaining"], clock["urgency"]) == (deadline.isoformat(), 0, "warning")

    programs = ok(admin_client.get("/api/permits/compliance-programs"))
    mine = next(p for p in programs if p["id"] == program["id"])
    assert (mine["days_until_due"], mine["due_status"]) == (0, "due_soon")
