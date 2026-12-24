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

"""Fees."""

from __future__ import annotations

import pytest

import sys
import unittest
from unittest.mock import MagicMock, patch

from tests.support.paths import REPO
from tests.support.rows import row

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


@pytest.mark.usefixtures("sample_city")
def test_configurable_valuation_brackets(admin_client):
    cat_res = admin_client.get("/api/permits/admin/catalog")
    assert cat_res.status_code == 200
    catalog = cat_res.json()
    settings = catalog["settings"]
    assert isinstance(settings.get("valuation_brackets"), list)
    assert len(settings["valuation_brackets"]) >= 1

    use = catalog["uses"][0]
    created = admin_client.post("/api/permits", json={
        "permit_type_id": use["permit_type_id"],
        "permit_use_id": use["id"],
        "applicant_name": "Bracket Tester",
        "property_address": "100 Main St",
        "accepted_terms": True,
    })
    assert created.status_code == 201, created.text
    permit_id = created.json()["id"]

    # Reject multiple open-ended brackets
    bad = admin_client.put("/api/permits/admin/settings", json={
        **settings,
        "valuation_brackets": [
            {"max_valuation": None, "base_fee": 10, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False},
            {"max_valuation": None, "base_fee": 20, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False},
        ],
    })
    assert bad.status_code == 400

    # Configure MN Stat 326B.153 brackets
    mn_brackets = [
        {"max_valuation": 500, "base_fee": 29.50, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": True},
        {"max_valuation": 2000, "base_fee": 23.50, "excess_over": 500, "rate_per_unit": 3.05, "unit_size": 100, "round_up_fraction": True},
        {"max_valuation": 25000, "base_fee": 69.25, "excess_over": 2000, "rate_per_unit": 14.00, "unit_size": 1000, "round_up_fraction": True},
        {"max_valuation": None, "base_fee": 391.25, "excess_over": 25000, "rate_per_unit": 10.10, "unit_size": 1000, "round_up_fraction": True},
    ]
    saved = admin_client.put("/api/permits/admin/settings", json={
        **settings,
        "valuation_brackets": mn_brackets,
    })
    assert saved.status_code == 200, saved.text
    assert len(saved.json()["valuation_brackets"]) == 4

    # $1,250 -> $23.50 + ceil(750/100) * $3.05 = $23.50 + 8 * $3.05 = $47.90
    calc_1 = admin_client.post(f"/api/permits/{permit_id}/fees/calculate", json={
        "valuation_dollars": 1250,
        "plan_review_pct": 0,
        "add_to_ledger": False,
    })
    assert calc_1.status_code == 200, calc_1.text
    assert calc_1.json()["base_fee_dollars"] == 47.90

    # $10,000 -> $69.25 + 8 * $14.00 = $181.25
    calc_2 = admin_client.post(f"/api/permits/{permit_id}/fees/calculate", json={
        "valuation_dollars": 10000,
        "plan_review_pct": 0,
        "add_to_ledger": False,
    })
    assert calc_2.status_code == 200, calc_2.text
    assert calc_2.json()["base_fee_dollars"] == 181.25


class FeesTests(unittest.TestCase):
    def test_permit_ledger_and_renewals_behavioral(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.permits import fee_routes, renewals as fr
        from fastapi import HTTPException

        # Terminal permit blocked
        class _TerminalPermitConn(_FakeConnBase):
            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = row(status="denied")
                return res

        with self.assertRaises(HTTPException) as ctx:
            fee_routes._lock_mutable_permit(_TerminalPermitConn(), 12)
        self.assertEqual(ctx.exception.status_code, 409)

        # Stripe and paid payment entries immutable
        with self.assertRaises(HTTPException) as ctx:
            fee_routes._require_mutable_fee_entry("payment", "stripe", action="delete")
        self.assertEqual(ctx.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx:
            fee_routes._require_mutable_fee_entry("payment", "check", action="modify")
        self.assertEqual(ctx.exception.status_code, 409)

        # A recorded payment or refund is protected whatever its stored status
        for entry_type in ("payment", "refund"):
            with self.assertRaises(HTTPException) as ctx:
                fee_routes._require_mutable_fee_entry(entry_type, "check", action="delete")
            self.assertEqual(ctx.exception.status_code, 409)

        # Concurrent renewal does not send duplicate email when ON CONFLICT returns None
        class _RenewalRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = q if isinstance(q, str) else q.as_string(None)
                res = MagicMock()
                if "to_regclass" in qs:
                    res.fetchone.return_value = ("municipal_bills",)
                elif 'ON CONFLICT ("reference_number") DO NOTHING RETURNING id' in qs:
                    res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _RenewalRaceConn()
        email_mock = MagicMock()
        sample_item = {
            "category": "business_license",
            "category_label": "Business License / Permit",
            "source_id": 1,
            "reference": "LIC-1",
            "bill_reference": "REN-LIC-1-2026",
            "bill_type": "license",
            "entity_name": "Acme",
            "email": "acme@example.com",
            "address": "1 Main",
            "description": "Renewal",
            "suggested_fee": "100.00",
            "expires_at": "2026-12-31",
            "days_remaining": 10,
            "bill_exists": False,
        }
        with (
            patch.object(fr, "is_module_enabled", return_value=True),
            patch.object(fr, "is_demo_mode", return_value=False),
            patch.object(fr, "pool", fake_pool),
            patch.object(fr, "_collect_upcoming_renewals", return_value=[sample_item]),
            patch.object(fr, "send_direct_email", email_mock),
        ):
            res = fr.run_recurring_renewals(days_ahead=30, send_emails=True)
            self.assertEqual(res["created_bills"], 0)
            self.assertEqual(res["skipped_existing"], 1)
            self.assertEqual(res["emailed"], 0)
            email_mock.assert_not_called()


def _fee_lines(permit):
    return {e["description"]: e["amount_cents"] for e in permit["fee_entries"] if e["entry_type"] == "fee"}


def test_calculator_replaces_the_base_fee_and_earlier_calculations(admin_client):
    created = admin_client.post(
        "/api/permits/admin/types",
        json={"name": "Calculator Priced", "pricing_mode": "fixed_instant", "base_fee_cents": 5000},
    )
    assert created.status_code == 201, created.text
    type_id = created.json()["id"]
    use = admin_client.post("/api/permits/admin/uses", json={"permit_type_id": type_id, "name": "Deck"})
    assert use.status_code == 201, use.text
    permit = admin_client.post("/api/permits", json={
        "permit_type_id": type_id,
        "permit_use_id": use.json()["id"],
        "applicant_name": "Calculator Tester",
        "property_address": "100 Main St",
        "accepted_terms": True,
    }).json()
    pid = permit["id"]
    base_name = f"{permit['permit_type_name']} Base Fee"
    assert base_name in _fee_lines(permit)
    hand_entered = {"entry_type": "fee", "description": "Consultant review", "amount_dollars": 40}
    assert admin_client.post(f"/api/permits/{pid}/fees", json=hand_entered).status_code == 201
    paid = {"entry_type": "payment", "description": "Check", "amount_dollars": permit["fee_entries"][0]["amount_cents"] / 100}
    assert admin_client.post(f"/api/permits/{pid}/fees", json=paid).status_code == 201

    for valuation in (20000, 8000):
        res = admin_client.post(f"/api/permits/{pid}/fees/calculate", json={
            "valuation_dollars": valuation, "plan_review_pct": 65, "add_to_ledger": True,
        })
        assert res.status_code == 200, res.text

    updated = res.json()
    lines = _fee_lines(updated)
    assert base_name not in lines
    assert lines["Consultant review"] == 4000
    calculated = [d for d in lines if d.startswith("Calculated Permit Fee")]
    assert calculated == ["Calculated Permit Fee (Valuation $8,000)"]
    assert len([d for d in lines if d.startswith("Plan Review Fee")]) == 1
    summary = updated["fee_summary"]
    assert summary["fees_assessed_cents"] == sum(lines.values())
    assert summary["balance_due_cents"] == sum(lines.values()) - round(paid["amount_dollars"] * 100)
