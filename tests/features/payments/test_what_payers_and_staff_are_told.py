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

"""Waiting for something another thread or session does, instead of sleeping for a guessed time."""
"""What is said about a bill that is partly paid, overdue from the start, waived, or changed by an import."""

import csv
import io
from datetime import timedelta

import pytest

from tests.support.days import day
from tests.support.mailbox import working_mail
from tests.support.payments import make_account, make_bill, ok, sql, upload, upload_confirmed
from tests.support.permits import pdf_text
from tests.support.questions import agree, question as asked

BILLS = "/api/payments/bills"
IMPORT = f"{BILLS}/import-csv"
COLUMNS = "reference_number,bill_type,account_number,payer_name,payer_email,service_address,description,amount_due,due_date\n"
CHANGED = f"{COLUMNS}IMP-1,citation,,,new@example.com,12 Elm St,Noise,1200,2031-01-02\nIMP-2,citation,,Sam,,,Weeds,5,\n"


@pytest.fixture()
def mail(monkeypatch):
    return working_mail(monkeypatch)


def pay(admin, bill, amount="30"):
    ok(admin.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": amount}))


def overdue(admin, **over):
    return make_bill(admin, bill_type="misc", due_date=day(-60), payer_email="pat@example.com", **over)


def charge(admin):
    ok(agree(admin, "POST", f"{BILLS}/apply-late-fees", json={"bill_type": "misc", "flat_fee": "10", "send_emails": True}))


@pytest.mark.parametrize(("paid", "total"), [("", "$110.00."), ("30", "$80.00, after the $30.00 already paid.")])
def test_a_late_fee_notice_asks_only_for_what_is_still_owed(admin_client, mail, paid, total):
    bill = overdue(admin_client)
    if paid:
        pay(admin_client, bill, paid)
    charge(admin_client)
    text = mail()[-1][2]
    assert f"A late fee of $10.00 has been applied. New total due: {total}\n" in text


def test_a_reminder_asks_only_for_what_is_still_owed(admin_client, mail):
    from app.payments import late_fees

    bill = overdue(admin_client)
    pay(admin_client, bill)
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE WHERE id = %s", bill["id"])
    ok(agree(admin_client, "PUT", "/api/payments/automation-settings", json={
        "auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", "delinquency_notice_days": 5}))
    assert late_fees.run_daily_late_fees_and_delinquency()["delinquency_notices"] == 1
    assert "Current amount due: $70.00." in mail()[-1][2]


def paper(admin, bill):
    return pdf_text(admin.get(f"{BILLS}/{bill['id']}/receipt.pdf").content)


def test_a_partly_paid_bill_on_paper_says_what_is_still_due(admin_client):
    bill = overdue(admin_client)
    assert "StillDue" not in paper(admin_client, bill)
    pay(admin_client, bill)
    charge(admin_client)
    assert "TotalBilled$110.00AmountPaid$30.00StillDue$80.00" in paper(admin_client, bill)
    pay(admin_client, bill, "80")
    assert "StillDue" not in paper(admin_client, bill)


def test_a_partly_paid_statement_asks_for_the_rest(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": make_account(admin_client)["id"], "due_date": "2030-02-03",
        "line_items_override": [{"label": "WATER", "amount": "$100.00"}]}), 201)
    before = paper(admin_client, bill).upper()
    assert "PAIDAFTERDUEDATE" in before and before.count("TOTALDUE") == 2 and "STILLDUE" not in before
    pay(admin_client, bill)
    after = paper(admin_client, bill).upper()
    assert "TOTALDUE$100.00AMOUNTPAID$30.00STILLDUE$70.00" in after
    assert after.count("STILLDUE") == 2 and after.count("TOTALDUE") == 1 and "PAIDAFTERDUEDATE" not in after


def test_a_statement_with_its_late_fee_names_no_later_price(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": make_account(admin_client)["id"], "due_date": day(-9),
        "line_items_override": [{"label": "WATER", "amount": "$100.00"}]}), 201)
    ok(agree(admin_client, "POST", "/api/utilities/apply-late-fees?send_emails=false"))
    text = paper(admin_client, bill).upper()
    assert "TOTALDUE$115.00" in text and "PAIDAFTERDUEDATE" not in text


@pytest.fixture()
def two_bills(admin_client):
    for ref, payer in (("IMP-1", "Pat"), ("IMP-2", "Sam")):
        make_bill(admin_client, reference_number=ref, payer_name=payer, payer_email="", service_address="",
                  description="Noise" if ref == "IMP-1" else "Weeds", amount_due="5", due_date="")


def saved():
    return sql("SELECT array_agg(reference_number || payer_name || amount_due_cents ORDER BY id) FROM municipal_bills")[0]


def test_an_import_changes_existing_bills_only_once_staff_confirm(admin_client, two_bills, mail):
    before = saved()
    new = "IMP-3,citation,,Ann,ann@example.com,,Parking,5,\n"
    question = asked(upload(admin_client, IMPORT, CHANGED + new, send_emails="true"))
    assert question["title"] == "Import 1 bill and change 1 bill that you already have?"
    assert question["because"] == [
        "2 emails will be sent to payers.",
        "Row 2, IMP-1: Payer: Pat → blank; Email: blank → new@example.com; Address: blank → 12 Elm St; "
        "Amount due: $5.00 → $1,200.00; Due date: blank → 2031-01-02"]
    assert (saved(), mail()) == (before, [])
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'bill.updated'")[0] == 0

    done = ok(upload_confirmed(admin_client, IMPORT, CHANGED + new))
    assert (done["created"], done["updated"], done["errors"]) == (1, 2, [])
    target, summary = sql("SELECT target_id, summary FROM core_audit_log WHERE action = 'bill.updated'")
    assert int(target) == sql("SELECT id FROM municipal_bills WHERE reference_number = 'IMP-1'")[0]
    assert summary == (
        "CSV import changed bill IMP-1. Payer: Pat -> blank; Email: blank -> new@example.com; Address: blank -> 12 Elm St; "
        "Amount due: $5.00 -> $1,200.00; Due date: blank -> 2031-01-02")


def test_a_file_that_changes_nothing_or_repeats_its_own_new_bill_needs_no_confirmation(admin_client, two_bills):
    ok(upload(admin_client, IMPORT, f"{COLUMNS}IMP-2,citation,,Sam,,,Weeds,5,\nNEW-1,misc,,A,,,,5,\nNEW-1,misc,,B,,,,6,\n"))
    assert sql("SELECT payer_name FROM municipal_bills WHERE reference_number = 'NEW-1'")[0] == "B"


@pytest.mark.parametrize("kind", ["utility", "citation", "license", "misc"])
def test_no_new_bill_is_due_in_the_past(admin_client, kind):
    from app.values.civic_time import city_today

    body = {"bill_type": kind, "payer_name": "Pat", "description": "Weeds", "amount_due": "5"}
    late = admin_client.post(BILLS, json={**body, "due_date": (city_today() - timedelta(days=1)).isoformat()})
    assert late.status_code == 400 and "The due date cannot be in the past" in late.text
    ok(admin_client.post(BILLS, json={**body, "due_date": city_today().isoformat()}), 201)


def test_the_email_about_an_imported_old_bill_says_it_is_past_due(admin_client, mail):
    from app.values.civic_time import city_today

    rows = "".join(f"IMP-{n},misc,,Pat,pat{n}@example.com,,Dog,5,{due}\n"
                   for n, due in enumerate(("2020-01-31", city_today().isoformat(), "")))
    ok(upload_confirmed(admin_client, IMPORT, COLUMNS + rows, send_emails="true"))
    old, today, undated = (text for _to, _subject, text in mail())
    assert "Due date: 31 Jan 2020. That date has passed, so it is past due now." in old
    assert "past due" not in today + undated


def reconciled(admin, bill, **params):
    text = admin.get("/api/payments/reconciliation.csv", params=params).text
    return next((r for r in csv.DictReader(io.StringIO(text)) if bill["reference_number"] in r.values()), None)


def test_a_partly_paid_bill_is_listed_on_the_day_of_its_latest_payment(admin_client):
    bill = make_bill(admin_client)
    assert reconciled(admin_client, bill)["Paid At"] == ""
    for _ in range(3):
        pay(admin_client, bill, "10")
    ids = sql("SELECT array_agg(id ORDER BY id) FROM bill_transactions WHERE bill_id = %s", bill["id"])[0]
    for number, paid in zip(ids, ("2026-03-01", "2026-03-05", "2026-03-09"), strict=True):
        sql("UPDATE bill_transactions SET created_at = %s WHERE id = %s", f"{paid} 18:00+00", number)
    assert reconciled(admin_client, bill)["Paid At"].startswith("2026-03-09")
    assert reconciled(admin_client, bill)["Payment Method"] == "Check"
    assert reconciled(admin_client, bill, date_from="2026-03-09", date_to="2026-03-09")
    assert not reconciled(admin_client, bill, date_from="2026-03-10")
    assert not reconciled(admin_client, bill, date_to="2026-03-08")
    totals = ok(admin_client.get("/api/payments/reconciliation", params={"date_from": "2026-03-09", "date_to": "2026-03-09"}))
    assert [g["count"] for g in totals["summary"]] == [1]


def test_a_payment_that_was_voided_is_not_the_latest_one(admin_client):
    bill = make_bill(admin_client)
    pay(admin_client, bill, "10")
    pay(admin_client, bill, "90")
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/reopen", reason="Bounced check"))
    first, second = sql("SELECT array_agg(id ORDER BY id) FROM bill_transactions WHERE bill_id = %s AND kind = 'payment'", bill["id"])[0]
    sql("UPDATE bill_transactions SET created_at = '2026-03-01 18:00+00' WHERE id = %s", first)
    sql("UPDATE bill_transactions SET created_at = '2026-03-05 18:00+00' WHERE id = %s", second)
    paid_cents = sql("SELECT amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"])[0]
    assert reconciled(admin_client, bill)["Paid At"][:10] == ("2026-03-01" if paid_cents else "")


@pytest.mark.parametrize(("reading", "replaced", "status"), [
    (499.5, False, 400), (499.5, True, 201), (500, False, 201), (501, False, 201), (None, False, 201)])
def test_an_account_is_handed_over_with_a_reading_no_lower_than_the_last(admin_client, reading, replaced, status):
    made = make_account(admin_client)
    sql("UPDATE utility_accounts SET last_read_value = 500 WHERE id = %s", made["id"])
    body = {"new_customer_name": "Bo Buyer", "meter_replaced": replaced}
    res = agree(admin_client, "POST", f"/api/utilities/accounts/{made['id']}/transfer",
                            json=body if reading is None else {**body, "final_read_value": reading})
    assert res.status_code == status, res.text
    if status == 400:
        assert "The final reading is lower than the last one on this account, 500." in res.text and "final_read_value" in res.text
        assert sql("SELECT status FROM utility_accounts WHERE id = %s", made["id"])[0] == "active"


def waive(admin, bill):
    ok(agree(admin, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "waived"}))


@pytest.mark.parametrize(("kind", "subject", "noun"), [
    ("citation", "Municipal Citation", "citation"), ("utility", "Utility Bill", "bill"),
    ("license", "License Renewal", "bill"), ("misc", "Misc. Fee", "bill")])
def test_the_payer_is_told_once_that_a_bill_was_waived(admin_client, mail, kind, subject, noun):
    bill = make_bill(admin_client, bill_type=kind, description="Weeds", payer_email="pat@example.com")
    pay(admin_client, bill)
    sql("UPDATE municipal_bills SET notice_held = FALSE")
    before = len(mail())
    waive(admin_client, bill)
    waive(admin_client, bill)
    [(to, title, text)] = mail()[before:]
    ref = bill["reference_number"]
    assert (to, title) == ("pat@example.com", f"[DocketHall] {subject} waived — {ref}")
    assert text.startswith(
        f"Hello Pat Payer,\n\nThe city has waived {noun} {ref} for Weeds. You no longer owe the $70.00 that was left to pay.\n\nQuestions?")


@pytest.mark.parametrize("change", ["payer_email = ''", "notice_held = TRUE", "amount_due_cents = 0", "payment_status = 'refunded'"])
def test_nothing_is_sent_about_a_waived_bill_nobody_was_told_of_or_owes(admin_client, mail, change):
    bill = make_bill(admin_client, payer_email="pat@example.com")
    sql(f"UPDATE municipal_bills SET {change} WHERE id = %s", bill["id"])
    before = len(mail())
    agree(admin_client, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "waived"})
    assert len(mail()) == before


def test_clearing_the_fine_of_a_case_tells_the_person_billed(admin_client, mail):
    case = ok(admin_client.post("/api/complaints", json={
        "subject_property_address": "12 Elm St", "subject_person_name": "Vi Olator", "conduct_description": "Tall grass",
        "complainant_name": "Pat Neighbor"}))
    ok(admin_client.patch(f"/api/complaints/{case['id']}", json={"citation_amount": "50"}))
    sql("UPDATE municipal_bills SET payer_email = 'vi@example.com' WHERE account_number = %s", case["complaint_number"])
    before = len(mail())
    ok(agree(admin_client, "PATCH", f"/api/complaints/{case['id']}", json={"citation_amount": "0"}))
    [(to, title, text)] = mail()[before:]
    assert to == "vi@example.com" and "Citation waived" in title and "$50.00" in text


def test_money_given_back_does_not_move_the_day_a_bill_was_paid(admin_client):
    bill = make_bill(admin_client)
    pay(admin_client, bill, "50")
    sql("UPDATE bill_transactions SET created_at = '2026-03-01 18:00+00' WHERE bill_id = %s", bill["id"])
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/refund", json={"refund_amount": "20"}))
    assert reconciled(admin_client, bill)["Paid At"].startswith("2026-03-01")
    ok(agree(admin_client, "POST", f"{BILLS}/{bill['id']}/refund", json={"refund_amount": "30"}))
    assert reconciled(admin_client, bill)["Paid At"] == ""
