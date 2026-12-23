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

"""Programs."""

from __future__ import annotations

import unittest
import uuid
from contextlib import contextmanager
from datetime import datetime, UTC
from unittest.mock import MagicMock, patch

from app.city_calendar import programs as calendar_programs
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


def test_program_registration_capacity_waitlist_and_auto_promote(admin_client, applicant_client, anon_client):
    assert anon_client.get("/api/calendar/programs").status_code == 401
    assert applicant_client.get("/api/calendar/programs").status_code == 403

    prog = admin_client.post(
        "/api/calendar/programs",
        json={
            "title": "Youth Soccer Clinic",
            "category": "Youth Sports",
            "age_group": "Ages 6-10",
            "location": "North Park",
            "schedule_summary": "Sat 9:00 AM - 11:00 AM",
            "start_date": "2026-12-20",
            "capacity": 1,
            "fee_amount": "$25.00",
            "is_public": True,
            "status": "open",
        },
    )
    assert prog.status_code == 201, prog.text
    prog_id = prog.json()["id"]
    assert prog.json()["spots_remaining"] == 1

    pub_list = anon_client.get("/api/calendar/programs/public")
    assert pub_list.status_code == 200
    assert any(p["id"] == prog_id and p["spots_remaining"] == 1 for p in pub_list.json())

    # First registrant gets confirmed
    r1 = anon_client.post(
        f"/api/calendar/programs/{prog_id}/register",
        json={
            "participant_name": "Alex Rivera",
            "participant_age": "8",
            "guardian_name": "Maria Rivera",
            "contact_email": "maria@example.com",
        },
    )
    assert r1.status_code == 201, r1.text
    reg1 = r1.json()
    assert reg1["status"] == "confirmed"
    assert reg1["payment_status"] == "unpaid"
    assert reg1["registration_number"].startswith("REG-")

    # Second registrant gets waitlisted automatically
    r2 = anon_client.post(
        f"/api/calendar/programs/{prog_id}/register",
        json={
            "participant_name": "Sam Lee",
            "participant_age": "9",
            "guardian_name": "Chris Lee",
            "contact_email": "chris@example.com",
        },
    )
    assert r2.status_code == 201, r2.text
    reg2 = r2.json()
    assert reg2["status"] == "waitlisted"

    # Public lookup works
    lk = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg2['registration_number']}")
    assert lk.status_code == 200, lk.text
    assert lk.json()["status"] == "waitlisted"

    # Cancelling reg1 auto-promotes reg2 to confirmed
    cancel = admin_client.patch(
        f"/api/calendar/programs/registrations/{reg1['id']}",
        json={"status": "cancelled"},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json().get("promoted_registration_number") == reg2["registration_number"]

    lk_after = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg2['registration_number']}")
    assert lk_after.status_code == 200
    assert lk_after.json()["status"] == "confirmed"

    # Roster CSV export
    csv_res = admin_client.get(f"/api/calendar/programs/{prog_id}/registrations/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Alex Rivera" in csv_res.text and "Sam Lee" in csv_res.text


def test_public_program_lookup_strips_pii_and_respects_toggle(admin_client, anon_client):
    prog = admin_client.post(
        "/api/calendar/programs",
        json={
            "title": f"Youth Soccer {uuid.uuid4().hex[:6]}",
            "category": "Sports",
            "start_date": "2026-06-01",
            "capacity": 10,
            "fee_amount": "$25.00",
        },
    )
    assert prog.status_code == 201, prog.text
    pid = prog.json()["id"]

    reg = anon_client.post(
        f"/api/calendar/programs/{pid}/register",
        json={
            "participant_name": "Secret Kid",
            "guardian_name": "Secret Guardian",
            "contact_email": "secret-parent@example.com",
            "contact_phone": "555-0199",
            "notes": "Private allergy note",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_num = reg.json()["registration_number"]

    lk = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg_num}")
    assert lk.status_code == 200, lk.text
    data = lk.json()
    for pii_key in ("participant_name", "guardian_name", "contact_email", "contact_phone", "notes", "staff_notes"):
        assert pii_key not in data


class ProgramsTests(unittest.TestCase):
    def test_delete_facility_and_program_reject_paid_children(self):
        from app.city_calendar import programs as calendar_programs, routes as calendar_routes
        from fastapi import HTTPException

        class _FakeConn:
            def __init__(self, responses):
                self._responses = list(responses)
                self.queries = []

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                self.queries.append(str(q))
                res = MagicMock()
                res.fetchone.return_value = self._responses.pop(0) if self._responses else None
                return res

        @contextmanager
        def _fake_pool_conn(conn):
            yield conn

        fac_conn = _FakeConn([(1,), (1,)])
        with patch.object(calendar_routes, "require_not_demo_mode"), patch.object(
            calendar_routes.pool, "connection", side_effect=lambda: _fake_pool_conn(fac_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                calendar_routes.delete_facility(1, {"username": "staff"})
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertFalse(any("DELETE FROM reservable_facilities" in q for q in fac_conn.queries))

        prog_conn = _FakeConn([(5, "Swim"), (1,)])
        with patch.object(calendar_programs, "require_not_demo_mode"), patch.object(
            calendar_programs.pool, "connection", side_effect=lambda: _fake_pool_conn(prog_conn)
        ):
            with self.assertRaises(HTTPException) as ctx:
                calendar_programs.delete_program(5, {"username": "staff"})
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertFalse(any("DELETE FROM recreation_programs" in q for q in prog_conn.queries))

    def test_public_program_register_rejects_malformed_email(self):
        from app.city_calendar.programs import PublicProgramRegisterIn
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            PublicProgramRegisterIn(participant_name="Alex", contact_email="bad\n@example.com")
        valid = PublicProgramRegisterIn(participant_name="Alex", contact_email="alex@example.com")
        self.assertEqual(valid.contact_email, "alex@example.com")

    def test_unlimited_program_enforces_contact_and_total_caps(self):
        req = MagicMock()
        prog_row = row(
            id=1, title="Summer Camp", status="open", is_public=True, registration_deadline=None,
            capacity=0, fee_amount="$0.00", schedule_summary="MWF", start_date=None,
        )

        # Per-contact cap hit
        conn_contact = _FakeConn([
            [prog_row],
            [],                                                 # expired holds
            [],                                                 # dup check
            [(calendar_programs._MAX_REGISTRATIONS_PER_CONTACT,)],
        ])

        @contextmanager
        def _ctx_c():
            yield conn_contact

        with (
            patch.object(calendar_programs, "pool", type("_P", (), {"connection": staticmethod(_ctx_c)})()),
            self.assertRaises(HTTPException) as ctx_c,
        ):
            calendar_programs.register_for_program(
                1,
                calendar_programs.PublicProgramRegisterIn(participant_name="Kid A", contact_email="p@example.com"),
                req,
            )
        self.assertEqual(ctx_c.exception.status_code, 429)

        # Total unlimited cap hit
        conn_cap = _FakeConn([
            [prog_row],
            [],
            [],
            [(0,)],
            [(calendar_programs._MAX_UNLIMITED_PROGRAM_REGISTRATIONS,)],
        ])

        @contextmanager
        def _ctx_cap():
            yield conn_cap

        with (
            patch.object(calendar_programs, "pool", type("_P", (), {"connection": staticmethod(_ctx_cap)})()),
            self.assertRaises(HTTPException) as ctx_cap,
        ):
            calendar_programs.register_for_program(
                1,
                calendar_programs.PublicProgramRegisterIn(participant_name="Kid B", contact_email="q@example.com"),
                req,
            )
        self.assertEqual(ctx_cap.exception.status_code, 409)

    def test_program_roster_export_audits_and_sets_nosniff(self):
        now = datetime.now(UTC)
        conn = _FakeConn([
            [("Swim Lessons",)],
            [row(
                registration_number="REG-1", participant_name="Child", participant_age="8", guardian_name="Parent",
                contact_email="p@example.com", contact_phone="555-0100", emergency_contact="EC", status="confirmed",
                fee_amount="$0.00", payment_status="waived", notes="", created_at=now,
            )],
        ])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(calendar_programs, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(calendar_programs, "record_audit") as audit_mock,
        ):
            resp = calendar_programs.export_program_roster_csv(5, {"username": "staff1"})

        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("cache-control"), "private, no-store")
        audit_mock.assert_called_once()
        args = audit_mock.call_args[0]
        self.assertEqual(args[1], "calendar.program_roster_export")
        self.assertEqual(args[2], "recreation_programs")
        self.assertEqual(args[3], "5")
