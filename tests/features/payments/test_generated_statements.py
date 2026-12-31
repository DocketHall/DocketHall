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
"""Importing bills from a spreadsheet."""

"""What a generated utility statement charges, what it says, and what it changes on the account."""

import pytest
from app.modules.utilities import queries

from tests.support.payments import account, clerk, make_account, ok, sql
from tests.support.questions import agree

GENERATE = "/api/utilities/generate-bill"
WATER = [{"label": "Water", "amount": "20.00"}]


def generate(admin, made=None, status=201, **over):
    return ok(agree(admin, "POST", GENERATE, json={**({"account_id": made["id"]} if made else {}), **over}), status)


def rates(admin, **settings):
    ok(admin.put("/api/utilities/settings", json=settings))


def stored(bill):
    return sql("SELECT to_jsonb(b) || COALESCE(to_jsonb(s), '{}') FROM municipal_bills b LEFT JOIN utility_statements s ON s.bill_id = b.id "
               "WHERE b.id = %s", bill["id"])[0]


def bills():
    return sql("SELECT count(*) FROM municipal_bills")[0]


def audits():
    return sql("SELECT json_agg(json_build_array(actor_username, target_type, target_id, summary)) "
               "FROM core_audit_log WHERE action = 'utilities.generate_bill'")[0]


@pytest.mark.parametrize(("usage", "water", "total", "late"), [
    (1000, "$10.00", "$11.01", "$11.56"),  # the minimum, and half a cent of sewer rounded up
    (4264, "$10.00", "$14.29", "$15.00"),
    (5001, "$11.73", "$16.76", "$17.60"),
])
def test_usage_is_charged_to_the_cent_with_a_minimum(admin_client, usage, water, total, late):
    rates(admin_client, water_rate_per_unit=2.345, water_min_charge=10, sewer_rate_per_unit=1.005)
    bill = generate(admin_client, make_account(admin_client), total_consumption=usage)
    assert (bill["line_items"][0], bill["amount_due"]) == ({"label": "WATER CONSUMPTION", "amount": water}, total)
    assert bill["statement_meta"]["after_due_date_amount"] == late
    assert stored(bill)["amount_due_cents"] == int(total.replace("$", "").replace(".", ""))


def test_sewer_can_be_charged_for_less_than_the_water_used(admin_client):
    rates(admin_client, water_rate_per_unit=1, sewer_rate_per_unit=1, fixed_charges=[{"label": "Trash", "amount": 12.5}])
    bill = generate(admin_client, make_account(admin_client), total_consumption=5000, sewer_consumption=2000)
    assert [i["amount"] for i in bill["line_items"]] == ["$5.00", "$2.00", "$12.50"]
    assert bill["amount_due"] == "$19.50"


def test_typed_charges_replace_the_rate_schedule(admin_client):
    rates(admin_client, water_rate_per_unit=1, late_penalty_pct=10)
    items = [{"label": "Water", "amount": "$1,234.50"}, {"label": "Credit", "amount": "-$4.49"}]
    bill = generate(admin_client, make_account(admin_client), total_consumption=9000, line_items_override=items,
                    previous_balance=10, payments=5.25, adjustments=-1)
    assert bill["line_items"] == items
    assert bill["amount_due"] == "$1,233.76"
    meta = bill["statement_meta"]
    assert [meta[f"{k}_display"] for k in ("previous_balance", "payments", "adjustments", "total_consumption")] == [
        "$10.00", "$5.25CR", "-$1.00", "9,000"]
    assert meta["after_due_date_amount"] == "$1,357.14"


def test_no_typed_charges_is_a_statement_for_the_balance(admin_client):
    rates(admin_client, water_rate_per_unit=1)
    bill = generate(admin_client, make_account(admin_client, previous_balance=30), total_consumption=9000, line_items_override=[])
    assert (bill["line_items"], bill["amount_due"]) == ([], "$30.00")


def test_a_typed_balance_is_used_instead_of_the_accounts(admin_client):
    made = make_account(admin_client, previous_balance=75)
    # More than is owed may be typed. Less is refused, which test_imported_balances.py covers.
    assert generate(admin_client, made, previous_balance=100, line_items_override=WATER)["amount_due"] == "$120.00"
    assert account(made["id"])["previous_balance"] == 120


def test_the_account_fills_in_what_is_not_typed(admin_client):
    rates(admin_client, utility_name="City Water", promo_notice="Go paperless", late_penalty_pct=5, gl_account_code="GL-CITY")
    made = make_account(admin_client, "a-77", customer_name="Pat Payer", customer_email="pat@example.com",
                        mailing_address_line1="PO Box 1", mailing_address_line2="Unit 2", mailing_city="Oakdale", mailing_state="MN",
                        mailing_zip="55000", service_address="1 Main St", billing_cycle="Q3", paperless_only=True)
    bill = generate(admin_client, made, line_items_override=WATER, billing_cycle="", billing_date=" 2026-12-01 ", due_date="1/5/2027",
                    service_period_from="2026-09-01", service_period_to="2026-11-30")
    period = "From: 2026-09-01 To: 2026-11-30"
    saved = stored(bill)
    assert {k: saved[k] for k in ("bill_type", "account_number", "payer_name", "payer_email", "service_address", "description",
                                  "amount_due_cents", "due_date", "payment_status", "gl_account_code", "created_by")} == {
        "bill_type": "utility", "account_number": "A-77", "payer_name": "Pat Payer", "payer_email": "pat@example.com",
        "service_address": "1 Main St", "description": "Utility Statement (From: 1 Sep 2026 To: 30 Nov 2026)", "amount_due_cents": 2000,
        "due_date": "2027-01-05", "payment_status": "unpaid", "gl_account_code": "GL-CITY", "created_by": "admin",
    }
    assert saved["statement_meta"] == {
        "utility_name": "City Water", "utility_address_line1": "", "utility_address_line2": "", "billing_phone": "",
        "water_emergency_phone": "", "sewer_emergency_phone": "", "payable_to": "City Water", "remit_to_name": "",
        "remit_to_address_line1": "", "remit_to_address_line2": "", "promo_notice": "Go paperless", "late_penalty_pct": 5,
        "late_fee_label": "5% late payment penalty", "customer_name": "Pat Payer", "mailing_address_line1": "PO Box 1",
        "mailing_address_line2": "Unit 2", "mailing_city": "Oakdale", "mailing_state": "MN", "mailing_zip": "55000",
        "paperless_only": True, "billing_date": "2026-12-01", "due_date": "2027-01-05", "account_number": "A-77",
        "billing_cycle": "Q3", "service_address": "1 Main St", "service_period": period, "previous_balance_display": "$0.00",
        "payments_display": "$0.00", "adjustments_display": "\u2014", "meter_readings": [], "total_consumption_display": "0",
        "after_due_date_amount": "$21.00",
    }
    assert [saved[name] for name in ("carried_from", "carried_debt_cents", "carried_credit_cents", "carried_off_cents")] == [made["id"], 0, 0, 0]
    assert audits() == [["admin", "municipal_bills", bill["reference_number"],
                         f"Generated utility bill {bill['reference_number']} for A-77 ($20.00)"]]


def test_what_is_typed_is_used_over_the_account(admin_client):
    made = make_account(admin_client, gl_account_code="GL-ACCOUNT", customer_email="old@example.com")
    assert generate(admin_client, made)["gl_account_code"] == "GL-ACCOUNT"
    typed = {"customer_name": "New Owner", "customer_email": "new@example.com", "service_address": "2 Oak St", "gl_account_code": "GL-TYPED"}
    bill = generate(admin_client, made, billing_cycle="7", mailing_address_line1="Box 9", mailing_address_line2="Rear", **typed)
    assert (bill["payer_name"], bill["payer_email"], bill["service_address"], bill["gl_account_code"]) == tuple(typed.values())
    meta = bill["statement_meta"]
    assert (meta["customer_name"], meta["billing_cycle"], meta["mailing_address_line1"], meta["mailing_address_line2"]) == (
        "New Owner", "7", "Box 9", "Rear")
    assert account(made["id"])["customer_name"] == "Water Customer"


def test_a_statement_needs_no_account(admin_client):
    made = make_account(admin_client, "A-1")
    old = generate(admin_client, made, line_items_override=WATER)
    bill = generate(admin_client, account_number=" b-1 ", customer_name="Walk In", line_items_override=WATER)
    assert (bill["account_number"], bill["description"], bill["gl_account_code"]) == ("B-1", "Utility Statement", "4000-UTIL")
    meta = bill["statement_meta"]
    assert (meta["billing_cycle"], meta["mailing_city"], meta["paperless_only"], meta["service_period"]) == ("1", "", False, "")
    assert stored(old)["payment_status"] == "unpaid"


@pytest.mark.parametrize(("body", "status", "problem"), [
    ({"due_date": "soon", "account_id": 999999}, 400, "Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY"),
    ({"account_id": 999999}, 404, "Utility account not found"),
    ({"customer_name": "Pat", "payments": 5}, 400, "account_number and customer_name are required"),
    ({"account_number": "A-1", "customer_name": "  "}, 400, "account_number and customer_name are required"),
    ({"account_number": "A-1", "customer_name": "Pat", "payments": 0.01}, 400, "Calculated total due cannot be negative"),
])
def test_a_refused_statement_saves_nothing(admin_client, body, status, problem):
    assert generate(admin_client, status=status, **body)["detail"] == problem
    assert bills() == 0 and audits() is None


def test_a_statement_is_not_made_for_a_wrong_email_address(admin_client):
    problem, = generate(admin_client, status=422, account_number="A-1", customer_name="Pat", customer_email="bad")["detail"]
    assert problem["loc"] == ["body", "customer_email"]
    assert bills() == 0 and audits() is None


def test_only_utility_staff_generate_statements(admin_client):
    body = {"account_number": "A-1", "customer_name": "Pat"}
    generate(clerk("citations.manage"), status=403, **body)
    generate(clerk("utilities.manage"), **body)


def test_meter_readings_are_added_up_and_shown(admin_client):
    rates(admin_client, water_rate_per_unit=1000, sewer_zero_ok=True)
    made = make_account(admin_client)
    bill = generate(admin_client, made, meter_readings=[
        {"meter_id": "M-1", "prev_date": "2026-09-01", "cur_date": "2026-10-01", "prev_read": 1000, "cur_read": 2000.1},
        {"meter_id": "M-2", "prev_read": 500, "cur_read": 500},  # no usage
        {"meter_id": "M-3", "cur_date": "2026-12-01", "prev_read": 1, "cur_read": 5000, "consumption": 0.2},
    ])
    assert bill["amount_due"] == "$1,000.30"
    meta = bill["statement_meta"]
    assert meta["total_consumption_display"] == "1,000.3"
    assert meta["meter_readings"][0] == {
        "meter_id": "M-1", "prev_date": "2026-09-01", "cur_date": "2026-10-01", "prev_read": 1000, "cur_read": 2000.1,
        "prev_read_display": "1,000", "cur_read_display": "2,000.1", "consumption": 1000.1, "consumption_display": "1,000.1",
    }
    assert [r["consumption_display"] for r in meta["meter_readings"][1:]] == ["0", "0.2"]
    saved = account(made["id"])
    assert (saved["last_read_date"], saved["last_read_value"], saved["previous_balance"]) == ("2026-12-01", 5000, 1000.3)


def test_the_last_reading_is_kept_when_none_is_given(admin_client):
    rates(admin_client, water_rate_per_unit=1, sewer_rate_per_unit=1)
    made = make_account(admin_client)
    generate(admin_client, made, meter_readings=[{"cur_date": "2026-10-01", "cur_read": 70}])
    generate(admin_client, made)
    assert (account(made["id"])["last_read_date"], account(made["id"])["last_read_value"]) == ("2026-10-01", 70)
    generate(admin_client, made, meter_readings=[{"cur_read": 0}])
    assert (account(made["id"])["last_read_date"], account(made["id"])["last_read_value"]) == ("2026-10-01", 0)


def test_a_new_statement_replaces_the_accounts_open_ones(admin_client):
    made, other = make_account(admin_client, "A-1"), make_account(admin_client, "A-2")
    paid = generate(admin_client, made, line_items_override=WATER)
    ok(admin_client.post(f"/api/payments/bills/{paid['id']}/record-payment", json={"payment_amount": "20"}))
    first, elsewhere = (generate(admin_client, a, line_items_override=WATER) for a in (made, other))
    last = generate(admin_client, made, line_items_override=WATER)
    assert last["amount_due"] == "$40.00"
    assert [stored(b)["payment_status"] for b in (paid, first, elsewhere, last)] == ["paid", "rolled_over", "unpaid", "unpaid"]


def test_nothing_is_saved_when_the_account_cannot_be(admin_client, monkeypatch):
    made = make_account(admin_client)
    first = generate(admin_client, made, line_items_override=WATER)

    def fail(*_args):
        raise ConnectionError

    monkeypatch.setattr(queries, "update_account", fail)
    with pytest.raises(ConnectionError):
        generate(admin_client, made, line_items_override=WATER)
    assert bills() == 1 and stored(first)["payment_status"] == "unpaid"
    assert account(made["id"])["previous_balance"] == 20
    assert len(audits()) == 1


def test_a_statement_cannot_name_another_account(admin_client):
    made, other = make_account(admin_client, "X-1"), make_account(admin_client, "Y-1")
    owed = [generate(admin_client, a, line_items_override=WATER) for a in (made, other)]
    refused = generate(admin_client, made, status=400, account_number="Y-1", line_items_override=WATER)
    assert refused["detail"] == "account_number is not the number of the chosen account"
    assert [stored(b)["payment_status"] for b in owed] == ["unpaid", "unpaid"]
    assert generate(admin_client, made, account_number=" x-1 ", line_items_override=WATER)["amount_due"] == "$40.00"


def test_a_credit_on_the_account_is_taken_off_the_statement(admin_client):
    made = make_account(admin_client, previous_balance=-5)
    bill = generate(admin_client, made, line_items_override=WATER)
    assert (bill["amount_due"], bill["statement_meta"]["previous_balance_display"]) == ("$15.00", "-$5.00")
    assert account(made["id"])["previous_balance"] == 15


def test_a_credit_larger_than_the_charges_is_kept(admin_client):
    made = make_account(admin_client, previous_balance=-50)
    bill = generate(admin_client, made, line_items_override=WATER)
    assert (bill["amount_due"], bill["payment_status"]) == ("$0.00", "paid")
    assert account(made["id"])["previous_balance"] == -30


def test_a_payment_typed_larger_than_what_is_owed_is_refused(admin_client):
    made = make_account(admin_client, previous_balance=-50)
    refused = generate(admin_client, made, status=400, line_items_override=WATER, payments=30)
    assert refused["detail"] == "Calculated total due cannot be negative"
    assert (account(made["id"])["previous_balance"], bills()) == (-50, 0)


@pytest.mark.parametrize("given", ["service_period_from", "service_period_to"])
def test_a_service_period_with_one_end_is_still_printed(admin_client, given):
    bill = generate(admin_client, make_account(admin_client), line_items_override=WATER, **{given: "2026-09-01"})
    assert stored(bill)["statement_meta"]["service_period"] == "From: 2026-09-01 To: 2026-09-01"


@pytest.mark.parametrize(("dates", "field"), [
    ({"service_period_from": "2026-09-02", "service_period_to": "2026-09-01"}, "service_period_to"),
    ({"service_period_from": "last fall"}, "service_period_from"),
])
def test_a_statement_made_alone_has_a_real_service_period(admin_client, dates, field):
    res = admin_client.post(GENERATE, json={"account_id": make_account(admin_client)["id"], "line_items_override": WATER, **dates})
    assert (res.status_code, [d["loc"][-1] for d in res.json()["detail"]]) == (400, [field])
