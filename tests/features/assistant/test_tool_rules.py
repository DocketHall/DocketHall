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

"""Tool rules."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import contextmanager
from datetime import datetime, UTC
from unittest import mock
from unittest.mock import MagicMock, patch

from app.ai_assistant import exec_agendas_cms, exec_ops_permits, exec_search_records, rest_actions
from app.ai_assistant.tool_helpers import _DEMO_BLOCKED_TOOLS
from app.ai_tools_ext import declarations, exec_admin, exec_civic

from tests.support.paths import REPO


class _DummyCursor:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row

class _DummyConn:
    def __init__(self, select_row=None, update_row=None):
        self._select_row = select_row
        self._update_row = update_row
        self.executed: list[tuple] = []

    def execute(self, query, params=()):
        self.executed.append((query, params))
        q_str = str(query)
        if "SELECT" in q_str.upper():
            return _DummyCursor(self._select_row)
        return _DummyCursor(self._update_row)

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self

class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses):
        self._responses = list(responses)
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

class _FakeConn_2:
    def __init__(self, responses):
        self._responses = list(responses)
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield self


class ToolRulesTests(unittest.TestCase):
    def test_secondary_ai_tool_access_blocks_cross_module_escalation(self):
        from unittest import mock

        from app.ai_assistant.tool_helpers import _check_tool_access

        permit_only_user = {"id": 2, "username": "permit_clerk", "role": "non_admin_staff", "permissions": ["permits.manage"]}
        agenda_only_user = {"id": 3, "username": "agenda_clerk", "role": "non_admin_staff", "permissions": ["agendas.manage"]}
        both_user = {"id": 4, "username": "clerk", "role": "non_admin_staff", "permissions": ["permits.manage", "agendas.manage", "records.manage"]}

        with mock.patch("app.ai_assistant.tool_helpers.is_module_enabled", return_value=True):
            self.assertIsNotNone(_check_tool_access("push_permit_to_agenda", permit_only_user))
            self.assertIsNotNone(_check_tool_access("archive_item_to_records", agenda_only_user))
            self.assertIsNone(_check_tool_access("push_permit_to_agenda", both_user))
            self.assertIsNone(_check_tool_access("archive_item_to_records", both_user))

        # Disabled secondary module must also deny even if user has permissions
        with mock.patch(
            "app.ai_assistant.tool_helpers.is_module_enabled",
            side_effect=lambda mod: mod != "records",
        ):
            self.assertIsNotNone(_check_tool_access("archive_item_to_records", both_user))

    def test_ai_add_permit_fee_rejects_invalid_inputs(self):
        from app.ai_assistant.rest_actions import run_rest_action

        user = {"id": 1, "username": "clerk", "role": "admin"}

        for bad_args in (
            {"permit_number": "PRM-1", "amount_dollars": -10, "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": float("nan"), "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": float("inf"), "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": 2_000_000, "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": 50, "entry_type": "arbitrary_type", "description": "Bad"},
        ):
            res, action = run_rest_action("add_permit_fee", bad_args, user)
            self.assertFalse(res["ok"])
            self.assertIsNone(action)

    def test_ai_admin_bill_tools_reject_invalid_amounts_and_enums(self):
        from app.ai_tools_ext.exec_admin import execute_admin_ext_tool

        admin_user = {"id": 1, "role": "admin", "permissions": ["*"]}

        # record_bill_payment: invalid amount (NaN, negative, non-numeric, zero)
        for bad_amt in ("NaN", "-50", "0", "abc", "10000000"):
            conn = _DummyConn(select_row=(10, "utility"))
            res, action = execute_admin_ext_tool(
                conn, "record_bill_payment",
                {"reference_number": "UTIL-0001", "amount_paid": bad_amt, "payment_method": "check"},
                admin_user, "admin",
            )
            self.assertFalse(res["ok"], f"Expected rejection for amount_paid={bad_amt!r}")
            self.assertIsNone(action)

        # record_bill_payment: invalid payment_method
        conn = _DummyConn(select_row=(10, "utility"))
        with mock.patch("app.registry.is_module_enabled", return_value=True):
            res, _ = execute_admin_ext_tool(
                conn, "record_bill_payment",
                {"reference_number": "UTIL-0001", "amount_paid": "$125.50", "payment_method": "bitcoin"},
                admin_user, "admin",
            )
        self.assertFalse(res["ok"])
        self.assertIn("payment_method", res["error"])

        # update_bill: invalid amount_due and dispute_status
        from app.ai_assistant import rest_actions

        for bad in ({"amount_due": "-10"}, {"dispute_status": "bogus_status"}):
            with mock.patch.object(rest_actions, "pool") as fake_pool, mock.patch.object(
                rest_actions, "is_module_enabled", return_value=True
            ):
                conn = fake_pool.connection.return_value.__enter__.return_value
                conn.execute.return_value.fetchone.return_value = (10, "citation")
                res, _ = rest_actions.run_rest_action(
                    "update_bill", {"reference_number": "CITE-0001", **bad}, admin_user
                )
            self.assertFalse(res["ok"])
            self.assertIn(next(iter(bad)), res["error"])

    def test_ai_civic_tools_reject_invalid_enums_and_use_fee_estimate(self):
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        admin_user = {"id": 1, "role": "admin", "permissions": ["*"]}

        # update_todo invalid status
        conn = _DummyConn()
        res, _ = execute_civic_ext_tool(
            conn, "update_todo", {"todo_id": 1, "todo_status": "invalid_state"}, admin_user, "admin"
        )
        self.assertFalse(res["ok"])
        self.assertEqual(len(conn.executed), 0)

        # Contractor and work order updates with an invalid value are refused by the REST function
        from app.ai_assistant import rest_actions

        for tool, args in (
            ("update_contractor_license", {"contractor_id": 1, "status": "super_active"}),
            ("update_work_order", {"work_order_number": "WO-1", "status": "bogus"}),
            ("update_work_order", {"work_order_number": "WO-1", "priority": "critical_max"}),
        ):
            with mock.patch.object(rest_actions, "_id_by_number", return_value=1):
                res, _ = rest_actions.run_rest_action(tool, args, admin_user)
            self.assertFalse(res["ok"])
            self.assertIn("Invalid", res["error"])

        # update_foia_request refuses an invalid status before touching the database
        with mock.patch.object(rest_actions, "pool") as fake_pool:
            res, _ = rest_actions.run_rest_action(
                "update_foia_request", {"request_number": "FOIA-1", "status": "secret_state"}, admin_user
            )
            self.assertFalse(res["ok"])
            fake_pool.connection.assert_not_called()

    def test_bill_and_citation_ai_tools_reject_invalid_amounts(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        class _NeverExecConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB should not be touched for invalid amount_due")

        bad_amounts = ["", "abc", "-10", "0", "0.00", "nan", "inf", "-inf", "1000001", "$0"]
        for tool_name in ("create_utility_bill", "create_citation"):
            for bad in bad_amounts:
                with self.subTest(tool=tool_name, amount=bad):
                    res, action = execute_ops_permits_tool(
                        _NeverExecConn(),
                        tool_name,
                        {"payer_name": "Test", "amount_due": bad},
                        {"id": 1, "role": "admin"},
                        "admin",
                    )
                    self.assertFalse(res["ok"])
                    self.assertIsNone(action)

    def test_create_facility_reservation_rejects_conflict_and_uses_random_suffix(self):  # noqa: C901
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant.exec_search_records import execute_search_records_tool

        class _FakeResult:
            def __init__(self, row=None, rows=None):
                self._row = row
                self._rows = rows or []

            def fetchone(self):
                return self._row

            def fetchall(self):
                return self._rows

        # 1. Conflict case: existing approved full-day reservation blocks creation
        class _ConflictConn:
            def __init__(self):
                self.inserts = 0

            def execute(self, q, params=()):
                s = str(q)
                if "FROM reservable_facilities" in s:
                    return _FakeResult(row=(7, "Pavilion A", "$50.00", "$20.00"))
                if "FROM facility_reservations" in s and "SELECT" in s:
                    return _FakeResult(rows=[(1, "RES-2026-0001-ABCD1234", "full_day", "", "")])
                if "INSERT INTO facility_reservations" in s:
                    self.inserts += 1
                    return _FakeResult(row=(99,))
                return _FakeResult()

        c_conn = _ConflictConn()
        res, act = execute_search_records_tool(
            c_conn,
            "create_facility_reservation",
            {"facility_name": "Pavilion A", "event_date": "2027-06-15", "event_title": "Picnic"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertFalse(res["ok"])
        self.assertIsNone(act)
        self.assertIn("RES-2026-0001-ABCD1234", res["error"])
        self.assertEqual(c_conn.inserts, 0)

        # 2. Clean case: reservation number includes random 8-hex suffix
        class _CleanConn:
            def execute(self, q, params=()):
                s = str(q)
                if "FROM reservable_facilities" in s:
                    return _FakeResult(row=(7, "Pavilion A", "$50.00", "$20.00"))
                if "FROM facility_reservations" in s and "SELECT" in s:
                    return _FakeResult(rows=[])
                if "INSERT INTO facility_reservations" in s:
                    return _FakeResult(row=(12,))
                return _FakeResult()

        res_ok, _ = execute_search_records_tool(
            _CleanConn(),
            "create_facility_reservation",
            {"facility_name": "Pavilion A", "event_date": "2027-06-16", "event_title": "Picnic"},
            {"id": 1, "role": "admin"},
            "admin",
        )
        self.assertTrue(res_ok["ok"])
        self.assertRegex(res_ok["reservation_number"], r"^RES-\d{4}-0012-[0-9A-F]{8}$")

    def test_delete_agenda_item_blocked_in_demo_mode(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        class _NoopConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB should not be touched when demo mode is enabled")

        with patch("app.auth.config.is_demo_mode", return_value=True):
            res, act = execute_civic_ext_tool(
                _NoopConn(),
                "delete_agenda_item",
                {"agenda_id": 1, "item_id": 2},
                {"id": 1, "role": "admin"},
                "admin",
            )
        self.assertFalse(res["ok"])
        self.assertIsNone(act)
        self.assertIn("demo mode", res["error"].lower())

    def test_ai_merge_agenda_items_and_toggle_module_blocked_in_demo_mode(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool
        from app.ai_tools_ext.exec_civic import execute_civic_ext_tool

        class _NoopConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB should not be touched in demo mode")

        with patch("app.auth.config.is_demo_mode", return_value=True):
            res1, act1 = execute_civic_ext_tool(
                _NoopConn(),
                "merge_agenda_items",
                {"agenda_id": 1, "keep_item_id": 2, "remove_item_id": 3, "title": "Merged"},
                {"id": 1, "role": "admin"},
                "demo_admin",
            )
            res2, act2 = execute_ops_permits_tool(
                _NoopConn(),
                "toggle_module",
                {"module_id": "agendas", "enabled": False},
                {"id": 1, "role": "admin"},
                "demo_admin",
            )

        self.assertFalse(res1["ok"])
        self.assertIsNone(act1)
        self.assertIn("demo mode", res1["error"].lower())
        self.assertFalse(res2["ok"])
        self.assertIsNone(act2)
        self.assertIn("demo mode", res2["error"].lower())

    def test_ai_toggle_module_records_audit_and_update_code_section_enforces_revision_and_uniqueness(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant import rest_actions
        from app.ai_assistant.exec_ops_permits import execute_ops_permits_tool

        # 1. toggle_module records audit entry
        class _ModConn:
            def __init__(self):
                self.queries = []

            def execute(self, q, params=()):
                self.queries.append((str(q), params))
                return MagicMock()

        m_conn = _ModConn()
        fake_mod = MagicMock()
        fake_mod.id = "agendas"
        with (
            patch("app.auth.config.is_demo_mode", return_value=False),
            patch("app.registry.get_all_registered_modules", return_value=[fake_mod]),
            patch("app.audit.record_audit") as mock_audit,
        ):
            res, _ = execute_ops_permits_tool(
                m_conn,
                "toggle_module",
                {"module_id": "agendas", "enabled": False},
                {"id": 1, "role": "admin"},
                "admin",
            )
        self.assertTrue(res["ok"])
        mock_audit.assert_called_once()
        self.assertEqual(mock_audit.call_args.args[1], "module.disabled")

        # 2. update_code_section rejects empty identifier
        admin = {"id": 1, "role": "admin", "username": "admin"}
        res_empty, _ = rest_actions.run_rest_action("update_code_section", {"title": "New Title"}, admin)
        self.assertFalse(res_empty["ok"])

        # 3. update_code_section rejects ambiguous section_number across chapters
        with patch.object(rest_actions, "pool") as fake_pool:
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchall.return_value = [(10,), (20,)]
            res_ambig, _ = rest_actions.run_rest_action(
                "update_code_section", {"section_number": "100.01", "body": "updated"}, admin
            )
        self.assertFalse(res_ambig["ok"])
        self.assertIn("Multiple code sections", res_ambig["error"])

    def test_ai_complaint_and_email_validation(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant import rest_actions
        from app.permits import imports_and_contractors as ic

        user = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
        for tool, args, field in (
            ("update_complaint", {"complaint_number": "CMP-2026-0001", "enforcement_stage": "bogus_stage"}, "enforcement stage"),
            ("add_contractor_license", {"business_name": "Acme", "license_number": "L-1", "email": "not-an-email"}, "email"),
            ("update_contractor_license", {"contractor_id": 1, "email": "bad\r\nBcc:evil@example.com"}, "email"),
        ):
            with patch.object(rest_actions, "_id_by_number", return_value=1):
                out, _ = rest_actions.run_rest_action(tool, args, user)
            self.assertFalse(out["ok"])
            self.assertIn(field, out["error"].lower())

        # 4. CSV imports skip rows with invalid emails and record errors
        contractor_csv = (
            b"license_number,business_name,email\n"
            b"LIC-BAD,Bad Co,not-an-email\n"
            b"LIC-OK,Good Co,ok@example.com\n"
        )
        permit_csv = (
            b"permit_number,applicant_name,applicant_email,property_address\n"
            b"PRM-BAD-1,Jane,not-an-email,10 Main St\n"
            b"PRM-OK-1,John,john@example.com,20 Main St\n"
        )

        class _CsvImportConn(_FakeConnBase):
            def execute(self, q, params=()):
                res = MagicMock()
                res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _CsvImportConn()
        c_file = MagicMock()
        c_file.file = io.BytesIO(contractor_csv)
        p_file = MagicMock()
        p_file.file = io.BytesIO(permit_csv)

        with (
            patch.object(ic, "require_not_demo_mode"),
            patch.object(ic, "pool", fake_pool),
            patch.object(ic, "record_audit"),
        ):
            c_res = ic.import_contractors_csv(c_file, user)
            p_res = ic.import_historical_permits_csv(p_file, user)

        self.assertEqual(c_res["imported"], 1)
        self.assertEqual(c_res["skipped"], 1)
        self.assertTrue(any("email" in e.lower() for e in c_res["errors"]))

        self.assertEqual(p_res["imported"], 1)
        self.assertEqual(p_res["skipped"], 1)
        self.assertTrue(any("email" in e.lower() for e in p_res["errors"]))

    def test_ai_tools_reject_invalid_email_and_lock_facility(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant import exec_search_records as esr

        conn = MagicMock()
        user = {"username": "clerk", "role": "staff", "permissions": ["directory.manage", "calendar.manage"]}

        # Invalid directory email rejected
        out, meta = esr.execute_search_records_tool(
            conn,
            "create_directory_entry",
            {"name": "Bob", "email": "bad\r\nBcc:evil@example.com"},
            user,
            "clerk",
        )
        self.assertFalse(out["ok"])
        self.assertIsNone(meta)
        conn.execute.assert_not_called()

        # Invalid requester_email rejected
        out2, meta2 = esr.execute_search_records_tool(
            conn,
            "create_facility_reservation",
            {"facility_name": "Pavilion", "event_date": "2026-12-20", "requester_email": "not-an-email"},
            user,
            "clerk",
        )
        self.assertFalse(out2["ok"])
        self.assertIsNone(meta2)

    def test_ai_tools_block_bad_email_and_bad_due_date(self):
        from app.ai_tools_ext.exec_admin import execute_admin_ext_tool

        out_email, _ = execute_admin_ext_tool(
            MagicMock(),
            "update_directory_entry",
            {"entry_id": 1, "email": "not-an-email"},
            {"id": 1, "role": "admin", "permissions": ["*"]},
            "admin",
        )
        self.assertFalse(out_email["ok"])

        from app.ai_assistant import rest_actions

        with patch.object(rest_actions, "pool") as fake_pool, patch.object(rest_actions, "is_module_enabled", return_value=True):
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = (9, "utility")
            out_due, _ = rest_actions.run_rest_action(
                "update_bill",
                {"reference_number": "UTIL-1", "due_date": "12/31/2026"},
                {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]},
            )
        self.assertFalse(out_due["ok"])
        self.assertIn("YYYY-MM-DD", out_due["error"])

    def test_write_tool_validation_parity(self):
        staff = {"id": 2, "username": "staff1", "role": "staff"}

        with (
            patch.object(rest_actions, "find_permit_choice", return_value=((1, "Building"), (2, "Deck"))),
            patch.object(rest_actions, "_find_permit", return_value=(1, "PRM-1")),
        ):
            for tool, args in (
                ("create_permit", {"applicant_email": "not-an-email"}),
                ("schedule_inspection", {"permit_number": "PRM-1", "scheduled_date": "not-a-date"}),
                ("create_complaint", {"description": "   "}),
            ):
                res, _ = rest_actions.run_rest_action(tool, args, staff)
                self.assertFalse(res["ok"], tool)

    def test_dead_duplicate_handlers_removed(self):
        user = {"id": 1, "username": "admin", "role": "admin"}
        conn = _FakeConn([])
        self.assertIsNone(exec_ops_permits.execute_ops_permits_tool(conn, "read_permit_document", {}, user, "admin"))
        self.assertIsNone(exec_search_records.execute_search_records_tool(conn, "read_record_file", {}, user, "admin"))
        self.assertIsNone(exec_agendas_cms.execute_agendas_cms_tool(conn, "add_agenda_item_attachment", {}, user, "admin"))

    def test_decide_council_submission_rejects_unrecognized_decision(self):
        user = {"id": 1, "username": "clerk", "role": "staff"}
        with patch("app.ai_assistant.rest_actions.pool") as fake_pool:
            for bad in ("reject", "deny", "hold", ""):
                res, audit = rest_actions.run_rest_action(
                    "decide_council_submission", {"submission_id": 5, "decision": bad, "agenda_id": 1}, user
                )
                self.assertFalse(res["ok"])
                self.assertIsNone(audit)
            fake_pool.connection.assert_not_called()

    def test_archive_item_to_records_demo_mode_and_visibility(self):
        self.assertIn("archive_item_to_records", _DEMO_BLOCKED_TOOLS)
        user = {"id": 1, "username": "clerk", "role": "admin"}

        # Demo mode blocked
        with patch("app.auth.config.is_demo_mode", return_value=True):
            res, _ = exec_civic.execute_civic_ext_tool(
                _FakeConn_2([]),
                "archive_item_to_records",
                {"agenda_id": 1, "item_id": 2},
                user,
                "clerk",
            )
            self.assertFalse(res["ok"])

        # Draft agenda defaults to is_public=False
        conn_draft = _FakeConn_2([
            [("Draft Item", "Internal notes", None, "Draft")],
            [],  # no saved time zone
            [(12,)],
            [],
        ])
        with (
            patch("app.auth.config.is_demo_mode", return_value=False),
            patch("app.registry.is_module_enabled", return_value=True),
            patch("app.auth.roles.has_permission", return_value=True),
        ):
            res_draft, _ = exec_civic.execute_civic_ext_tool(
                conn_draft,
                "archive_item_to_records",
                {"agenda_id": 1, "item_id": 2},
                user,
                "clerk",
            )
        self.assertTrue(res_draft["ok"])
        self.assertFalse(res_draft["is_public"])
        insert_sql, insert_params = conn_draft.executed[2]
        self.assertIn("INSERT INTO repository_documents", insert_sql)
        self.assertFalse(insert_params[4])

        # Draft agenda rejects explicit is_public=True
        conn_draft_pub = _FakeConn_2([[("Draft Item", "Internal notes", None, "Draft")]])
        with (
            patch("app.auth.config.is_demo_mode", return_value=False),
            patch("app.registry.is_module_enabled", return_value=True),
            patch("app.auth.roles.has_permission", return_value=True),
        ):
            res_reject, _ = exec_civic.execute_civic_ext_tool(
                conn_draft_pub,
                "archive_item_to_records",
                {"agenda_id": 1, "item_id": 2, "is_public": True},
                user,
                "clerk",
            )
        self.assertFalse(res_reject["ok"])

        # Finalized agenda allows is_public=True
        conn_final = _FakeConn_2([
            [("Adopted Item", "Approved notes", datetime.now(UTC), "Finalized Agendas")],
            [],  # no saved time zone
            [(13,)],
            [],
        ])
        with (
            patch("app.auth.config.is_demo_mode", return_value=False),
            patch("app.registry.is_module_enabled", return_value=True),
            patch("app.auth.roles.has_permission", return_value=True),
        ):
            res_final, _ = exec_civic.execute_civic_ext_tool(
                conn_final,
                "archive_item_to_records",
                {"agenda_id": 1, "item_id": 2, "is_public": True},
                user,
                "clerk",
            )
        self.assertTrue(res_final["ok"])
        self.assertTrue(res_final["is_public"])
        self.assertTrue(conn_final.executed[2][1][4])

    def test_delete_agenda_item_tool_skips_shared_storage_keys(self):
        user = {"id": 1, "username": "clerk", "role": "admin"}
        conn = _FakeConn_2([
            [("shared/key.pdf",), ("unique/key.pdf",)],  # keys on deleted item
            [("Item Title",)],                           # DELETE RETURNING title
            [("shared/key.pdf",)],                       # still referenced elsewhere
        ])

        @contextmanager
        def _fake_conn_ctx():
            yield conn

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        removed = []

        with (
            patch("app.auth.config.is_demo_mode", return_value=False),
            patch("app.db.pool", fake_pool),
            patch("app.ai_tools_ext.exec_civic._check_agenda_mutable", return_value=None),
            patch("app.agendas.helpers._renumber_items"),
            patch("app.agendas.helpers._touch_agenda"),
            patch("app.audit.record_audit"),
            patch("app.agendas.schema._remove_storage_objects", side_effect=removed.extend),
        ):
            res, _ = exec_civic.delete_agenda_item_tool({"agenda_id": 1, "item_id": 2}, user)

        self.assertTrue(res["ok"])
        self.assertEqual(removed, ["unique/key.pdf"])

    def test_bill_tools_enforce_dynamic_module_gates(self):
        self.assertIsNone(declarations.EXT_TOOL_ACCESS["record_bill_payment"][0])
        self.assertIsNone(declarations.EXT_TOOL_ACCESS["update_bill"][0])

        user = {"id": 1, "username": "staff", "role": "staff"}
        conn_pay = _FakeConn_2([[(10, "citation")]])
        with patch("app.registry.is_module_enabled", side_effect=lambda m: m == "utilities"):
            res_pay, _ = exec_admin.execute_admin_ext_tool(
                conn_pay,
                "record_bill_payment",
                {"reference_number": "CIT-2026-0001", "amount_paid": "25.00"},
                user,
                "staff",
            )
        self.assertFalse(res_pay["ok"])
        self.assertIn("citations", res_pay["error"])

        with (
            patch.object(rest_actions, "pool") as fake_pool,
            patch.object(rest_actions, "is_module_enabled", side_effect=lambda m: m == "citations"),
        ):
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = (11, "utility")
            res_upd, _ = rest_actions.run_rest_action(
                "update_bill", {"reference_number": "UTL-2026-0001", "amount_due": "50.00"}, user
            )
        self.assertFalse(res_upd["ok"])
        self.assertIn("utilities", res_upd["error"])
