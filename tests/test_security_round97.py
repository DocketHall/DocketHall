"""Regression tests for Round 97 calendar reservations & recreation programs hardening."""
from __future__ import annotations

import pathlib
import sys
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import calendar_mod, calendar_programs  # noqa: E402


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


class SecurityRound97Tests(unittest.TestCase):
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

    def test_unlimited_program_enforces_contact_and_total_caps(self):
        req = MagicMock()
        prog_row = (1, "Summer Camp", "open", True, None, 0, "$0.00", "MWF", None)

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
        now = datetime.now(timezone.utc)
        conn = _FakeConn([
            [("Swim Lessons",)],
            [("REG-1", "Child", "8", "Parent", "p@example.com", "555-0100", "EC", "confirmed", "$0.00", "waived", "", now)],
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

        prog_src = (ROOT / "api" / "app" / "calendar_programs.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(prog_src.count('"recreation_programs"'), 4)
        self.assertGreaterEqual(prog_src.count('"program_registrations"'), 2)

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


if __name__ == "__main__":
    unittest.main()
