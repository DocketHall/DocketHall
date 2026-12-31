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

import sys
import unittest
import uuid
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from app import payments
from app.modules.utilities import rates as utility_rates
from app.db import pool
from app.payments import late_fees
from fastapi import HTTPException
from pydantic import ValidationError
import pytest

from tests.support.days import day
from tests.support.paths import REPO
from app.payments.bills import _BILL_COLS
from app.modules.utilities.common import _SETTINGS_COLS
from tests.support.questions import agree, question as asked
from tests.support.rows import row
from tests.support.payments import post_bill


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
    return post_bill(client, body)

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



def test_us_style_due_dates_are_normalised_and_get_late_fees(admin_client):
    number = f"CSV-{_uid()}"
    overdue = date.today() - timedelta(days=40)
    csv_text = (
        "account_number,customer_name,due_date,previous_balance\n"
        f"{number}-A,Ann Able,{overdue:%m/%d/%Y},100.00\n"
        f"{number}-B,Bob Baker,{overdue.month}/{overdue.day}/{overdue:%y},100.00\n"
        f"{number}-C,Cy Cole,13/45/2026,100.00\n"
    )
    res = agree(admin_client, "POST", "/api/utilities/import-csv", files={"file": ("u.csv", csv_text, "text/csv")})
    assert res.status_code == 201, res.text
    data = res.json()
    assert [b["due_date"] for b in data["bills"]] == [overdue.isoformat()] * 2
    assert [(e["row"], e["account_number"]) for e in data["errors"]] == [(4, f"{number}-C")]

    assert agree(admin_client, "POST", "/api/utilities/apply-late-fees?send_emails=false").status_code == 200
    assert all(_get_bill(admin_client, b["id"])["late_fee_applied"] for b in data["bills"])


def test_generate_bill_rejects_an_unreadable_due_date(admin_client):
    acct = _create_account(admin_client, f"GEN-{_uid()}")
    body = {"account_id": acct["id"], "line_items_override": [{"label": "Water", "amount": "20.00"}]}
    assert agree(admin_client, "POST", "/api/utilities/generate-bill", json={**body, "due_date": "soon"}).status_code == 400
    res = agree(admin_client, "POST", "/api/utilities/generate-bill", json={**body, "due_date": "1/5/2027"})
    assert res.json()["due_date"] == "2027-01-05"


def test_late_fees_charge_only_the_requested_bill_type_and_only_when_staff_agree(admin_client):
    due = day(-5)
    citation = _create_bill(admin_client, due_date=due)
    others = [_create_bill(admin_client, bill_type=t, due_date=due) for t in ("utility", "license", "misc")]
    url = "/api/payments/bills/apply-late-fees"

    assert admin_client.post(url, json={"flat_fee": "10.00"}).status_code == 422

    body = {"bill_type": "citation", "flat_fee": "10.00"}
    charge = asked(admin_client.post(url, json=body))["because"][0]
    assert _get_bill(admin_client, citation["id"])["amount_due"] == "$100.00"

    count = agree(admin_client, "POST", url, json=body).json()["applied"]
    assert count >= 1 and charge.startswith(f"This adds late fees of ${count * 10}.00 in total to {count} overdue bill")
    assert _get_bill(admin_client, citation["id"])["amount_due"] == "$110.00"
    assert {_get_bill(admin_client, b["id"])["amount_due"] for b in others} == {"$100.00"}


def test_contested_citations_get_no_late_fee_or_overdue_notice(admin_client, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda _to, subject, *_a, **_k: sent.append(subject) or 1)
    monkeypatch.setattr(late_fees, "is_module_enabled", lambda _m: True)
    due = day(-60)
    contested = _create_bill(admin_client, due_date=due, payer_email="a@example.com")
    plain = _create_bill(admin_client, due_date=due, payer_email="b@example.com")
    admin_client.patch(f"/api/payments/bills/{contested['id']}", json={"dispute_status": "contested"})
    sent.clear()  # entering the bills emailed them
    cfg = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", "delinquency_notice_days": 7, "send_emails": True}
    assert agree(admin_client, "PUT", "/api/payments/automation-settings", json=cfg).status_code == 200
    try:
        payments.run_daily_late_fees_and_delinquency()
        assert not any(contested["reference_number"] in s for s in sent)
        assert _get_bill(admin_client, contested["id"])["amount_due"] == "$100.00"
        assert _get_bill(admin_client, plain["id"])["amount_due"] == "$115.00"

        def reminders():
            return sum("Delinquency" in s and plain["reference_number"] in s for s in sent)

        assert reminders() == 0  # the late fee notice sent that day counts as the reminder
        with pool.connection() as conn:
            for days, expected in ((1, 0), (late_fees.DELINQUENCY_NOTICE_REPEAT_DAYS, 1)):
                conn.execute(
                    "UPDATE municipal_bills SET statement_meta = statement_meta || jsonb_build_object('last_delinquency_notice_date', %s::text) WHERE id = %s",
                    (day(-days - (days > 1)), plain["id"]),
                )
                conn.commit()
                payments.run_daily_late_fees_and_delinquency()
                assert reminders() == expected
    finally:
        agree(admin_client, "PUT", "/api/payments/automation-settings", json={**cfg, "auto_late_fees_enabled": False})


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
        bill = agree(admin_client, "POST", "/api/utilities/generate-bill",
            json={"account_id": acct["id"], "due_date": day(-3), "line_items_override": [{"label": "Water", "amount": "100.00"}]},
        ).json()
        assert bill["statement_meta"]["after_due_date_amount"] == "$120.00"
        asked(admin_client.post("/api/utilities/apply-late-fees"))
        assert _get_bill(admin_client, bill["id"])["amount_due"] == "$100.00"
        agree(admin_client, "POST", "/api/utilities/apply-late-fees?send_emails=false")
        assert _get_bill(admin_client, bill["id"])["amount_due"] == "$120.00"
    finally:
        admin_client.put("/api/utilities/settings", json=before)


def test_late_fee_label_describes_the_city_rule():
    assert utility_rates.late_fee_label({"late_fee_mode": "both", "late_fee_flat": 15, "late_penalty_pct": 10}) == (
        "$15.00 + 10% late payment penalty"
    )


@pytest.mark.parametrize("mode", ["pct", "weekly"])
def test_only_the_modes_that_are_stored_can_be_saved(mode):
    with pytest.raises(ValidationError, match="percent, flat or both"):
        utility_rates.UtilitySettingsIn(late_fee_mode=mode)
    assert utility_rates.UtilitySettingsIn(late_fee_mode=" ").late_fee_mode == "percent"


class LateFeesTests(unittest.TestCase):
    def test_apply_late_fees_impl_rejects_none_and_utility_endpoint_scopes_to_utility(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.utilities import billing as utility_billing
        from app.payments import late_fees

        class _BoomConn(_FakeConnBase):
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried when allowed_bill_types is None")

        with self.assertRaises(ValueError):
            late_fees.apply_late_fees_impl(_BoomConn(), flat_cents=500, pct=0.0, send_emails=False, allowed_bill_types=None)

        executed: list[tuple[str, tuple]] = []

        class _SettingsAndBillsConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = q.as_string(None) if hasattr(q, "as_string") else str(q)
                executed.append((s, tuple(params) if isinstance(params, (list, tuple)) else (params,)))
                res = MagicMock()
                if "FROM utility_billing_settings" in s:
                    columns = dict.fromkeys(_SETTINGS_COLS.split(", "))
                    res.fetchone.return_value = row(**{**columns, "late_fee_mode": "flat", "late_fee_flat": 10.0})
                else:
                    res.fetchall.return_value = []
                    res.fetchone.return_value = row(n=0)
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _SettingsAndBillsConn()

        with patch.object(utility_billing, "pool", fake_pool), patch("app.mail.is_set_up", return_value=False):
            out = utility_billing.apply_utility_late_fees(
                send_emails=False,
                user={"username": "util_clerk"},
            )
        self.assertEqual(out["applied"], 0)
        bill_queries = [(s, p) for s, p in executed if "FROM municipal_bills" in s]
        self.assertTrue(bill_queries)
        for query, params in bill_queries:
            self.assertIn("bill_type = ANY(%s)", query)
            self.assertEqual(params[1], ["utility"])

    def test_apply_late_fees_skips_when_atomic_update_returns_none(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.payments import late_fees

        class _LateFeeRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = str(q)
                res = MagicMock()
                if "FOR UPDATE SKIP LOCKED" in qs:
                    columns = dict.fromkeys(_BILL_COLS.split(", "))
                    res.fetchall.return_value = [row(**{
                        **columns, "id": 1, "reference_number": "UTIL-1", "bill_type": "utility",
                        "account_number": "1001", "payer_name": "Jane", "payer_email": "j@example.com",
                        "amount_due_cents": 10000, "due_date": "2020-01-01", "line_items": [], "amount_paid_cents": None,
                    })]
                elif "UPDATE municipal_bills SET amount_due_cents" in qs:
                    res.fetchone.return_value = None  # raced with another worker
                return res

        email_mock = MagicMock()
        deferred_emails: list[tuple[str, str, str]] = []
        with patch("app.mail.send_direct_email", email_mock), patch("app.mail.is_set_up", return_value=True):
            applied = late_fees.apply_late_fees_impl(
                _LateFeeRaceConn(),
                flat_cents=1000,
                pct=0.0,
                send_emails=True,
                actor="clerk",
                allowed_bill_types={"utility"},
                deferred_emails=deferred_emails,
            )
        self.assertEqual(applied, 0)
        self.assertEqual(deferred_emails, [])
        email_mock.assert_not_called()

    def test_apply_utility_late_fees_saves_email_with_the_fees(self):
        from app import mail
        from app.modules.utilities import billing as utility_billing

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

        def _fake_apply_impl(conn, *_rule, **kwargs):
            self.assertIsNotNone(kwargs.get("deferred_emails"))
            kwargs["deferred_emails"].append(("r@example.com", "Subj", "Body", 1, "UTIL-1"))
            return 1

        def _fake_send(*args, **kwargs):
            self.assertTrue(state["in_conn"])
            self.assertIs(kwargs.get("conn"), fake_conn, "the message must be saved in the fees' transaction")

        with (
            patch.object(utility_billing.pool, "connection", side_effect=_fake_pool),
            patch.object(
                utility_billing,
                "row_to_settings",
                return_value={"late_fee_mode": "flat", "late_fee_flat": 10.0, "late_penalty_pct": 0.0, "late_fee_grace_days": 5},
            ),
            patch("app.payments.late_fees._plan"),
            patch("app.payments.late_fees._ask_to_charge"),
            patch("app.payments.late_fees.apply_late_fees_impl", side_effect=_fake_apply_impl),
            patch.object(mail, "send_direct_email", side_effect=_fake_send) as mock_send,
        ):
            res = utility_billing.apply_utility_late_fees(send_emails=True, user={"username": "staff"})
        self.assertEqual(res["applied"], 1)
        mock_send.assert_called_once()

    def test_a_due_date_must_be_a_real_date(self):
        from app.payments.bill_fields import read_due_date

        self.assertIsNone(read_due_date(""))
        for typed in ("2026-12-15", "12/15/2026"):
            self.assertEqual(read_due_date(typed), date(2026, 12, 15))
        for bad in ("13/15/2026", "2026-02-30", "next friday"):
            with self.assertRaises(HTTPException) as ctx:
                read_due_date(bad)
            self.assertEqual(ctx.exception.status_code, 400)

    def test_decimal_helper_rejects_non_finite_and_models_validate_lists(self):
        from app.modules.utilities.billing import GenerateBillIn
        from app.modules.utilities.rates import UtilitySettingsIn
        from app.modules.utilities.common import to_decimal

        self.assertEqual(to_decimal("NaN"), Decimal("0"))
        self.assertEqual(to_decimal("sNaN"), Decimal("0"))
        self.assertEqual(to_decimal("Infinity"), Decimal("0"))
        self.assertEqual(to_decimal("-Infinity"), Decimal("0"))
        self.assertEqual(to_decimal("12.34"), Decimal("12.34"))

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


@pytest.mark.parametrize(("url", "body"), [
    ("/api/payments/automation-settings", {}),
    ("/api/payments/bills/apply-late-fees", {"bill_type": "citation"}),
])
def test_a_flat_late_fee_has_an_upper_limit(admin_client, url, body):
    send = admin_client.put if url.endswith("settings") else admin_client.post
    res = send(url, json={**body, "flat_fee": "$1,000,000.01"})
    assert res.status_code in (400, 422) and "cannot be more than $1,000,000" in res.text
    assert send(url, json={**body, "flat_fee": "$1,000,000"}).status_code == 200
