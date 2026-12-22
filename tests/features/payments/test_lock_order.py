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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.support.payments import deliver, event, make_bill, ok, sql, uid

BILLS = "/api/payments/bills"


@pytest.fixture(autouse=True)
def stripe_on(monkeypatch):
    from app import payments

    monkeypatch.setattr(payments, "_get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))


def pay(admin, bill):
    return admin.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "100.00"})


def import_file(admin, url, text):
    return admin.post(url, files={"file": ("bills.csv", text, "text/csv")})


def bill_import(admin, bill, account):
    ref = bill["reference_number"]
    return import_file(admin, f"{BILLS}/import-csv",
                       f"reference_number,bill_type,account_number,amount_due\n{ref},utility,{account},90.00\n")


ACTIONS = {
    "payment": lambda admin, bill, account: pay(admin, bill),
    "online payment": lambda admin, bill, account: deliver(admin, event("bill", bill["id"], 10000)),
    "change": lambda admin, bill, account: admin.patch(f"{BILLS}/{bill['id']}", json={"amount_due": "90.00"}),
    "move to the account": lambda admin, bill, account: admin.patch(f"{BILLS}/{bill['id']}", json={"account_number": account}),
    "delete": lambda admin, bill, account: admin.delete(f"{BILLS}/{bill['id']}"),
    "refund": lambda admin, bill, account: admin.post(f"{BILLS}/{bill['id']}/refund", json={"refund_amount": "5.00"}),
    "reopen": lambda admin, bill, account: admin.post(f"{BILLS}/{bill['id']}/reopen", json={"reason": "Mistake"}),
    "late fees": lambda admin, bill, account: admin.post("/api/utilities/apply-late-fees?send_emails=false"),
    "bill import": bill_import,
    "bill import that moves it away": lambda admin, bill, account: bill_import(admin, bill, "ELSEWHERE"),
    "statement import": lambda admin, bill, account: import_file(
        admin, "/api/utilities/import-csv", f"Account_Number,customer_name,total_consumption\n{account},Pat,1000\n"),
    "tax certification": lambda admin, bill, account: admin.post("/api/utilities/tax-certification/certify?year=2030"),
}


@pytest.mark.parametrize("name", ACTIONS)
def test_a_request_waiting_for_an_account_does_not_hold_its_bill(admin_client, name):
    from app.db import pool

    account = f"ACCT-{uid()}"
    sql("INSERT INTO utility_accounts (account_number, customer_name, previous_balance) VALUES (%s, 'Pat', 100)", account)
    first = "OTHER" if name == "move to the account" else account.lower()
    bill = make_bill(admin_client, bill_type="utility", account_number=first, due_date="2020-01-01")
    if name in ("refund", "reopen"):
        ok(pay(admin_client, bill))

    with ThreadPoolExecutor(1) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute("SELECT 1 FROM utility_accounts WHERE account_number = %s FOR UPDATE", (account,))
            job = threads.submit(ACTIONS[name], admin_client, bill, account)
            for _ in range(100):
                waiting = sql("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                              "AND datname = current_database()")[0]
                if waiting or job.done():
                    break
                time.sleep(0.05)
            assert waiting, "the request did not wait for the account"
            conn.execute("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE NOWAIT", (bill["id"],))
        res = job.result(timeout=15)
    assert res.status_code in (200, 201), res.text
