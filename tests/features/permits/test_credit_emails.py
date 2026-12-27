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

"""The applicant is emailed about a refund, a waiver and an escrow change."""

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import sign_up
from tests.support.questions import agree


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.fixture()
def applicant(api_app, sent):  # mail is caught before anybody signs up
    return sign_up(api_app)


@pytest.fixture()
def permit(admin_client, applicant, sent):
    made = make_permit(admin_client, applicant)
    sent.clear()
    return made


def add(admin, permit, kind, dollars):
    body = {"entry_type": kind, "description": kind, "amount_dollars": dollars}
    return ok(agree(admin, "POST", f"/api/permits/{permit['id']}/fees", json=body), 201)["fee_entries"][-1]["id"]


def only(sent, applicant):
    mails = to(sent, applicant.user["email"])
    assert len(mails) == 1, [mail["subject"] for mail in mails]
    sent.clear()
    return mails[0]


@pytest.mark.parametrize(("first", "kind", "subject", "words"), [
    ("payment", "refund", "Refund Recorded", ["recorded a refund of $25.00 to you", "Balance due now: $25.00."]),
    (None, "waiver", "Fee Waived", ["waived $25.00 of the fees", "Balance due now: $75.00."]),
    (None, "escrow_deposit", "Escrow Deposit Received", ["received an escrow deposit of $25.00", "Escrow the city holds now: $25.00."]),
    ("escrow_deposit", "escrow_refund", "Escrow Released", ["released $25.00 of the escrow deposit", "Escrow the city holds now: $75.00."]),
])
def test_what_was_recorded_and_what_is_owed_now(admin_client, applicant, permit, sent, first, kind, subject, words):
    if first:
        add(admin_client, permit, first, 100)
        sent.clear()
    entry = add(admin_client, permit, kind, 25)
    mail = only(sent, applicant)
    assert mail["subject"].endswith(f"Permit {permit['permit_number']}: {subject}")
    for part in (*words, permit["property_address"], f"{SITE}/app#my-permits/{permit['id']}"):
        assert part in mail["body"]
    assert ("Escrow" in mail["body"]) == kind.startswith("escrow")

    if kind == "refund":  # a recorded refund cannot be changed
        return
    url = f"/api/permits/{permit['id']}/fees/{entry}"
    ok(admin_client.patch(url, json={"notes": "Check 12"}))
    assert to(sent, applicant.user["email"]) == []
    ok(agree(admin_client, "PATCH", url, json={"amount_dollars": 20}))
    corrected = only(sent, applicant)
    assert corrected["subject"].endswith("Corrected") and "which is now $20.00, on permit" in corrected["body"]
    ok(agree(admin_client, "DELETE", url))
    removed = only(sent, applicant)
    assert removed["subject"].endswith("Removed") and "of $20.00 on permit" in removed["body"]


def test_waiving_a_fee_line_and_charging_it_again(admin_client, applicant, permit, sent):
    line = add(admin_client, permit, "fee", 30)
    sent.clear()
    url = f"/api/permits/{permit['id']}/fees/{line}"
    ok(agree(admin_client, "PATCH", url, json={"status": "waived"}))
    assert "waived $30.00 of the fees" in only(sent, applicant)["body"]
    ok(admin_client.patch(url, json={"status": "unpaid"}))
    assert "removed the fee waiver of $30.00" in only(sent, applicant)["body"]


def test_an_applicant_without_an_address_is_not_emailed(admin_client, applicant, permit, sent):
    sql("UPDATE permits SET applicant_email = '' WHERE id = %s", permit["id"])
    sql("UPDATE users SET email = '' WHERE id = %s", applicant.user["id"])
    add(admin_client, permit, "waiver", 25)
    assert not [m for m in sent if "Fee Waived" in m["subject"]]


@pytest.mark.parametrize(("paid", "said", "unsaid"), [
    (75, ["Paid: $75.00.", "Part of the fee is still unpaid.", "$25.00"], "The fee is still unpaid."),
    (0, ["The fee is still unpaid.", "$100.00"], "Part of the fee"),
    (100, ["Paid: $100.00."], "still unpaid"),
])
def test_an_issued_permit_says_what_is_still_owed(admin_client, applicant, permit, sent, paid, said, unsaid):
    if paid:
        add(admin_client, permit, "payment", paid)
    sql("UPDATE permits SET status = 'approved' WHERE id = %s", permit["id"])
    sent.clear()
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued"}))
    (mail,) = [m for m in to(sent, applicant.user["email"]) if "Issued" in m["subject"]]
    assert all(part in mail["body"] for part in said) and unsaid not in mail["body"], mail["body"]
