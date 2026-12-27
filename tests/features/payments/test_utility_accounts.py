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

"""Utility accounts."""

from __future__ import annotations

import os
import sys
import threading
import unittest
import uuid
from unittest.mock import MagicMock, patch

from app import registry
from app.crypto import encrypt_secret
from app.db import pool
from app.payments import bills as bills_mod

from tests.support.questions import agree
from tests.support.paths import REPO
from app.payments.bills import _BILL_COLS
from tests.support.rows import row
from tests.support.payments import post_bill


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    return post_bill(client, body)

def _create_account(client, number: str, **over) -> dict:
    res = client.post(
        "/api/utilities/accounts",
        json={"account_number": number, "customer_name": "Water Customer", "service_address": f"{number} Main St", **over},
    )
    assert res.status_code == 201, res.text
    return res.json()

def _balance(number: str) -> float:
    with pool.connection() as conn:
        return float(
            conn.execute("SELECT previous_balance FROM utility_accounts WHERE account_number = %s", (number,)).fetchone()[0]
        )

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


def test_manual_utility_charge_is_carried_into_the_next_statement(admin_client):
    number = f"MAN-{_uid()}"
    acct = _create_account(admin_client, number, previous_balance=75.0)
    _create_bill(admin_client, bill_type="utility", account_number=number.lower(), amount_due="$25.00")
    assert _balance(number) == 100.0  # the opening balance is kept
    nxt = agree(admin_client, "POST", "/api/utilities/generate-bill",
        json={"account_id": acct["id"], "line_items_override": [{"label": "Water", "amount": "50.00"}]},
    )
    assert nxt.json()["amount_due"] == "$150.00"


def test_moving_a_bill_to_another_account_updates_both_balances(admin_client):
    first, second = f"MV1-{_uid()}", f"MV2-{_uid()}"
    _create_account(admin_client, first)
    _create_account(admin_client, second)
    bill = _create_bill(admin_client, bill_type="utility", account_number=first)
    admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"account_number": second})
    assert (_balance(first), _balance(second)) == (0.0, 100.0)


def test_a_bill_can_be_paid_without_the_module_that_keeps_its_account(admin_client, monkeypatch):
    number = f"GONE-{_uid()}"
    _create_account(admin_client, number)
    bill = _create_bill(admin_client, bill_type="utility", account_number=number)
    before = _balance(number)
    monkeypatch.delitem(registry._REGISTERED, "utilities")
    with pool.connection() as conn, conn.transaction():
        paid, _ = bills_mod.apply_bill_payment(conn, bill["id"], 10000, "check", "", "admin")
    assert paid["payment_status"] == "paid"
    assert _balance(number) == before == 100.0  # payments leaves the module's table alone


def test_concurrent_payments_on_one_account_leave_the_right_balance(admin_client):
    number = f"RACE-{_uid()}"
    _create_account(admin_client, number)
    ids = [_create_bill(admin_client, bill_type="utility", account_number=number)["id"] for _ in range(2)]
    second_done = threading.Event()

    def pay_second():
        with pool.connection() as conn, conn.transaction():
            bills_mod.apply_bill_payment(conn, ids[1], 10000, "check", "", "admin")
        second_done.set()

    with pool.connection() as conn, conn.transaction():
        bills_mod.apply_bill_payment(conn, ids[0], 10000, "check", "", "admin")
        worker = threading.Thread(target=pay_second)
        worker.start()
        assert not second_done.wait(0.5)  # waits for the account instead of summing stale bills
    worker.join(10)
    assert _balance(number) == 0.0


def test_certified_roll_can_still_be_exported(admin_client):
    number = f"TAX-{_uid()}"
    _create_account(admin_client, number, previous_balance=140.0, parcel_id="PAR-7")
    before = admin_client.get("/api/utilities/settings").json()
    admin_client.put("/api/utilities/settings", json={"tax_cert_min_balance": 0, "tax_cert_admin_fee": 25})
    year = 2031
    try:
        assert number in admin_client.get(f"/api/utilities/tax-certification.csv?year={year}").text
        assert agree(admin_client, "POST", f"/api/utilities/tax-certification/certify?year={year}").status_code == 200
        # The certified amounts do not move when the fee setting changes later.
        admin_client.put("/api/utilities/settings", json={"tax_cert_admin_fee": 99})

        line = next(
            row for row in admin_client.get(f"/api/utilities/tax-certification.csv?year={year}").text.splitlines() if number in row
        )
        assert line.endswith("140.00,25.00,165.00")
        assert "PAR-7" in line
        assert number not in admin_client.get(f"/api/utilities/tax-certification.csv?year={year}&roll=pending").text
        assert admin_client.get(f"/api/utilities/tax-certification.pdf?year={year}").status_code == 200
        roll = admin_client.get(f"/api/utilities/tax-certification?year={year}").json()
        assert roll["certified_count"] >= 1
        assert number not in [i["account_number"] for i in roll["items"]]
        with_certified = admin_client.get(f"/api/utilities/tax-certification?year={year}&include_certified=true").json()
        assert number in [i["account_number"] for i in with_certified["items"]]
    finally:
        admin_client.put("/api/utilities/settings", json=before)


def test_approving_an_application_explains_the_prior_balance(admin_client):
    number, address = f"PRI-{_uid()}", f"{_uid()} Oak St"
    _create_account(admin_client, number, service_address=address, previous_balance=30.0)
    pending = _create_account(admin_client, f"APP-{_uid()}", service_address=address, status="pending")
    url = f"/api/utilities/accounts/{pending['id']}/approve"
    refused = admin_client.post(url)
    assert refused.status_code == 409
    assert number in refused.json()["detail"] and "unpaid balance of $30.00" in refused.json()["detail"]
    assert agree(admin_client, "POST", url).status_code == 200


def test_replacing_an_account_that_owes_nothing_does_not_speak_of_a_balance(admin_client):
    number, address = f"PRI-{_uid()}", f"{_uid()} Oak St"
    _create_account(admin_client, number, service_address=address, previous_balance=0)
    pending = _create_account(admin_client, f"APP-{_uid()}", service_address=address, status="pending")
    refused = admin_client.post(f"/api/utilities/accounts/{pending['id']}/approve")
    assert refused.status_code == 409
    assert number in refused.json()["detail"] and "unpaid balance" not in refused.json()["detail"]


def test_utility_account_transfer_and_application_flow(admin_client, applicant_client):
    # 1. Create initial active account for Meter M-100 at 10 Elm St
    r1 = admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": "U-ELM-1",
            "customer_name": "Alice Seller",
            "service_address": "10 Elm St",
            "parcel_id": "PAR-10-ELM",
            "meter_id": "M-100",
            "last_read_value": 1200,
        },
    )
    assert r1.status_code == 201, r1.text
    a1 = r1.json()
    assert a1["status"] == "active"
    assert a1["parcel_id"] == "PAR-10-ELM"

    # 2. Transfer account when house changes hands
    tr = agree(admin_client, "POST", f"/api/utilities/accounts/{a1['id']}/transfer",
        json={
            "new_customer_name": "Bob Buyer",
            "new_customer_email": "bob@example.com",
            "new_account_number": "U-ELM-2",
            "final_read_value": 1350,
            "final_read_date": "2026-11-01",
        },
    )
    assert tr.status_code == 201, tr.text
    a2 = tr.json()["new_account"]
    assert a2["account_number"] == "U-ELM-2"
    assert a2["status"] == "active"
    assert a2["meter_id"] == "M-100"
    assert a2["last_read_value"] == 1350.0
    assert a2["previous_balance"] == 0.0
    assert a2["transferred_from_account_id"] == a1["id"]

    # 3. Resident applies for service -> pending -> staff approves -> closes Bob's account
    app_r = applicant_client.post(
        "/api/utilities/accounts/apply",
        json={
            "customer_name": "Carol Next",
            "service_address": "10 Elm St",
            "parcel_id": "PAR-10-ELM",
            "meter_id": "M-100",
        },
    )
    assert app_r.status_code == 201, app_r.text
    app_acct = app_r.json()
    assert app_acct["status"] == "pending"

    appr = agree(admin_client, "POST", f"/api/utilities/accounts/{app_acct['id']}/approve")
    assert appr.status_code == 200, appr.text
    assert appr.json()["status"] == "active"
    assert appr.json()["transferred_from_account_id"] == a2["id"]


def test_utility_partial_payment_late_fee_carryover_and_tax_certification(admin_client):
    # Configure city rates + percentage late fee + tax cert admin fee
    cfg = admin_client.put(
        "/api/utilities/settings",
        json={
            "utility_name": "City of Oakridge Water",
            "late_fee_mode": "percent",
            "late_penalty_pct": 10.0,
            "late_fee_grace_days": 0,
            "tax_cert_min_balance": 10.0,
            "tax_cert_admin_fee": 25.0,
            "tax_cert_county_name": "Washington County",
            "water_rate_per_unit": 10.0,
            "water_unit_divisor": 1000.0,
            "sewer_zero_ok": True,
        },
    )
    assert cfg.status_code == 200, cfg.text

    acct_r = admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": "U-TAX-1",
            "customer_name": "Delinquent Owner",
            "service_address": "99 Maple Ave",
            "parcel_id": "PAR-99-MAPLE",
            "meter_id": "M-999",
        },
    )
    assert acct_r.status_code == 201, acct_r.text
    acct_id = acct_r.json()["id"]

    # Generate past-due bill ($100.00 water for 10,000 gal)
    b1 = agree(admin_client, "POST", "/api/utilities/generate-bill",
        json={
            "account_id": acct_id,
            "due_date": "2025-01-15",
            "meter_readings": [{"meter_id": "M-999", "prev_read": 0, "cur_read": 10000}],
        },
    )
    assert b1.status_code == 201, b1.text
    bill = b1.json()
    assert bill["amount_due"] == "$100.00"

    # Partial payment of $40.00 -> balance drops to $60.00
    pay = agree(admin_client, "POST", f"/api/payments/bills/{bill['id']}/record-payment",
        json={"payment_amount": "40.00", "payment_method": "check", "payment_ref": "CHK-101"},
    )
    assert pay.status_code == 200, pay.text
    assert pay.json()["payment_status"] == "partial"

    accts = admin_client.get("/api/utilities/accounts").json()
    u_tax = next(a for a in accts if a["account_number"] == "U-TAX-1")
    assert u_tax["previous_balance"] == 60.0

    # Apply 10% late fee on remaining $60.00 -> +$6.00 => $66.00 balance
    lf = agree(admin_client, "POST", "/api/utilities/apply-late-fees?send_emails=false")
    assert lf.status_code == 200, lf.text
    assert lf.json()["applied"] >= 1

    accts2 = admin_client.get("/api/utilities/accounts").json()
    u_tax2 = next(a for a in accts2 if a["account_number"] == "U-TAX-1")
    assert u_tax2["previous_balance"] == 66.0

    # Generate next bill -> carries forward $66.00 + $50.00 new charges = $116.00
    b2 = agree(admin_client, "POST", "/api/utilities/generate-bill",
        json={
            "account_id": acct_id,
            "due_date": "2025-12-31",
            "meter_readings": [{"meter_id": "M-999", "prev_read": 10000, "cur_read": 15000}],
        },
    )
    assert b2.status_code == 201, b2.text
    assert b2.json()["amount_due"] == "$116.00"

    # Year-end tax certification list, CSV, PDF, and certify action
    tc = admin_client.get("/api/utilities/tax-certification?year=2026")
    assert tc.status_code == 200, tc.text
    row = next(it for it in tc.json()["items"] if it["account_number"] == "U-TAX-1")
    assert row["utility_balance"] == 116.0
    assert row["admin_fee"] == 25.0
    assert row["total_certified"] == 141.0

    csv_r = admin_client.get("/api/utilities/tax-certification.csv?year=2026")
    assert csv_r.status_code == 200
    assert "U-TAX-1" in csv_r.text

    pdf_r = admin_client.get("/api/utilities/tax-certification.pdf?year=2026")
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF-")

    cert = agree(admin_client, "POST", "/api/utilities/tax-certification/certify?year=2026")
    assert cert.status_code == 200
    assert cert.json()["certified_count"] >= 1

    # Balance on utility ledger is now 0.00 after certification to property taxes
    accts3 = admin_client.get("/api/utilities/accounts").json()
    u_tax3 = next(a for a in accts3 if a["account_number"] == "U-TAX-1")
    assert u_tax3["previous_balance"] == 0.0
    assert u_tax3["tax_certified_year"] == 2026


class UtilityAccountsTests(unittest.TestCase):
    def test_utilities_behavioral_guards(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.utilities import accounts as utility_accounts, mailing as utility_mailing
        from fastapi import HTTPException

        # 1) apply_for_utility_account blocks non-staff when utilities public card is disabled
        body = utility_accounts.AccountApplicationIn(
            customer_name="Jane Citizen",
            service_address="100 Main St",
        )
        applicant = {"username": "citizen1", "role": "applicant", "permissions": ["permits.submit"]}
        with (
            patch.object(utility_accounts, "require_not_demo_mode"),
            patch.object(utility_accounts, "is_public_card_enabled", return_value=False),
        ):
            with self.assertRaises(HTTPException) as ctx:
                utility_accounts.apply_for_utility_account(body, user=applicant)
            self.assertEqual(ctx.exception.status_code, 404)

        # 2) delete_utility_account rejects tax-certified account
        class _CertifiedConn(_FakeConnBase):
            def execute(self, q, params=None):
                res = MagicMock()
                if "SELECT account_number, tax_certified_year" in str(q):
                    res.fetchone.return_value = row(account_number="1001-01", tax_certified_year=2026)
                else:
                    res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _CertifiedConn()
        staff = {"username": "clerk", "role": "staff", "permissions": ["utilities.manage"]}
        with (
            patch.object(utility_accounts, "require_not_demo_mode"),
            patch.object(utility_accounts, "pool", fake_pool),
        ):
            with self.assertRaises(HTTPException) as ctx:
                utility_accounts.delete_utility_account(7, user=staff)
            self.assertEqual(ctx.exception.status_code, 409)

        # 3) mail_utility_batch skips external API when atomic claim fails (already claimed concurrently)
        dev_key = patch.dict(os.environ, {"ALLOW_DEV_ENCRYPTION_KEY": "true"})
        with dev_key:
            saved_key = encrypt_secret("live_key")

        class _MailRaceConn(_FakeConnBase):
            def execute(self, q, params=None):
                qs = str(q)
                res = MagicMock()
                if "FROM core_integrations" in qs:
                    res.fetchall.return_value = [row(provider="print_mail", enabled=True, api_key=saved_key, config={"vendor": "lob"})]
                elif "FROM municipal_bills" in qs:
                    columns = dict.fromkeys(_BILL_COLS.split(", "))
                    res.fetchall.return_value = [row(**{
                        **columns, "id": 10, "reference_number": "UTIL-1", "bill_type": "utility",
                        "account_number": "1001", "payer_name": "Jane", "amount_due": "$50.00", "payment_status": "unpaid",
                        "statement_meta": {
                            "mailing_address_line1": "1 Main", "mailing_city": "Oak",
                            "mailing_state": "MN", "mailing_zip": "55000",
                        },
                    })]
                elif "mail_status = 'sending'" in qs:
                    res.fetchone.return_value = None  # already claimed by another worker
                else:
                    res.fetchone.return_value = None
                return res

        fake_pool2 = MagicMock()
        fake_pool2.connection.return_value = _MailRaceConn()
        send_mock = MagicMock()
        with (
            dev_key,
            patch.object(utility_mailing, "pool", fake_pool2),
            patch.object(utility_mailing, "_send_letter_to_print_mail_api", send_mock),
            patch.object(utility_mailing, "record_audit"),
            patch.object(utility_mailing, "ask_first"),
        ):
            out = utility_mailing.mail_utility_batch("BATCH-1", user=staff)
            self.assertEqual(out["sent_count"], 0)
            self.assertEqual(out["skipped_count"], 1)
            send_mock.assert_not_called()
