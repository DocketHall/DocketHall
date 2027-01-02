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

"""Before a bill is paid, waived, refunded, reopened or deleted, the server names it, the amount and who is emailed."""

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import held, make_bill, ok, sql, upload
from tests.support.questions import agree, question as asked

BILLS = "/api/payments/bills"
PAT = "pat@example.com"


@pytest.fixture()
def bill(admin_client):
    mail_settings()
    made = make_bill(admin_client, reference_number="B-1", bill_type="misc", payer_email=PAT)
    sql("DELETE FROM core_outbox")
    return made


def url(made):
    return f"{BILLS}/{made['id']}"


def pay(admin, made, amount):
    return ok(admin.post(f"{url(made)}/record-payment", json={"payment_amount": amount}))


def stored(made):
    return sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", made["id"])


def outbox():
    return sql("SELECT count(*) FROM core_outbox")[0]


@pytest.mark.parametrize(("status", "title", "lines"), [
    ("paid", "Mark bill B-1 as paid?", ["A payment of $60.00 is recorded.", f"{PAT} is emailed a receipt."]),
    ("waived", "Waive bill B-1?", ["$60.00 will no longer be owed.", f"{PAT} is emailed about it."]),
])
def test_a_bill_is_settled_only_after_a_question(admin_client, bill, status, title, lines):
    pay(admin_client, bill, "40")
    before = outbox()
    question = asked(admin_client.patch(url(bill), json={"payment_status": status}))
    assert (question["title"], question["because"]) == (title, lines)
    assert (stored(bill), outbox()) == (("partial", 4000), before)
    saved = ok(agree(admin_client, "PATCH", url(bill), json={"payment_status": status}))
    assert (saved["payment_status"], saved["told"], outbox()) == (status, f"{PAT} was emailed.", before + 1)
    # It is so already, and nothing is asked about it again.
    ok(admin_client.patch(url(bill), json={"notes": "Called"}))


@pytest.mark.parametrize("status", ["paid", "waived"])
def test_staff_are_asked_to_tell_a_payer_who_gets_no_email(admin_client, status):
    unmailed = make_bill(admin_client, payer_email=PAT)
    assert asked(admin_client.patch(url(unmailed), json={"payment_status": status}))["because"][1] == (
        "Outgoing email is not set up, so tell them yourself.")
    assert ok(agree(admin_client, "PATCH", url(unmailed), json={"payment_status": status}))["told"].startswith("No email was sent")
    mail_settings()
    nobody = make_bill(admin_client, payer_email="")
    missing = "No email address was given or confirmed, so tell them yourself."
    assert asked(admin_client.patch(url(nobody), json={"payment_status": status}))["because"][1] == missing
    assert ok(agree(admin_client, "PATCH", url(nobody), json={"payment_status": status}))["told"] == missing


def test_a_waiver_the_customer_was_never_told_of_names_nobody(admin_client, bill):
    sql("UPDATE municipal_bills SET notice_held = TRUE WHERE id = %s", bill["id"])
    assert asked(admin_client.patch(url(bill), json={"payment_status": "waived"}))["because"] == [
        "$100.00 will no longer be owed."]


@pytest.mark.parametrize("status", ["paid", "waived"])
def test_nothing_is_asked_when_no_money_is_at_stake(admin_client, bill, status):
    sql("UPDATE municipal_bills SET amount_paid_cents = 10000 WHERE id = %s", bill["id"])
    assert ok(admin_client.patch(url(bill), json={"payment_status": status}))["payment_status"] == status


def test_other_changes_to_a_bill_ask_nothing(admin_client, bill):
    saved = ok(admin_client.patch(url(bill), json={"amount_due": "90", "description": "Weeds"}))
    assert (saved["amount_due"], saved["told"]) == ("$90.00", "")


@pytest.mark.parametrize(("decision", "payment", "title", "button", "lines"), [
    ("dismissed", {"payment_status": "waived"}, "Dismiss bill B-1?", "Dismiss and waive", ["$100.00 will no longer be owed."]),
    ("dismissed", {}, "Dismiss bill B-1?", "Save the decision", []),
    ("waived", {"payment_status": "waived"}, "Waive bill B-1?", "Dismiss and waive", ["$100.00 will no longer be owed."]),
])
def test_dropping_a_contested_bill_asks_once(admin_client, bill, decision, payment, title, button, lines):
    ok(admin_client.patch(url(bill), json={"dispute_status": "contested"}))
    question = asked(admin_client.patch(url(bill), json={"dispute_status": decision, **payment}))
    assert (question["title"], question["button"]) == (title, button)
    assert question["because"] == [*lines, f"{PAT} is emailed the decision and your notes."]
    assert ok(agree(admin_client, "PATCH", url(bill), json={"dispute_status": decision, **payment}))["told"] == f"{PAT} was emailed."


def test_a_dismissed_bill_that_was_paid_forgives_nothing(admin_client, bill):
    ok(admin_client.patch(url(bill), json={"dispute_status": "contested"}))
    sql("UPDATE municipal_bills SET amount_paid_cents = 10000 WHERE id = %s", bill["id"])
    question = asked(admin_client.patch(url(bill), json={"dispute_status": "dismissed", "payment_status": "waived"}))
    assert (question["button"], len(question["because"])) == ("Save the decision", 2)
    assert question["because"][0].startswith("$100.00 was already paid.")


def test_an_upheld_contest_can_be_decided_again_so_nothing_is_asked(admin_client, bill):
    ok(admin_client.patch(url(bill), json={"dispute_status": "contested"}))
    assert ok(admin_client.patch(url(bill), json={"dispute_status": "upheld"}))["told"] == f"{PAT} was emailed."


def test_a_new_bill_and_a_payment_say_whether_the_payer_was_emailed(admin_client, bill):
    body = {"bill_type": "misc", "payer_name": "Pat", "amount_due": "5"}
    assert ok(admin_client.post(BILLS, json=body), 201)["told"] == "No email address was given or confirmed, so tell them yourself."
    assert ok(admin_client.post(BILLS, json={**body, "payer_email": PAT}), 201)["told"] == f"{PAT} was emailed."
    assert ok(admin_client.post(BILLS, json={**body, "payer_email": PAT, "send_email": False}), 201)["told"] == ""
    assert pay(admin_client, bill, "10")["told"] == f"{PAT} was emailed."


@pytest.mark.parametrize(("paid", "refund", "more", "owed"), [
    ("100", "100", {}, "The payer will owe $100.00 on it."),
    ("100", "30", {}, "The payer will owe $30.00 on it."),
    ("100", "100", {"cancel_debt": True}, "Nothing will be owed on it."),
])
def test_a_refund_says_what_is_owed_afterwards(admin_client, bill, paid, refund, more, owed):
    pay(admin_client, bill, paid)
    body = {"refund_amount": refund, **more}
    question = asked(admin_client.post(f"{url(bill)}/refund", json=body))
    assert (question["title"], question["because"][0]) == (f"Record a refund of ${refund}.00 on bill B-1?", owed)
    assert stored(bill) == ("paid", 10000)
    ok(agree(admin_client, "POST", f"{url(bill)}/refund", json=body))


def test_a_bill_is_reopened_only_with_a_reason_that_is_kept(admin_client, bill):
    ok(agree(admin_client, "PATCH", url(bill), json={"payment_status": "waived"}))
    question = asked(admin_client.post(f"{url(bill)}/reopen"))
    assert (question["title"], question["because"]) == ("Reopen bill B-1?", ["$100.00 will be owed again."])
    assert question["reason"]
    assert ok(agree(admin_client, "POST", f"{url(bill)}/reopen", reason="Waived by mistake"))["payment_status"] == "unpaid"
    assert "(Waived by mistake)" in sql("SELECT summary FROM core_audit_log WHERE action = 'bill.reopened'")[0]


def test_deleting_a_bill_names_it_and_its_amount(admin_client, bill):
    question = asked(admin_client.delete(url(bill)))
    assert (question["title"], question["because"]) == ("Delete bill B-1?", ["It is for $100.00.", "This cannot be undone."])
    assert stored(bill) == ("unpaid", None)
    ok(agree(admin_client, "DELETE", url(bill)))
    assert stored(bill) is None


@pytest.mark.parametrize(("body", "title", "line"), [
    ({"action": "refunded"}, "Take the online payment of $100.00 off this list?", "No bill is credited and no money is returned."),
    ({"action": "other", "note": "Sent a check"}, "Take the online payment of $100.00 off this list?", "No bill is credited and no money is returned."),
    ({"action": "apply_to_bill", "reference_number": "B-1"}, "Apply the online payment of $100.00 to bill B-1?", f"{PAT} is emailed a receipt."),
])
def test_a_held_payment_leaves_the_list_only_after_a_question(admin_client, bill, body, title, line):
    sql("INSERT INTO unapplied_payments (session_id, item_type, item_id, bill_type, amount_cents) VALUES ('cs_held', 'bill', 99, 'misc', 10000)")
    [payment] = held(admin_client, "cs_held")
    question = asked(admin_client.post(f"/api/payments/unapplied/{payment['id']}/resolve", json=body))
    assert (question["title"], question["because"]) == (title, [line, "This cannot be undone."])
    assert len(held(admin_client, "cs_held")) == 1
    ok(agree(admin_client, "POST", f"/api/payments/unapplied/{payment['id']}/resolve", json=body))
    assert held(admin_client, "cs_held") == []


def test_the_reversal_list_says_what_leaving_it_does(admin_client):
    sql("INSERT INTO payment_reversals (stripe_id, kind, session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason) "
        "VALUES ('dp_0', 'dispute', 'cs_0', 'bill', 1, 'misc', 'B-0', 1100, 'usd', 'Disputed'), "
        "('dp_1', 'dispute', 'cs_1', 'bill', 1, 'misc', 'B-1', 2500, 'usd', 'Disputed')")
    [row] = [r for r in ok(admin_client.get("/api/payments/reversals")) if r["stripe_id"] == "dp_1"]
    question = asked(admin_client.post(f"/api/payments/reversals/{row['id']}/resolve", json={"note": "Sent evidence"}))
    assert question["title"] == "Take the reversed payment of $25.00 (dp_1) off this list?"
    assert len(ok(admin_client.get("/api/payments/reversals"))) == 2


def test_clearing_the_fine_of_a_case_asks_before_its_citation_is_waived(admin_client, anon_client):
    case = ok(anon_client.post("/api/complaints/public", json={"conduct_description": "Tall grass"}))
    path = f"/api/complaints/{case['id']}"
    ok(admin_client.patch(path, json={"citation_amount": "50"}))
    question = asked(admin_client.patch(path, json={"citation_amount": ""}))
    assert question["title"].startswith("Remove the fine of $50.00 from complaint ")
    line, told = question["because"]
    assert told == "No email address was given or confirmed, so tell them yourself."
    assert line.startswith("Its citation CIT-") and line.endswith(" is waived, so $50.00 will no longer be owed.")
    assert ok(admin_client.get(path))["citation_amount"] == "$50.00"


@pytest.mark.parametrize("mail_on", [True, False])
def test_an_import_of_new_bills_asks_only_before_it_emails_a_group(admin_client, mail_on):
    if mail_on:
        mail_settings()
    path = f"{BILLS}/import-csv"
    head = "bill_type,payer_name,payer_email,amount_due\n"
    one, two = f"{head}misc,Pat,a@example.com,5\n", f"{head}misc,Pat,a@example.com,5\nmisc,Sam,b@example.com,5\n"
    assert ok(upload(admin_client, path, one, send_emails="true"))["created"] == 1
    res = upload(admin_client, path, two, send_emails="true")
    if mail_on:
        assert (asked(res)["title"], asked(res)["because"]) == ("Import 2 bills?", ["2 emails will be sent to payers."])
        assert sql("SELECT count(*) FROM municipal_bills") == (1,)
    assert ok(upload(admin_client, path, two) if mail_on else res)["created"] == 2
