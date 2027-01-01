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

"""A bill entered with an email address on file is sent to it: at once, or for a utility bill when staff release it."""

from datetime import date, timedelta

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import clerk, make_account, make_bill, ok, sql, upload_confirmed
from tests.support.questions import agree


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.mark.parametrize(("kind", "called"), [("citation", "Municipal Citation"), ("utility", "Utility Bill"), ("license", "License Renewal"), ("misc", "Misc. Fee")])
def test_a_bill_entered_by_staff(admin_client, sent, kind, called):
    bill = make_bill(admin_client, bill_type=kind, send_email=True, payer_email="dana@example.com", due_date="2099-03-05", description="Water")
    (mail,) = to(sent, "dana@example.com")
    ref = bill["reference_number"]
    assert mail["subject"] == f"[DocketHall] New {called} — {ref}"
    assert "Hello Pat Payer,\n\n" in mail["body"] and "\\n" not in mail["body"]
    assert "$100.00" in mail["body"] and "Due date: 5 Mar 2099." in mail["body"]
    assert SITE in mail["body"] and ref in mail["body"]
    assert "Or contact City Hall to pay." in mail["body"]
    assert ("To contest it" in mail["body"]) == (kind == "citation")
    assert (f"citation {ref} for Water" in mail["body"]) == (kind == "citation") and "statement" not in mail["body"]


@pytest.mark.parametrize("closed", ["", "is_feature_enabled", "is_public_card_enabled"])
def test_a_citation_says_how_to_contest_it(admin_client, sent, monkeypatch, closed):
    ok(admin_client.put("/api/branding", json={"office_address": "1 Town Sq\nOakridge", "office_phone": "651-555-0100"}))
    if closed:
        monkeypatch.setattr(f"app.modules.citations.papers.{closed}", lambda *_: False)
    ref = make_bill(admin_client, bill_type="citation", payer_email="dana@example.com")["reference_number"]
    (mail,) = to(sent, "dana@example.com")
    where = "City Hall (1 Town Sq Oakridge, 651-555-0100)"
    assert (f"go to {SITE}/citations and look up citation number {ref}, then select Contest. Or contact {where}." in mail["body"]) == (not closed)
    assert (f"To contest it or ask for a hearing, contact {where}. Give citation number {ref}." in mail["body"]) == bool(closed)


def test_a_bill_without_an_address_sends_nothing(admin_client, sent):
    make_bill(admin_client)
    assert sent == []


def test_a_utility_bill_entered_by_staff_waits_unless_they_say_otherwise(admin_client, sent):
    waiting = make_bill(admin_client, bill_type="utility", payer_email="dana@example.com")
    assert sent == [] and waiting["notice_held"] is True
    now = make_bill(admin_client, bill_type="utility", payer_email="dana@example.com", send_email=True)
    assert len(to(sent, "dana@example.com")) == 1 and now["notice_held"] is False


def test_nothing_waits_when_there_is_nobody_to_email(admin_client, sent):
    bill = make_bill(admin_client, bill_type="utility")
    assert bill["notice_held"] is False
    assert admin_client.post(f"/api/utilities/bills/{bill['id']}/email").status_code == 404


def test_another_kind_of_bill_can_be_entered_without_an_email(admin_client, sent):
    bill = make_bill(admin_client, payer_email="dana@example.com", send_email=False)
    assert sent == [] and bill["notice_held"] is False


def imported(admin, days=30):
    """A batch with one customer to email, one without an address, and one with nothing to pay."""
    due = date.today() + timedelta(days=days)
    text = (f"account_number,customer_name,customer_email,due_date,previous_balance\nE-1,Ann Able,ann@example.com,{due},100.00\n"
            f"E-2,Bo Able,,{due},50.00\nE-3,Cy Able,cy@example.com,{due},\n")
    return ok(upload_confirmed(admin, "/api/utilities/import-csv", text), 201)


def held(admin, batch):
    return next(b["held_count"] for b in ok(admin.get("/api/utilities/batches")) if b["batch_id"] == batch["batch_id"])


def test_an_imported_batch_is_emailed_once_and_only_when_staff_release_it(admin_client, sent):
    batch = imported(admin_client)
    assert [b["notice_held"] for b in batch["bills"]] == [True, False, False]
    assert sent == [] and held(admin_client, batch) == 1
    url = f"/api/utilities/batches/{batch['batch_id']}/email"
    assert ok(agree(admin_client, "POST", url)) == {"emailed": 1}
    (mail,) = sent
    assert mail["to"] == ["ann@example.com"] and "$100.00" in mail["body"] and SITE in mail["body"]
    assert batch["bills"][0]["reference_number"] in mail["body"]
    assert held(admin_client, batch) == 0
    assert agree(admin_client, "POST", url).status_code == 404 and len(sent) == 1
    assert list(sql("SELECT actor_username, target_type, target_id, summary FROM core_audit_log WHERE action = 'utilities.release_statements'")) == [
        "admin", "utility_batch", batch["batch_id"], "Emailed 1 utility statement to customers"]


def test_releasing_one_batch_leaves_the_others_waiting(admin_client, sent):
    first, second = imported(admin_client), imported(admin_client, days=60)
    alone = make_bill(admin_client, bill_type="utility", payer_email="dana@example.com")
    assert [held(admin_client, b) for b in (first, second)] == [0, 1]  # the second one replaced the first
    ok(admin_client.post(f"/api/utilities/bills/{alone['id']}/email"))
    assert [m["to"] for m in sent] == [["dana@example.com"]] and held(admin_client, second) == 1
    assert agree(admin_client, "POST", f"/api/utilities/batches/{first['batch_id']}/email").status_code == 404
    assert agree(admin_client, "POST", "/api/utilities/batches/%20/email").status_code == 404
    assert len(sent) == 1


def test_a_generated_statement_waits_and_says_what_is_left_to_pay(admin_client, sent):
    account = make_account(admin_client, customer_email="lee@example.com")
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": account["id"], "due_date": "2099-03-05", "line_items_override": [{"label": "Water", "amount": "20.00"}]}), 201)
    assert sent == [] and bill["notice_held"] is True
    ok(agree(admin_client, "POST", f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "5"}))
    ok(agree(admin_client, "POST", f"/api/utilities/bills/{bill['id']}/email"))
    (mail,) = [m for m in to(sent, "lee@example.com") if "New Utility Bill" in m["subject"]]
    assert "Amount due: $15.00." in mail["body"] and "Due date: 5 Mar 2099." in mail["body"]
    audited = tuple(sql("SELECT target_type, target_id FROM core_audit_log WHERE action = 'utilities.release_statements'"))
    assert audited == ("municipal_bills", str(bill["id"]))


def test_a_bill_paid_meanwhile_is_not_emailed(admin_client, sent):
    bill = make_bill(admin_client, bill_type="utility", payer_email="dana@example.com")
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "100"}))
    sent.clear()
    assert admin_client.post(f"/api/utilities/bills/{bill['id']}/email").status_code == 404
    assert sent == []


def test_only_utility_bills_are_released_here(admin_client, sent):
    citation = make_bill(admin_client, payer_email="dana@example.com")
    sql("UPDATE municipal_bills SET notice_held = TRUE WHERE id = %s", citation["id"])
    sent.clear()
    assert admin_client.post(f"/api/utilities/bills/{citation['id']}/email").status_code == 404
    assert sent == []


def test_nothing_is_released_while_mail_is_off(admin_client):
    batch = imported(admin_client)
    res = agree(admin_client, "POST", f"/api/utilities/batches/{batch['batch_id']}/email")
    assert res.status_code == 409 and "Outgoing email is not set up" in res.json()["detail"]
    assert held(admin_client, batch) == 1


def test_only_utility_staff_release_statements_and_never_in_a_demo(admin_client, sent, monkeypatch):
    batch = imported(admin_client)
    bill = batch["bills"][0]["id"]
    urls = [f"/api/utilities/batches/{batch['batch_id']}/email", f"/api/utilities/bills/{bill}/email"]
    assert [clerk("citations.manage").post(url).status_code for url in urls] == [403, 403]
    monkeypatch.setenv("DEMO_MODE", "true")
    assert [admin_client.post(url).status_code for url in urls] == [403, 403]
    monkeypatch.delenv("DEMO_MODE")
    assert to(sent, "ann@example.com") == []
    assert ok(agree(clerk("utilities.manage"), "POST", urls[0])) == {"emailed": 1}
    assert len(to(sent, "ann@example.com")) == 1
