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

import unittest
import uuid
from contextlib import contextmanager, nullcontext
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from app.modules.reservations import facilities, program_routes, reservation_rules, routes
from fastapi import HTTPException
from tests.support.rows import row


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


def test_a_paid_reservation_cannot_be_deleted(admin_client, anon_client):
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
        from fastapi import HTTPException
        from psycopg.errors import UniqueViolation

        fake_conn = MagicMock()
        fake_conn.transaction.return_value = nullcontext()
        # The name is free when looked up, and taken by the time it is saved.
        free = MagicMock()
        free.fetchone.return_value = None
        fake_conn.execute.side_effect = [free, UniqueViolation("duplicate key value")]

        with (
            patch.object(routes, "require_not_demo_mode"),
            patch.object(facilities.pool, "connection", return_value=nullcontext(fake_conn)),
        ):
            body = routes.FacilityIn(name="Community Hall")
            with self.assertRaises(HTTPException) as ctx:
                routes.create_facility(body, user={"username": "admin"})
            self.assertEqual(ctx.exception.status_code, 409)

    def test_public_reservation_conflict_omits_reservation_number(self):
        conn_pub = _FakeConn([[row(
            id=1, reservation_number="RES-2026-0001-ABCD1234", rental_mode="full_day", start_time="", end_time="",
        )]])
        _, msg_pub = reservation_rules.find_reservation_conflict(
            conn_pub, 1, date(2026, 7, 4), "full_day", include_pending=True, include_number=False
        )
        self.assertNotIn("RES-2026-0001-ABCD1234", msg_pub)

        conn_staff = _FakeConn([[row(
            id=1, reservation_number="RES-2026-0001-ABCD1234", rental_mode="hourly", start_time="10:00", end_time="12:00",
        )]])
        _, msg_staff = reservation_rules.find_reservation_conflict(
            conn_staff, 1, date(2026, 7, 4), "hourly", "11:00", "13:00", include_number=True
        )
        self.assertIn("RES-2026-0001-ABCD1234", msg_staff)

    def test_whitespace_only_facility_name_and_program_title_rejected(self):
        with (
            patch.object(routes, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_fac,
        ):
            routes.update_facility(1, routes.FacilityPatch(name="   "), {"username": "staff"})
        self.assertEqual(ctx_fac.exception.status_code, 400)

        with (
            patch.object(program_routes, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_prog,
        ):
            program_routes.update_program(1, program_routes.ProgramPatch(title="   "), {"username": "staff"})
        self.assertEqual(ctx_prog.exception.status_code, 400)
