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

"""Compliance programs."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from tests.support.paths import REPO
from tests.support.payments import ok, sql

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


@pytest.mark.parametrize(("result", "status", "next_due"), [("passed", "active", 365), ("failed", "non_compliant", 30)])
def test_the_assistant_records_an_inspection_like_staff_do(admin_client, result, status, next_due):
    from app.ai_assistant.rest_actions import run_rest_action

    program = ok(admin_client.post("/api/permits/compliance-programs", json={"property_address": "1 Main St"}), 201)["id"]
    done, _ = run_rest_action("record_compliance_inspection", {"program_id": program, "result": result}, {"id": 1, "username": "admin"})
    assert done["ok"], done
    row = sql("SELECT last_result, status, next_inspection_date::date - last_inspected_date::date, certificate_number <> '' "
              "FROM recurring_compliance_programs WHERE id = %s", program)
    assert row[:2] == (result, status) and abs(row[2] - next_due) <= 1 and row[3] == (result == "passed")
    assert sql("SELECT summary FROM core_audit_log WHERE action = 'permits.compliance_inspect' AND target_id = %s",
               str(program)) == (f"Program #{program} -> {result}",)


class ComplianceProgramsTests(unittest.TestCase):
    def test_record_compliance_inspection_rejects_an_unknown_result(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant import rest_actions
        from app.permits import compliance

        with patch.object(compliance, "pool") as fake_pool:
            res, action = rest_actions.run_rest_action(
                "record_compliance_inspection", {"program_id": 7, "result": "bogus_status"}, {"id": 1, "username": "admin"}
            )
        self.assertFalse(res["ok"])
        self.assertIsNone(action)
        fake_pool.connection.assert_not_called()

    def test_compliance_program_bounds(self):
        from app.permits.models import ComplianceProgramIn, ComplianceProgramPatch

        for kwargs in (
            {"property_address": "1 Main St", "cycle_months": 0},
            {"property_address": "1 Main St", "cycle_months": 601},
            {"property_address": "1 Main St", "unit_count": 0},
            {"property_address": "1 Main St", "unit_count": 100_001},
        ):
            with self.assertRaises(ValidationError):
                ComplianceProgramIn(**kwargs)

        for kwargs in ({"cycle_months": 601}, {"unit_count": 100_001}):
            with self.assertRaises(ValidationError):
                ComplianceProgramPatch(**kwargs)
