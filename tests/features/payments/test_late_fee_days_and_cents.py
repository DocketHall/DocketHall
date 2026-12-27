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
"""The day a late fee is first charged, by the clocks in the city, and what it comes to."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.support.clock import set_clock
from tests.support.payments import account, make_account, make_bill, ok, sql
from tests.support.questions import agree

BILLS = "/api/payments/bills/apply-late-fees"
UTILITIES = "/api/utilities/apply-late-fees?send_emails=false"


def cents(bill):
    return sql("SELECT amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"])[0]


def fee_on(bill):
    return cents(bill) - round(float(bill["amount_due"].replace("$", "").replace(",", "")) * 100)


def daily(admin, **rule):
    from app import payments

    ok(agree(admin, "PUT", "/api/payments/automation-settings", json={
        "auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "0", "send_emails": False, **rule}))
    return payments.run_daily_late_fees_and_delinquency()["late_fees_applied"]


# The last second on which a bill is on time, and the city it is in. One second later it is late.
LAST_SECOND = [
    ("2026-01-10", 0, "2026-01-11T05:59:59+00:00", "America/Chicago"),  # winter
    ("2026-07-10", 0, "2026-07-11T04:59:59+00:00", "America/Chicago"),  # summer
    ("2026-03-08", 0, "2026-03-09T04:59:59+00:00", "America/Chicago"),  # the day the clocks go forward
    ("2026-11-01", 0, "2026-11-02T05:59:59+00:00", "America/Chicago"),  # the day they go back
    ("2026-07-10", 0, "2026-07-11T09:59:59+00:00", "Pacific/Honolulu"),
    ("2026-07-10", 0, "2026-07-10T13:59:59+00:00", "Pacific/Guam"),  # a day ahead of UTC
    ("2026-03-05", 5, "2026-03-11T04:59:59+00:00", "America/Chicago"),  # grace days over a clock change
    ("2026-02-27", 2, "2026-03-02T05:59:59+00:00", "America/Chicago"),  # and over the end of a month
    ("2026-12-31", 1, "2027-01-02T05:59:59+00:00", "America/Chicago"),
]


@pytest.mark.parametrize(("due", "grace", "last_second", "zone"), LAST_SECOND)
def test_a_bill_is_late_once_its_last_day_and_the_grace_days_are_over_in_the_city(
    admin_client, monkeypatch, due, grace, last_second, zone
):
    from datetime import datetime, timedelta

    bill = make_bill(admin_client, due_date=due)
    set_clock(monkeypatch, last_second, zone)
    assert (daily(admin_client, flat_fee="15", grace_days=grace), fee_on(bill)) == (0, 0)
    set_clock(monkeypatch, (datetime.fromisoformat(last_second) + timedelta(seconds=1)).isoformat(), zone)
    assert (daily(admin_client, flat_fee="15", grace_days=grace), fee_on(bill)) == (1, 1500)


def test_the_buttons_of_staff_count_the_days_in_the_same_way(admin_client, monkeypatch):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15, "late_fee_grace_days": 3}))
    fine, water = make_bill(admin_client, due_date="2026-07-13"), make_bill(admin_client, bill_type="utility", due_date="2026-07-10")
    for moment, charged in (("2026-07-14T04:59:59+00:00", 0), ("2026-07-14T05:00:00+00:00", 1500)):
        set_clock(monkeypatch, moment)
        ok(admin_client.post(BILLS, json={"bill_type": "citation", "flat_fee": "15"}))
        ok(admin_client.post(UTILITIES))
        assert (fee_on(fine), fee_on(water)) == (charged, charged), moment


# Half a cent goes up, also where rounding to the even cent or in binary would take it down.
PERCENTAGES = [
    ("$100.10", 5, 501), ("$100.30", 5, 502), ("$10.20", 2.5, 26), ("$22.50", 1, 23), ("$1.15", 10, 12),
    ("$100.09", 5, 500), ("$33.33", 1.5, 50), ("$0.10", 5, 1), ("$99,999.90", 0.5, 50000),
]


@pytest.mark.parametrize(("amount", "percent", "fee"), PERCENTAGES)
def test_a_percentage_is_charged_to_the_cent(admin_client, amount, percent, fee):
    late = {"amount_due": amount, "due_date": "2026-01-10"}
    by_hand, by_day = make_bill(admin_client, bill_type="misc", **late), make_bill(admin_client, **late)
    body = {"bill_type": "misc", "flat_fee": "0", "percent_fee": percent}
    assert ok(admin_client.post(BILLS, json={**body, "dry_run": True}))["fee_total_cents"] == fee
    ok(admin_client.post(BILLS, json=body))
    daily(admin_client, percent_fee=percent)
    assert (fee_on(by_hand), fee_on(by_day)) == (fee, fee)


def test_a_fee_under_half_a_cent_is_not_charged_and_not_counted(admin_client):
    bill = make_bill(admin_client, amount_due="$0.09", due_date="2026-01-10")
    assert daily(admin_client, percent_fee=5) == 0
    assert (cents(bill), sql("SELECT late_fee_applied FROM municipal_bills WHERE id = %s", bill["id"])[0]) == (9, False)


def test_a_percentage_is_of_what_is_still_owed_and_the_lines_add_up(admin_client):
    bill = make_bill(admin_client, amount_due="$150.10", due_date="2026-01-10")
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "50"}))
    daily(admin_client, percent_fee=5)
    due, lines = sql("SELECT amount_due_cents, line_items FROM municipal_bills WHERE id = %s", bill["id"])
    assert due == 15511
    assert [line["amount"] for line in lines] == ["$150.10", "$5.01"]


def test_one_fee_however_often_and_however_late_the_fees_are_run(admin_client, monkeypatch):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15, "late_fee_grace_days": 0}))
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"], due_date="2026-01-10")
    for day in ("2026-01-12", "2026-01-13", "2026-02-20", "2027-01-12"):
        set_clock(monkeypatch, f"{day}T18:00:00+00:00")
        daily(admin_client)
        ok(admin_client.post(UTILITIES))
        assert (cents(bill), account(made["id"])["previous_balance"]) == (11500, 115), day


def test_two_runs_at_the_same_moment_charge_one_fee(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15, "late_fee_grace_days": 0}))
    made = make_account(admin_client)
    bills = [make_bill(admin_client, bill_type="utility", account_number=made["account_number"], due_date="2026-01-10") for _ in range(4)]
    before = account(made["id"])["previous_balance"]
    with ThreadPoolExecutor(2) as threads:
        done = sum(threads.map(lambda _: daily(admin_client), range(2)))
    daily(admin_client)  # a bill the other run had locked is left for the next one
    assert done <= 4
    assert [cents(b) for b in bills] == [11500] * 4
    assert account(made["id"])["previous_balance"] == before + 60


@pytest.mark.parametrize("rule", [
    {"late_fee_mode": "percent", "late_penalty_pct": 5}, {"late_fee_mode": "both", "late_penalty_pct": 2.5, "late_fee_flat": 2.35},
])
def test_what_a_statement_says_is_due_after_the_due_date_is_what_is_charged(admin_client, rule):
    ok(admin_client.put("/api/utilities/settings", json=rule))
    for amount in ("100.10", "100.30", "10.20", "47.77"):
        made = make_account(admin_client)
        bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
            "account_id": made["id"], "due_date": "2026-01-10", "line_items_override": [{"label": "Water", "amount": amount}]}), 201)
        ok(admin_client.post(UTILITIES))
        assert f"${cents(bill) / 100:.2f}" == bill["statement_meta"]["after_due_date_amount"], amount


def test_a_bill_with_nothing_left_to_pay_gets_no_flat_fee(admin_client):
    bill = make_bill(admin_client, due_date="2026-01-10")
    sql("UPDATE municipal_bills SET payment_status = 'partial', amount_paid_cents = 10000 WHERE id = %s", bill["id"])
    res = ok(agree(admin_client, "POST", "/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "15"}))
    assert res["applied"] == 0
    assert sql("SELECT amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"]) == (10000,)
