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
"""Late fee rules: who is charged, what is refused, and when the emails go out."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from tests.support.payments import account, days_ago, make_account, make_bill, ok, sql, turn_off

BILLS = "/api/payments/bills/apply-late-fees"
UTILITIES = "/api/utilities/apply-late-fees"
AUTOMATIC = "/api/payments/automation-settings"


def overdue(admin, bill_type="citation", **over):
    return make_bill(admin, bill_type=bill_type, due_date=days_ago(60), payer_email="pat@example.com", **over)


def due(bill):
    return sql("SELECT amount_due FROM municipal_bills WHERE id = %s", bill["id"])[0]


@pytest.fixture()
def sent(monkeypatch):
    """Subjects of the emails sent, each with whether the change it reports was already saved."""
    mails = []

    def send(_to, subject, *_a, **_k):
        reference = subject.split("— ")[1]
        fee, noticed = sql("SELECT late_fee_applied, statement_meta ? 'last_delinquency_notice_date' "
                           "FROM municipal_bills WHERE reference_number = %s", reference)
        mails.append((subject.split("] ")[1].split(" —")[0], noticed if "Delinquency" in subject else fee))

    monkeypatch.setattr("app.integrations.send_direct_email", send)
    return mails


def automatic(admin, **over):
    ok(admin.put(AUTOMATIC, json={"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", **over}))


def test_the_utility_button_charges_only_utility_bills(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    made = make_account(admin_client)
    bills = {t: overdue(admin_client, t) for t in ("citation", "license", "misc")}
    water = overdue(admin_client, "utility", account_number=made["account_number"])
    ok(admin_client.post(f"{UTILITIES}?send_emails=false"))
    assert due(water) == "$115.00"
    assert {due(b) for b in bills.values()} == {"$100.00"}
    assert account(made["id"])["previous_balance"] == 115


def test_automatic_fees_skip_modules_that_are_off(admin_client, sent):
    water, citation = overdue(admin_client, "utility"), overdue(admin_client)
    automatic(admin_client)
    turn_off("utilities")
    from app import payments

    payments.run_daily_late_fees_and_delinquency()
    assert (due(water), due(citation)) == ("$100.00", "$115.00")


def test_a_fee_is_charged_once(admin_client):
    bill = overdue(admin_client)
    for _ in range(2):
        ok(admin_client.post(BILLS, json={"bill_type": "citation", "flat_fee": "10"}))
    assert due(bill) == "$110.00"


@pytest.mark.parametrize("url", [BILLS, UTILITIES])
def test_emails_go_out_after_the_fee_is_saved(admin_client, sent, url):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    kind = "citation" if url == BILLS else "utility"
    overdue(admin_client, kind)
    ok(admin_client.post(url, json={"bill_type": kind, "send_emails": True} if url == BILLS else None))
    assert ("Past-Due Notice & Late Fee", True) in sent
    assert all(saved for _, saved in sent)


def test_daily_notices_go_out_after_the_changes_are_saved(admin_client, sent):
    from app import payments

    overdue(admin_client)
    automatic(admin_client)
    payments.run_daily_late_fees_and_delinquency()
    assert {"Past-Due Notice & Late Fee", "Delinquency Notice"} == {kind for kind, _ in sent}
    assert all(saved for _, saved in sent)


def test_a_notice_is_not_repeated_the_next_time(admin_client, sent):
    from app import payments

    overdue(admin_client)
    automatic(admin_client)
    assert [payments.run_daily_late_fees_and_delinquency()["delinquency_notices"] for _ in range(2)] == [1, 0]


def test_a_bill_being_paid_does_not_hold_up_the_others(admin_client, sent):
    from app import payments
    from app.db import pool

    busy, other = overdue(admin_client), overdue(admin_client)
    automatic(admin_client)
    with ThreadPoolExecutor(1) as thread, pool.connection() as conn, conn.transaction():
        conn.execute("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE", (busy["id"],))
        done = thread.submit(payments.run_daily_late_fees_and_delinquency).result(timeout=10)
    assert (done["late_fees_applied"], done["delinquency_notices"]) == (1, 1)
    assert (due(busy), due(other)) == ("$100.00", "$115.00")


def test_demo_sites_send_no_late_fee_emails(admin_client, sent, monkeypatch):
    bill = overdue(admin_client, "utility")
    automatic(admin_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post(BILLS, json={"bill_type": "utility", "send_emails": True}).status_code == 403
    assert admin_client.post(UTILITIES).status_code == 403
    from app import payments

    assert payments.run_daily_late_fees_and_delinquency()["enabled"] is False
    assert (due(bill), sent) == ("$100.00", [])


@pytest.mark.parametrize("percent", [-1, 50.1])
def test_an_impossible_percentage_is_refused(admin_client, percent):
    bill = overdue(admin_client)
    fee = {"flat_fee": "0", "percent_fee": percent}
    assert admin_client.post(BILLS, json={"bill_type": "citation", **fee}).status_code == 422
    assert admin_client.put(AUTOMATIC, json=fee).status_code == 422
    assert due(bill) == "$100.00"


@pytest.mark.parametrize("percent", [float("nan"), float("inf")])
def test_a_percentage_must_be_a_real_number(percent):
    from app.payments.bills import BillingAutomationIn, LateFeeIn

    for form in (LateFeeIn, BillingAutomationIn):
        with pytest.raises(ValidationError):
            form(bill_type="citation", percent_fee=percent)


def test_bills_with_an_unreadable_due_date_are_skipped(admin_client, sent):
    from app import payments

    bill = overdue(admin_client)
    sql("UPDATE municipal_bills SET due_date = '01/05/2020' WHERE id = %s", bill["id"])
    automatic(admin_client)
    payments.run_daily_late_fees_and_delinquency()
    assert due(bill) == "$100.00"
    assert sql("SELECT statement_meta FROM municipal_bills WHERE id = %s", bill["id"])[0] == {}
