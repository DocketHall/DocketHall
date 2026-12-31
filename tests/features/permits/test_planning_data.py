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

"""Planning data."""

from __future__ import annotations

import unittest
from datetime import date

import pytest
from pydantic import ValidationError


class PlanningDataTests(unittest.TestCase):
    def test_validate_jsonb_payload_enforces_size_depth_and_key_caps(self) -> None:
        from app.values.bounded_types import validate_jsonb_payload

        # Valid payload passes
        ok = validate_jsonb_payload({"a": [1, 2, {"b": "ok"}]})
        self.assertEqual(ok["a"][2]["b"], "ok")

        # Oversized payload (> 64 KB) rejected
        with self.assertRaises(ValueError):
            validate_jsonb_payload({"blob": "x" * (65 * 1024)})

        # Excessive nesting depth (> 8) rejected
        nested: dict = {"leaf": 1}
        for _ in range(10):
            nested = {"child": nested}
        with self.assertRaises(ValueError):
            validate_jsonb_payload(nested)

        # Too many top-level keys (> 100) rejected
        too_many_keys = {f"k{i}": i for i in range(101)}
        with self.assertRaises(ValueError):
            validate_jsonb_payload(too_many_keys)

    def test_clean_planning_data_caps_strings_and_abutting_owners(self) -> None:
        from app.modules.permits.review.planning_data import clean_planning_data
        from fastapi import HTTPException

        raw = {
            "zoning_district": "Z" * 500,
            "conditions_of_approval": "C" * 12000,
            "abutting_owners": [
                {"name": "N" * 500, "address": "A" * 1000, "parcel_id": "X" * 500} for _ in range(5)
            ],
        }
        cleaned = clean_planning_data(raw)
        self.assertLessEqual(len(cleaned["zoning_district"]), 200)
        self.assertLessEqual(len(cleaned["conditions_of_approval"]), 10000)
        self.assertEqual(len(cleaned["abutting_owners"]), 5)
        self.assertLessEqual(len(cleaned["abutting_owners"][0]["name"]), 200)
        self.assertLessEqual(len(cleaned["abutting_owners"][0]["address"]), 200)
        self.assertLessEqual(len(cleaned["abutting_owners"][0]["parcel_id"]), 200)

        most = clean_planning_data({"abutting_owners": [{"name": "N"} for _ in range(500)]})
        self.assertEqual(len(most["abutting_owners"]), 500)
        with self.assertRaises(HTTPException) as ctx:
            clean_planning_data({"abutting_owners": [{"name": "N"} for _ in range(501)]})
        self.assertEqual(ctx.exception.status_code, 400)

    def test_bounded_complex_models_reject_oversized_collections(self) -> None:
        from app.modules.agendas.models import AgendaPreferencesIn, ItemPatch, ReorderItemsIn
        from app.ai_assistant.models import AiPendingActionIn
        from app.modules.communications.blog.helpers import PostIn
        from app.modules.communications.forms import FormSubmitIn
        from app.integrations.notification_routing import ModuleNotificationsIn
        from app.modules.permits.models import InspectionIn, PermitCreateIn, PermitTypeIn
        from app.modules.permits.review.workflow_routes import PermitWatchersIn
        from app.registry.module_switches import ModuleToggleIn

        with self.assertRaises(ValidationError):
            PermitCreateIn(permit_type_id=1, custom_data={"big": "x" * (65 * 1024)})
        with self.assertRaises(ValidationError):
            PermitTypeIn(name="Fence", custom_fields=[{"k": "v"}] * 101)
        with self.assertRaises(ValidationError):
            InspectionIn(inspection_type="Final", checklist=[{"item": "a"}] * 201)
        with self.assertRaises(ValidationError):
            AiPendingActionIn(tool="create_task", args={"blob": "x" * (33 * 1024)})
        with self.assertRaises(ValidationError):
            ItemPatch(minutes_roll_call=[{"member": "a"}] * 101)
        with self.assertRaises(ValidationError):
            ReorderItemsIn(item_ids=list(range(501)))
        with self.assertRaises(ValidationError):
            AgendaPreferencesIn(categories=["cat"] * 101)
        with self.assertRaises(ValidationError):
            PostIn(title="News", body="Hello", tags=["t"] * 51)
        with self.assertRaises(ValidationError):
            PermitWatchersIn(user_ids=list(range(101)))
        with self.assertRaises(ValidationError):
            FormSubmitIn(responses={f"f{i}": "v" for i in range(201)})
        with self.assertRaises(ValidationError):
            ModuleNotificationsIn(rules={"r" + str(i): True for i in range(101)})
        with self.assertRaises(ValidationError):
            ModuleToggleIn(enabled=True, features={"f" + str(i): True for i in range(101)})

    def test_finite_float_models_reject_nan_and_inf(self) -> None:
        from app.ai_assistant.models import AiConfigIn
        from app.modules.complaints.models import ComplaintCreateIn
        from app.modules.communications.directory import LocationIn
        from app.payments.late_fees import LateFeeIn
        from app.modules.permits.fees.changes import FeeCalculateIn
        from app.modules.permits.models import FeeEntryIn, ParcelIn
        from app.modules.permits.reports.doli_ledger import LedgerConfigIn
        from app.modules.utilities.rates import UtilitySettingsIn

        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValidationError):
                ParcelIn(parcel_id="123", latitude=bad)
            with self.assertRaises(ValidationError):
                FeeEntryIn(description="Permit fee", amount_dollars=bad)
            with self.assertRaises(ValidationError):
                FeeCalculateIn(valuation_dollars=bad)
            with self.assertRaises(ValidationError):
                LedgerConfigIn(city_fee_split=bad)
            with self.assertRaises(ValidationError):
                AiConfigIn(daily_spend_limit_usd=bad)
            with self.assertRaises(ValidationError):
                UtilitySettingsIn(late_penalty_pct=bad)
            with self.assertRaises(ValidationError):
                ComplaintCreateIn(latitude=bad)
            with self.assertRaises(ValidationError):
                LocationIn(name="City Hall", latitude=bad)
            with self.assertRaises(ValidationError):
                LateFeeIn(bill_type="citation", percent_fee=bad)


@pytest.mark.parametrize(("status", "urgency"), [("issued", "completed"), ("denied", "completed"), ("closed", "completed"), ("revoked", "completed"),
                                               ("withdrawn", "completed"), ("expired", "completed"), ("cancelled", "completed"), ("submitted", "ok")])
def test_the_decision_clock_stops_once_a_permit_is_decided(status, urgency):
    from app.modules.permits.catalog.decision_deadline import DecisionDays, compute_statutory_clock

    clock = compute_statutory_clock({"complete_date": "2026-03-02"}, status, date(2026, 3, 3), DecisionDays(60, 120))
    assert clock["urgency"] == urgency


@pytest.mark.parametrize(("today", "urgency"), [
    (date(2026, 4, 16), "ok"), (date(2026, 4, 17), "warning"), (date(2026, 5, 1), "warning"), (date(2026, 5, 2), "overdue"),
])
def test_the_decision_clock_warns_for_the_last_two_weeks(today, urgency):
    from app.modules.permits.catalog.decision_deadline import DecisionDays, compute_statutory_clock

    # Sixty days after March 2 is May 1.
    assert compute_statutory_clock({"complete_date": "2026-03-02"}, "submitted", today, DecisionDays(60, 120))["urgency"] == urgency


@pytest.mark.parametrize("given", [{}, {"abutting_owners": None}, {"abutting_owners": "Pat Lee"}])
def test_planning_data_without_a_list_of_neighbors_has_an_empty_one(given):
    from app.modules.permits.review.planning_data import clean_planning_data

    assert clean_planning_data(given)["abutting_owners"] == []
