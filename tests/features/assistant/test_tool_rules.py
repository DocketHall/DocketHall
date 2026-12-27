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
from unittest import mock
from unittest.mock import MagicMock, patch


from app import registry
from app.ai_assistant import billing_tools
from app.ai_assistant.catalog import find_tool
from app.modules.records import handlers as records_handlers
from app.modules.codification import handlers as codification_handlers
from app.modules.complaints import handlers as complaints_handlers
from app.modules.permits import handlers as permits_handlers

from tests.support.assistant import act
from tests.support.paths import REPO
from tests.support.rows import row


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

        from app.ai_assistant.catalog import check_tool_access

        permit_only_user = {"id": 2, "username": "permit_clerk", "role": "non_admin_staff", "permissions": ["permits.manage"]}
        agenda_only_user = {"id": 3, "username": "agenda_clerk", "role": "non_admin_staff", "permissions": ["agendas.manage"]}
        both_user = {"id": 4, "username": "clerk", "role": "non_admin_staff", "permissions": ["permits.manage", "agendas.manage", "records.manage"]}

        with mock.patch("app.ai_assistant.catalog.is_module_enabled", return_value=True):
            # The refusal names what is missing as the users screen does, not by its code.
            self.assertIn(registry.permission_label("agendas.manage"), check_tool_access("push_permit_to_agenda", permit_only_user))
            refused = check_tool_access("archive_item_to_records", agenda_only_user)
            self.assertIn(registry.permission_label("records.manage"), refused)
            self.assertNotIn("records.manage", refused)
            self.assertIsNone(check_tool_access("push_permit_to_agenda", both_user))
            self.assertIsNone(check_tool_access("archive_item_to_records", both_user))

        # Disabled secondary module must also deny even if user has permissions
        with mock.patch(
            "app.ai_assistant.catalog.is_module_enabled",
            side_effect=lambda mod: mod != "records",
        ):
            self.assertIsNotNone(check_tool_access("archive_item_to_records", both_user))

    def test_ai_add_permit_fee_rejects_invalid_inputs(self):
        user = {"id": 1, "username": "clerk", "role": "admin"}

        for bad_args in (
            {"permit_number": "PRM-1", "amount_dollars": -10, "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": float("nan"), "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": float("inf"), "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": 2_000_000, "entry_type": "fee", "description": "Bad"},
            {"permit_number": "PRM-1", "amount_dollars": 50, "entry_type": "arbitrary_type", "description": "Bad"},
        ):
            res, action = act("add_permit_fee", bad_args, user)
            self.assertFalse(res["ok"])
            self.assertIsNone(action)

    def test_ai_admin_bill_tools_reject_invalid_amounts_and_enums(self):

        admin_user = {"id": 1, "role": "admin", "permissions": ["*"]}

        # update_bill: invalid amount_due and dispute_status
        for bad in ({"amount_due": "-10"}, {"dispute_status": "bogus_status"}):
            with mock.patch.object(billing_tools, "pool") as fake_pool, mock.patch(
                "app.registry.is_module_enabled", return_value=True
            ):
                conn = fake_pool.connection.return_value.__enter__.return_value
                conn.execute.return_value.fetchone.return_value = row(id=10, bill_type="citation")
                res, _ = act(
                    "update_bill", {"reference_number": "CITE-0001", **bad}, admin_user
                )
            self.assertFalse(res["ok"])
            self.assertIn(next(iter(bad)), res["error"])

    def test_ai_civic_tools_reject_invalid_enums_and_use_fee_estimate(self):

        admin_user = {"id": 1, "role": "admin", "permissions": ["*"]}

        # Contractor and work order updates with an invalid value are refused by the REST function
        for tool, args in (
            ("update_contractor_license", {"contractor_id": 1, "status": "super_active"}),
            ("update_work_order", {"work_order_number": "WO-1", "status": "bogus"}),
            ("update_work_order", {"work_order_number": "WO-1", "priority": "critical_max"}),
        ):
            with mock.patch.object(complaints_handlers, "id_by_number", return_value=1):
                res, _ = act(tool, args, admin_user)
            self.assertFalse(res["ok"])
            self.assertIn("Invalid", res["error"])

        # update_foia_request refuses an invalid status before touching the database
        with mock.patch.object(records_handlers, "pool") as fake_pool:
            res, _ = act(
                "update_foia_request", {"request_number": "FOIA-1", "status": "secret_state"}, admin_user
            )
            self.assertFalse(res["ok"])
            fake_pool.connection.assert_not_called()

    def test_ai_update_code_section_needs_one_section(self):
        if str(API_ROOT) not in sys.path:
            pass
        # 1. update_code_section rejects empty identifier
        admin = {"id": 1, "role": "admin", "username": "admin"}
        res_empty, _ = act("update_code_section", {"title": "New Title"}, admin)
        self.assertFalse(res_empty["ok"])

        # 2. update_code_section rejects ambiguous section_number across chapters
        with patch.object(codification_handlers, "pool") as fake_pool:
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchall.return_value = [(10,), (20,)]
            res_ambig, _ = act(
                "update_code_section", {"section_number": "100.01", "body": "updated"}, admin
            )
        self.assertFalse(res_ambig["ok"])
        self.assertIn("Multiple code sections", res_ambig["error"])

    def test_ai_complaint_and_email_validation(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.permits import spreadsheet_imports as ic

        user = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
        for tool, args, field in (
            ("update_complaint", {"complaint_number": "CMP-2026-0001", "enforcement_stage": "bogus_stage"}, "enforcement stage"),
            ("add_contractor_license", {"business_name": "Acme", "license_number": "L-1", "email": "not-an-email"}, "email"),
            ("update_contractor_license", {"contractor_id": 1, "email": "bad\r\nBcc:evil@example.com"}, "email"),
        ):
            with patch.object(complaints_handlers, "id_by_number", return_value=1):
                out, _ = act(tool, args, user)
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
                # Nothing is stored yet, and an insert answers with the new row.
                res.fetchone.return_value = {"id": 1} if "RETURNING" in str(q) else None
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
            patch.object(ic, "ask_first"),
        ):
            c_res = ic.import_contractors_csv(c_file, user)
            p_res = ic.import_historical_permits_csv(p_file, user)

        self.assertEqual(c_res["imported"], 1)
        self.assertEqual(c_res["skipped"], 1)
        self.assertTrue(any("email" in e.lower() for e in c_res["errors"]))

        self.assertEqual(p_res["imported"], 1)
        self.assertEqual(p_res["skipped"], 1)
        self.assertTrue(any("email" in e.lower() for e in p_res["errors"]))

    def test_ai_tools_block_a_bad_due_date(self):
        with patch.object(billing_tools, "pool") as fake_pool, patch("app.registry.is_module_enabled", return_value=True):
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = row(id=9, bill_type="utility")
            out_due, _ = act(
                "update_bill",
                {"reference_number": "UTIL-1", "due_date": "12/32/2026"},
                {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]},
            )
        self.assertFalse(out_due["ok"])
        self.assertIn("YYYY-MM-DD", out_due["error"])

    def test_write_tool_validation_parity(self):
        staff = {"id": 2, "username": "staff1", "role": "staff"}

        with (
            patch.object(permits_handlers, "find_permit_choice", return_value=(row(id=1, name="Building"), row(id=2, name="Deck"))),
            patch.object(permits_handlers, "find_permit", return_value=row(id=1, permit_number="PRM-1")),
        ):
            for tool, args in (
                ("create_permit", {"applicant_email": "not-an-email"}),
                ("schedule_inspection", {"permit_number": "PRM-1", "scheduled_date": "not-a-date"}),
                ("create_complaint", {"description": "   "}),
            ):
                res, _ = act(tool, args, staff)
                self.assertFalse(res["ok"], tool)

    def test_decide_council_submission_rejects_unrecognized_decision(self):
        user = {"id": 1, "username": "clerk", "role": "staff"}
        with patch("app.modules.agendas.handlers.pool") as fake_pool:
            for bad in ("reject", "deny", "hold", ""):
                res, audit = act(
                    "decide_council_submission", {"submission_id": 5, "decision": bad, "agenda_id": 1}, user
                )
                self.assertFalse(res["ok"])
                self.assertIsNone(audit)
            fake_pool.connection.assert_not_called()

    def test_bill_tools_enforce_dynamic_module_gates(self):
        self.assertEqual(find_tool("record_bill_payment")[0], "")
        self.assertEqual(find_tool("update_bill")[0], "")

        user = {"id": 1, "username": "staff", "role": "staff"}
        with (
            patch.object(billing_tools, "pool") as fake_pool,
            patch("app.registry.is_module_enabled", side_effect=lambda m: m == "utilities"),
        ):
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = row(id=10, bill_type="citation")
            res_pay, _ = act("record_bill_payment", {"reference_number": "CIT-2026-0001", "amount_paid": "25.00"}, user)
        self.assertFalse(res_pay["ok"])
        self.assertIn("citations", res_pay["error"])

        with (
            patch.object(billing_tools, "pool") as fake_pool,
            patch("app.registry.is_module_enabled", side_effect=lambda m: m == "citations"),
        ):
            conn = fake_pool.connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = row(id=11, bill_type="utility")
            res_upd, _ = act(
                "update_bill", {"reference_number": "UTL-2026-0001", "amount_due": "50.00"}, user
            )
        self.assertFalse(res_upd["ok"])
        self.assertIn("utilities", res_upd["error"])


def test_an_item_is_archived_as_public_only_once_its_agenda_is_final(admin_client):
    from tests.support.agendas import finalize, make_agenda
    from tests.support.assistant import agreed, refused

    assert find_tool("archive_item_to_records")[1].closed_in_demo
    agenda = make_agenda(admin_client, "Budget")
    item = {"agenda_id": agenda["id"], "item_id": agenda["items"][0]["id"]}
    assert refused("archive_item_to_records", **item, is_public=True)
    finalize(admin_client, agenda["id"])
    assert agreed("archive_item_to_records", **item, is_public=True)["is_public"] is True
