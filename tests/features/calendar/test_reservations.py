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

"""Reservations."""

from __future__ import annotations

import inspect
import unittest
import uuid
from contextlib import contextmanager, nullcontext
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from app import calendar_mod, calendar_programs
from fastapi import HTTPException


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


def test_delete_paid_facility_reservation_blocked_and_approval_locks_facility(admin_client, anon_client):
    # Verify update_reservation locks the facility row inside a transaction
    src = inspect.getsource(calendar_mod.update_reservation)
    assert "conn.transaction()" in src
    assert "reservable_facilities WHERE id = %s FOR UPDATE" in src

    fac_name = f"Audit Hall {uuid.uuid4().hex[:6]}"
    fac = admin_client.post(
        "/api/calendar/facilities",
        json={"name": fac_name, "daily_fee": "$100.00", "is_active": True},
    )
    assert fac.status_code == 201, fac.text
    fac_id = fac.json()["id"]

    ev_date = (date.today() + timedelta(days=20)).isoformat()
    res = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fac_id,
            "event_date": ev_date,
            "requester_name": "Paid Renter",
            "requester_email": "renter@example.com",
        },
    )
    assert res.status_code == 201, res.text
    res_id = res.json()["id"]

    # Mark reservation as paid
    upd = admin_client.patch(
        f"/api/calendar/reservations/{res_id}",
        json={"status": "approved", "payment_status": "paid"},
    )
    assert upd.status_code == 200, upd.text

    # Deleting a paid reservation must be blocked with 409
    d_paid = admin_client.delete(f"/api/calendar/reservations/{res_id}")
    assert d_paid.status_code == 409

    # Once marked unpaid, deletion succeeds
    admin_client.patch(f"/api/calendar/reservations/{res_id}", json={"payment_status": "unpaid"})
    d_ok = admin_client.delete(f"/api/calendar/reservations/{res_id}")
    assert d_ok.status_code == 200


class ReservationsTests(unittest.TestCase):
    def test_create_facility_unique_violation_returns_409(self):
        from app import calendar_mod
        from fastapi import HTTPException
        from psycopg.errors import UniqueViolation

        fake_conn = MagicMock()
        fake_conn.transaction.return_value = nullcontext()
        fake_conn.execute.side_effect = UniqueViolation("duplicate key value")

        with (
            patch.object(calendar_mod, "require_not_demo_mode"),
            patch.object(calendar_mod.pool, "connection", return_value=nullcontext(fake_conn)),
        ):
            body = calendar_mod.FacilityIn(name="Community Hall")
            with self.assertRaises(HTTPException) as ctx:
                calendar_mod.create_facility(body, user={"username": "admin"})
            self.assertEqual(ctx.exception.status_code, 409)

    def test_public_reservation_conflict_omits_reservation_number(self):
        conn_pub = _FakeConn([[(1, "RES-2026-0001-ABCD1234", "full_day", "", "")]])
        _, msg_pub = calendar_mod._find_reservation_conflict(
            conn_pub, 1, date(2026, 7, 4), "full_day", include_pending=True, include_number=False
        )
        self.assertNotIn("RES-2026-0001-ABCD1234", msg_pub)

        conn_staff = _FakeConn([[(1, "RES-2026-0001-ABCD1234", "hourly", "10:00", "12:00")]])
        _, msg_staff = calendar_mod._find_reservation_conflict(
            conn_staff, 1, date(2026, 7, 4), "hourly", "11:00", "13:00", include_number=True
        )
        self.assertIn("RES-2026-0001-ABCD1234", msg_staff)

    def test_whitespace_only_facility_name_and_program_title_rejected(self):
        with (
            patch.object(calendar_mod, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_fac,
        ):
            calendar_mod.update_facility(1, calendar_mod.FacilityPatch(name="   "), {"username": "staff"})
        self.assertEqual(ctx_fac.exception.status_code, 400)

        with (
            patch.object(calendar_programs, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_prog,
        ):
            calendar_programs.update_program(1, calendar_programs.ProgramPatch(title="   "), {"username": "staff"})
        self.assertEqual(ctx_prog.exception.status_code, 400)
