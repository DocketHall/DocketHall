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

"""Calendar and waitlist."""

from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from tests.support.paths import REPO


def _program(client, **over):
    body = {"title": "Pottery", "start_date": "2030-05-01", "capacity": 1, "fee_amount": "$10.00", "is_public": True, "status": "open"}
    body.update(over)
    res = client.post("/api/calendar/programs", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]

def _register(client, program_id, name):
    res = client.post(
        f"/api/calendar/programs/{program_id}/register",
        json={"participant_name": name, "participant_age": "9", "guardian_name": "Parent", "contact_email": "parent@example.com"},
    )
    assert res.status_code == 201, res.text
    return res.json()

def _statuses(client, program_id):
    rows = client.get(f"/api/calendar/programs/{program_id}/registrations").json()
    rows = rows["registrations"] if isinstance(rows, dict) else rows
    return {r["participant_name"]: r["status"] for r in rows}

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


def test_raising_capacity_confirms_the_waitlist_in_order(admin_client, anon_client):
    pid = _program(admin_client)
    for name in ("First", "Second", "Third", "Fourth"):
        _register(anon_client, pid, name)

    res = admin_client.patch(f"/api/calendar/programs/{pid}", json={"capacity": 3})
    assert res.status_code == 200, res.text
    assert len(res.json()["promoted_registration_numbers"]) == 2
    assert _statuses(admin_client, pid) == {
        "First": "confirmed", "Second": "confirmed", "Third": "confirmed", "Fourth": "waitlisted",
    }

    res = admin_client.patch(f"/api/calendar/programs/{pid}", json={"capacity": 0})
    assert res.status_code == 200, res.text
    assert _statuses(admin_client, pid)["Fourth"] == "confirmed"


def test_newcomers_cannot_pass_an_existing_waitlist(admin_client, anon_client):
    pid = _program(admin_client)
    _register(anon_client, pid, "First")
    assert _register(anon_client, pid, "Second")["status"] == "waitlisted"

    # An open spot with people still waiting (for example after older data was imported).
    from app.db import pool
    from app.tenancy import tenant_context

    with tenant_context("default", "public"), pool.connection() as conn:
        conn.execute("UPDATE recreation_programs SET capacity = 2 WHERE id = %s", (pid,))
    shown = next(p for p in anon_client.get("/api/calendar/programs/public").json() if p["id"] == pid)
    assert shown["is_full"] is True
    assert shown["spots_remaining"] == 0
    assert _register(anon_client, pid, "Third")["status"] == "waitlisted"


def test_registration_deadline_uses_the_city_date(admin_client, anon_client):
    pid = _program(admin_client, capacity=0, registration_deadline="2030-01-10")
    with patch("app.modules.reservations.program_registration.city_today", return_value=date(2030, 1, 10)):
        _register(anon_client, pid, "On time")
    with patch("app.modules.reservations.program_registration.city_today", return_value=date(2030, 1, 11)):
        late = anon_client.post(
            f"/api/calendar/programs/{pid}/register",
            json={"participant_name": "Late", "guardian_name": "Parent", "contact_email": "parent@example.com"},
        )
    assert late.status_code == 400


@pytest.mark.parametrize("cleared", [None, ""])
def test_program_dates_change_only_when_sent(admin_client, cleared):
    pid = _program(admin_client, end_date="2030-06-01", registration_deadline="2030-04-20")
    kept = admin_client.patch(f"/api/calendar/programs/{pid}", json={"title": "Pottery II"}).json()
    assert (kept["end_date"], kept["registration_deadline"]) == ("2030-06-01", "2030-04-20")
    out = admin_client.patch(
        f"/api/calendar/programs/{pid}", json={"end_date": cleared, "registration_deadline": cleared}
    ).json()
    assert not out["end_date"]
    assert not out["registration_deadline"]


@pytest.mark.parametrize(
    ("start", "end", "want_start", "want_end"),
    [
        ("10:30 PM", "", "DTSTART:20300116T043000Z", "DTEND:20300116T053000Z"),
        ("7 pm", "9:15 pm", "DTSTART:20300116T010000Z", "DTEND:20300116T031500Z"),
        ("19:00", "20:00", "DTSTART:20300116T010000Z", "DTEND:20300116T020000Z"),
        ("10:00 PM", "1:00 AM", "DTSTART:20300116T040000Z", "DTEND:20300116T070000Z"),
        ("", "", "DTSTART;VALUE=DATE:20300115", "DTEND;VALUE=DATE:20300116"),
    ],
)
def test_calendar_download_has_the_event_times(admin_client, anon_client, start, end, want_start, want_end):
    from zoneinfo import ZoneInfo

    ev = admin_client.post(
        "/api/calendar/events",
        json={"title": "Band Night", "event_date": "2030-01-15", "start_time": start, "end_time": end, "is_public": True},
    ).json()
    with patch("app.modules.calendar.files.city_timezone", return_value=ZoneInfo("America/Chicago")):
        res = anon_client.get("/api/calendar/public/ics", params={"kind": "event", "item_id": ev["id"]})
    assert res.status_code == 200, res.text
    lines = res.text.replace("\r\n", "\n").split("\n")
    assert want_start in lines
    assert want_end in lines


def test_reservation_lookup_gives_what_a_payment_needs(admin_client, anon_client):
    fac = admin_client.post("/api/calendar/facilities", json={"name": "Pavilion", "daily_fee": "$50.00"}).json()
    res = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fac["id"],
            "event_date": (date.today() + timedelta(days=60)).isoformat(),
            "requester_name": "Pat Example",
            "requester_email": "pat@example.com",
        },
    )
    assert res.status_code == 201, res.text
    number = res.json()["reservation_number"]
    found = anon_client.get("/api/calendar/reservations/public-lookup", params={"reservation_number": number})
    assert found.status_code == 200
    assert found.json()["id"] == res.json()["id"]


class CalendarAndWaitlistTests(unittest.TestCase):
    def test_public_calendar_and_ics_omit_agendas_when_disabled(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.calendar import files, meetings, public_month, routes
        from fastapi import HTTPException

        executed_sql: list[str] = []

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, q, params=()):
                s = q.as_string(None) if hasattr(q, "as_string") else str(q)
                executed_sql.append(s)
                res = MagicMock()
                res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _FakeConn()

        with (
            patch.object(public_month, "pool", fake_pool),
            patch.object(meetings, "is_public_card_enabled", return_value=False),
        ):
            data = routes.get_public_calendar(month="2026-12")
        self.assertEqual(data["items"], [])
        # Meetings still count towards the hours a hall is taken, which is read with the usual meeting place.
        self.assertFalse(any("FROM agendas" in q and "agenda_preferences" not in q for q in executed_sql))

        def _boom(*args, **kwargs):
            raise AssertionError("DB must not be queried for disabled agendas in ICS export")

        with (
            patch.object(files.pool, "connection", side_effect=_boom),
            patch.object(meetings, "is_public_card_enabled", return_value=False),
        ):
            with self.assertRaises(HTTPException) as ctx:
                routes.download_event_ics(kind="meeting", item_id=1)
            self.assertEqual(ctx.exception.status_code, 404)
