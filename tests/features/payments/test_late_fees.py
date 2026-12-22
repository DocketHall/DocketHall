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

"""Late fees."""

from __future__ import annotations

import ast
import sys
import unittest
import uuid
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from app import payments, utilities
from app.db import pool
from app.payments import bills as bills_mod
from app.payments import schema as payments_schema
from fastapi import HTTPException

from tests.support.paths import REPO


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _get_bill(client, bill_id: int) -> dict:
    with pool.connection() as conn:
        ref = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()[0]
    return next(b for b in client.get("/api/payments/bills", params={"q": ref}).json() if b["id"] == bill_id)

def _create_account(client, number: str, **over) -> dict:
    res = client.post(
        "/api/utilities/accounts",
        json={"account_number": number, "customer_name": "Water Customer", "service_address": f"{number} Main St", **over},
    )
    assert res.status_code == 201, res.text
    return res.json()

def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    res = client.post("/api/payments/bills", json=body)
    assert res.status_code == 201, res.text
    return res.json()

def _days_ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()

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

REPO_ROOT_2 = REPO

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_2 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")

ROOT = REPO


def test_us_style_due_dates_are_normalised_and_get_late_fees(admin_client):
    number = f"CSV-{_uid()}"
    overdue = date.today() - timedelta(days=40)
    csv_text = (
        "account_number,customer_name,due_date,previous_balance\n"
        f"{number}-A,Ann Able,{overdue:%m/%d/%Y},100.00\n"
        f"{number}-B,Bob Baker,{overdue.month}/{overdue.day}/{overdue:%y},100.00\n"
        f"{number}-C,Cy Cole,13/45/2026,100.00\n"
    )
    res = admin_client.post("/api/utilities/import-csv", files={"file": ("u.csv", csv_text, "text/csv")})
    assert res.status_code == 201, res.text
    data = res.json()
    assert [b["due_date"] for b in data["bills"]] == [overdue.isoformat()] * 2
    assert [(e["row"], e["account_number"]) for e in data["errors"]] == [(4, f"{number}-C")]

    assert admin_client.post("/api/utilities/apply-late-fees?send_emails=false").status_code == 200
    assert all(_get_bill(admin_client, b["id"])["late_fee_applied"] for b in data["bills"])


def test_generate_bill_rejects_an_unreadable_due_date(admin_client):
    acct = _create_account(admin_client, f"GEN-{_uid()}")
    body = {"account_id": acct["id"], "line_items_override": [{"label": "Water", "amount": "20.00"}]}
    assert admin_client.post("/api/utilities/generate-bill", json={**body, "due_date": "soon"}).status_code == 400
    res = admin_client.post("/api/utilities/generate-bill", json={**body, "due_date": "1/5/2027"})
    assert res.json()["due_date"] == "2027-01-05"


def test_existing_bills_with_us_style_due_dates_are_repaired(admin_client):
    good, bad = _create_bill(admin_client), _create_bill(admin_client)
    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET due_date = '1/5/2027' WHERE id = %s", (good["id"],))
        conn.execute("UPDATE municipal_bills SET due_date = '13/45/2027' WHERE id = %s", (bad["id"],))
        payments_schema._backfill_due_dates(conn)
    assert _get_bill(admin_client, good["id"])["due_date"] == "2027-01-05"
    assert _get_bill(admin_client, bad["id"])["due_date"] == "13/45/2027"


def test_late_fees_charge_only_the_requested_bill_type_and_can_be_previewed(admin_client):
    due = _days_ago(5)
    citation = _create_bill(admin_client, due_date=due)
    others = [_create_bill(admin_client, bill_type=t, due_date=due) for t in ("utility", "license", "misc")]
    url = "/api/payments/bills/apply-late-fees"

    assert admin_client.post(url, json={"flat_fee": "10.00"}).status_code == 422

    preview = admin_client.post(url, json={"bill_type": "citation", "flat_fee": "10.00", "dry_run": True}).json()
    assert preview["applied"] >= 1
    assert preview["fee_total_cents"] == preview["applied"] * 1000
    assert _get_bill(admin_client, citation["id"])["amount_due"] == "$100.00"

    applied = admin_client.post(url, json={"bill_type": "citation", "flat_fee": "10.00"}).json()
    assert applied["applied"] == preview["applied"]
    assert _get_bill(admin_client, citation["id"])["amount_due"] == "$110.00"
    assert {_get_bill(admin_client, b["id"])["amount_due"] for b in others} == {"$100.00"}


def test_contested_citations_get_no_late_fee_or_overdue_notice(admin_client, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr("app.integrations.send_direct_email", lambda _to, subject, *_a, **_k: sent.append(subject))
    monkeypatch.setattr(bills_mod, "is_module_enabled", lambda _m: True)
    due = _days_ago(60)
    contested = _create_bill(admin_client, due_date=due, payer_email="a@example.com")
    plain = _create_bill(admin_client, due_date=due, payer_email="b@example.com")
    admin_client.patch(f"/api/payments/bills/{contested['id']}", json={"dispute_status": "contested"})
    cfg = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", "delinquency_notice_days": 7, "send_emails": True}
    assert admin_client.put("/api/payments/automation-settings", json=cfg).status_code == 200
    try:
        payments.run_daily_late_fees_and_delinquency()
        assert not any(contested["reference_number"] in s for s in sent)
        assert _get_bill(admin_client, contested["id"])["amount_due"] == "$100.00"
        assert _get_bill(admin_client, plain["id"])["amount_due"] == "$115.00"

        def reminders():
            return sum("Delinquency" in s and plain["reference_number"] in s for s in sent)

        assert reminders() == 1
        with pool.connection() as conn:
            for days, expected in ((1, 1), (bills_mod.DELINQUENCY_NOTICE_REPEAT_DAYS, 2)):
                conn.execute(
                    "UPDATE municipal_bills SET statement_meta = statement_meta || jsonb_build_object('last_delinquency_notice_date', %s::text) WHERE id = %s",
                    (_days_ago(days + (days > 1)), plain["id"]),
                )
                conn.commit()
                payments.run_daily_late_fees_and_delinquency()
                assert reminders() == expected
    finally:
        admin_client.put("/api/payments/automation-settings", json={**cfg, "auto_late_fees_enabled": False})


def test_flat_plus_percentage_late_fee_is_kept_and_charged(admin_client):
    before = admin_client.get("/api/utilities/settings").json()
    try:
        saved = admin_client.put(
            "/api/utilities/settings",
            json={"late_fee_mode": "both", "late_fee_flat": 15, "late_penalty_pct": 5, "late_fee_grace_days": 0},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["late_fee_mode"] == "both"
        assert saved.json()["water_rate_per_unit"] == before["water_rate_per_unit"]  # omitted fields are kept
        assert admin_client.put("/api/utilities/settings", json={"late_fee_mode": "weekly"}).status_code == 422

        acct = _create_account(admin_client, f"BOTH-{_uid()}")
        bill = admin_client.post(
            "/api/utilities/generate-bill",
            json={"account_id": acct["id"], "due_date": _days_ago(3), "line_items_override": [{"label": "Water", "amount": "100.00"}]},
        ).json()
        assert bill["statement_meta"]["after_due_date_amount"] == "$120.00"
        preview = admin_client.post("/api/utilities/apply-late-fees?dry_run=true").json()
        assert preview["applied"] >= 1
        assert _get_bill(admin_client, bill["id"])["amount_due"] == "$100.00"
        admin_client.post("/api/utilities/apply-late-fees?send_emails=false")
        assert _get_bill(admin_client, bill["id"])["amount_due"] == "$120.00"
    finally:
        admin_client.put("/api/utilities/settings", json=before)


def test_late_fee_label_describes_the_city_rule():
    assert utilities._late_fee_label({"late_fee_mode": "both", "late_fee_flat": 15, "late_penalty_pct": 10}) == (
        "$15.00 + 10% late payment penalty"
    )


class LateFeesTests(unittest.TestCase):
    def test_apply_late_fees_impl_rejects_none_and_utility_endpoint_scopes_to_utility(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app import utilities
        from app.payments import bills

        class _BoomConn(_FakeConnBase):
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried when allowed_bill_types is None")

        with self.assertRaises(ValueError):
            bills._apply_late_fees_impl(_BoomConn(), flat_cents=500, pct=0.0, allowed_bill_types=None)

        executed: list[tuple[str, tuple]] = []

        class _SettingsAndBillsConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = q.as_string(None) if hasattr(q, "as_string") else str(q)
                executed.append((s, tuple(params) if isinstance(params, (list, tuple)) else (params,)))
                res = MagicMock()
                if "FROM utility_billing_settings" in s:
                    # 28 columns matching _SETTINGS_COLS
                    res.fetchone.return_value = (
                        "City Water", "", "", "", "", "", "", "", "", "", "",
                        "flat", 0.0, 10.0, 0, 0.0, 11, 0.0, "",
                        0.0, 1000.0, 0.0, [], 0.0, 1000.0, 0.0, [], "4000-UTIL",
                    )
                else:
                    res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _SettingsAndBillsConn()

        with patch.object(utilities, "pool", fake_pool):
            out = utilities.apply_utility_late_fees(
                request=MagicMock(),
                send_emails=False,
                user={"username": "util_clerk"},
            )
        self.assertEqual(out["applied"], 0)
        bill_queries = [(s, p) for s, p in executed if "FROM municipal_bills" in s]
        self.assertEqual(len(bill_queries), 1)
        self.assertIn("bill_type = ANY(%s)", bill_queries[0][0])
        self.assertEqual(bill_queries[0][1][1], ["utility"])

    def test_apply_late_fees_skips_when_atomic_update_returns_none(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.payments import bills

        class _LateFeeRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = str(q)
                res = MagicMock()
                if "FOR UPDATE SKIP LOCKED" in qs:
                    res.fetchall.return_value = [(
                        1, "UTIL-1", "utility", "1001", "Jane", "j@example.com",
                        "1 Main", "Water", "$100.00", "2020-01-01", "unpaid", None,
                        "", "", "", "clerk", None, None, [], "", False, "", "",
                        "4000", {}, "", "", "", None,
                    )]
                elif "UPDATE municipal_bills SET amount_due" in qs:
                    res.fetchone.return_value = None  # raced with another worker
                return res

        email_mock = MagicMock()
        deferred_emails: list[tuple[str, str, str]] = []
        with patch("app.integrations.send_direct_email", email_mock):
            applied, emailed = bills._apply_late_fees_impl(
                _LateFeeRaceConn(),
                flat_cents=1000,
                pct=0.0,
                send_emails=True,
                actor="clerk",
                allowed_bill_types={"utility"},
                deferred_emails=deferred_emails,
            )
        self.assertEqual(applied, 0)
        self.assertEqual(emailed, 0)
        self.assertEqual(deferred_emails, [])
        email_mock.assert_not_called()

    def test_delinquency_dispatch_and_stripe_routes_static(self):
        delinq_src = _func_source("api/app/payments/bills.py", "run_daily_late_fees_and_delinquency")
        self.assertIn("FOR UPDATE SKIP LOCKED", delinq_src)
        self.assertIn("last_delinquency_notice_date", delinq_src)
        self.assertIn("RETURNING id", delinq_src)
        self.assertIn("pending_delinq_emails", delinq_src)

        stripe_full = (REPO_ROOT_2 / "api/app/payments/stripe_routes.py").read_text(encoding="utf-8")
        self.assertIn('"closed"', stripe_full)
        self.assertIn("'closed'", stripe_full)

        cfg_src = _func_source("api/app/payments/stripe_routes.py", "update_stripe_config")
        self.assertIn("record_audit(", cfg_src)
        self.assertIn("integrations.stripe_update", cfg_src)

        mark_src = _func_source("api/app/payments/stripe_routes.py", "_mark_item_paid")
        self.assertIn("paid_amount_cents", mark_src)

        verify_src = _func_source("api/app/payments/stripe_routes.py", "verify_checkout_session")
        self.assertIn("_settle_captured_payment(", verify_src)
        self.assertIn("int(raw_total)", verify_src)

        wh_src = _func_source("api/app/payments/stripe_routes.py", "stripe_webhook")
        self.assertIn("_settle_captured_payment(", wh_src)
        self.assertIn("int(raw_total)", wh_src)

        settle_src = _func_source("api/app/payments/stripe_routes.py", "_settle_captured_payment")
        self.assertIn("conn.transaction()", settle_src)
        self.assertIn("paid_amount_cents=amount_cents", settle_src)

    def test_apply_utility_late_fees_dispatches_email_after_pool_exit(self):
        from app import integrations, utilities

        state = {"in_conn": False}
        fake_conn = MagicMock()

        def _exec(q, params=None):
            res = MagicMock()
            if "FROM utility_billing_settings" in str(q):
                res.fetchone.return_value = ("flat", 10.0, 0.0, 5, 100.0, 25.0)
            return res

        fake_conn.execute.side_effect = _exec

        @contextmanager
        def _fake_pool():
            state["in_conn"] = True
            try:
                yield fake_conn
            finally:
                state["in_conn"] = False

        def _fake_apply_impl(conn, **kwargs):
            self.assertIsNotNone(kwargs.get("deferred_emails"))
            kwargs["deferred_emails"].append(("r@example.com", "Subj", "Body"))
            return 1, 1

        def _fake_send(*args, **kwargs):
            self.assertFalse(state["in_conn"], "send_direct_email must not run while pool.connection() is held")

        with (
            patch.object(utilities.pool, "connection", side_effect=_fake_pool),
            patch.object(
                utilities,
                "_row_to_settings",
                return_value={"late_fee_mode": "flat", "late_fee_flat": 10.0, "late_penalty_pct": 0.0, "late_fee_grace_days": 5},
            ),
            patch("app.payments.bills._apply_late_fees_impl", side_effect=_fake_apply_impl),
            patch.object(integrations, "send_direct_email", side_effect=_fake_send) as mock_send,
        ):
            res = utilities.apply_utility_late_fees(MagicMock(), send_emails=True, user={"username": "staff"})
        self.assertEqual(res["applied"], 1)
        mock_send.assert_called_once()

    def test_bills_due_date_validation_and_rolled_over_refund_guard(self):
        from app.payments.bills import _validate_optional_iso_date

        self.assertEqual(_validate_optional_iso_date(""), "")
        self.assertEqual(_validate_optional_iso_date("2026-12-15"), "2026-12-15")
        for bad in ("12/15/2026", "2026-02-30", "next friday"):
            with self.assertRaises(HTTPException) as ctx:
                _validate_optional_iso_date(bad)
            self.assertEqual(ctx.exception.status_code, 400)

        bills_src = (ROOT / "api" / "app" / "payments" / "bills.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(bills_src.count("due_date ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$'"), 2)
        self.assertIn('if cur_status == "rolled_over":', bills_src)

    def test_decimal_helper_rejects_non_finite_and_models_validate_lists(self):
        from app.utilities import GenerateBillIn, UtilitySettingsIn, _d

        self.assertEqual(_d("NaN"), Decimal("0"))
        self.assertEqual(_d("sNaN"), Decimal("0"))
        self.assertEqual(_d("Infinity"), Decimal("0"))
        self.assertEqual(_d("-Infinity"), Decimal("0"))
        self.assertEqual(_d("12.34"), Decimal("12.34"))

        with self.assertRaises(ValueError):
            UtilitySettingsIn(water_tiers=[{"up_to": 1000, "rate": -1.0}])
        with self.assertRaises(ValueError):
            UtilitySettingsIn(water_tiers=[{"up_to": 1000, "rate": float("nan")}])
        with self.assertRaises(ValueError):
            UtilitySettingsIn(fixed_charges=[{"label": "", "amount": 5.0}])
        with self.assertRaises(ValueError):
            GenerateBillIn(line_items_override=[{"label": "Bad", "amount": "NaN"}])
        with self.assertRaises(ValueError):
            GenerateBillIn(line_items_override=[{"label": "Bad", "amount": float("inf")}])

        ok = GenerateBillIn(line_items_override=[{"label": "Water", "amount": "$25.00"}])
        self.assertEqual(ok.line_items_override[0].label, "Water")
