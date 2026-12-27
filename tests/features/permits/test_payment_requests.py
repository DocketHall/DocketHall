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

"""Asking applicants to pay a permit fee."""

from __future__ import annotations

import pytest

from tests.support.questions import agree
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail



def test_build_external_payment_url_cpteller_prefill():
    import urllib.parse

    from app.modules.permits.notices import build_external_payment_url

    base = "https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP"
    url = build_external_payment_url(
        base,
        {
            "permit_number": "PRM-2026-0042",
            "fee_amount": "$120.00",
            "applicant_name": "Jane Resident",
            "property_address": "101 Oakridge Ln",
            "applicant_email": "jane@example.com",
            "applicant_phone": "651-555-0100",
        },
    )
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert qs["op"] == ["DEMO_PORTAL_OP"]
    assert qs["Account"] == ["~PRM-2026-0042"]
    assert qs["Comments"] == ["PRM-2026-0042"]
    assert qs["Amount"] == ["120.00"]
    # The payer's own details never go in a web address, which logs and histories keep.
    assert set(qs) == {"op", "Account", "Comments", "Amount"}

    # Complex fee string should omit Amount rather than guessing
    url2 = build_external_payment_url(
        base,
        {"permit_number": "PRM-2026-0043", "fee_amount": "$120 + $3,500 refundable escrow"},
    )
    qs2 = urllib.parse.parse_qs(urllib.parse.urlsplit(url2).query)
    assert qs2["Account"] == ["~PRM-2026-0043"]
    assert "Amount" not in qs2

    # Non-CP-Teller URLs are returned unchanged
    other = "https://payments.example.org/pay"
    assert build_external_payment_url(other, {"permit_number": "PRM-2026-0044"}) == other


def test_permit_payment_request_sent_only_when_fee_known(admin_client, monkeypatch):
    """Submitting with no fee omits payment request; setting fee later sends payment request."""
    sent = []

    def _capture_email(to_emails, subject, body, **kwargs):
        sent.append({"to": to_emails, "subject": subject, "body": body})
        return len(to_emails)

    monkeypatch.setattr("app.modules.permits.applications.send_direct_email", _capture_email)
    monkeypatch.setattr("app.modules.permits.routes.send_direct_email", _capture_email)
    monkeypatch.setattr("app.modules.permits.notices.send_direct_email", _capture_email)

    # Configure external payment_url so we can verify link suppression/inclusion
    cat_res = admin_client.get("/api/permits/admin/catalog")
    assert cat_res.status_code == 200
    orig_settings = cat_res.json()["settings"]
    admin_client.put(
        "/api/permits/admin/settings",
        json={
            **orig_settings,
            "payment_url": "https://secure.cpteller.com/terminal/portal/?op=TEST123",
            "payment_instructions": "Pay online or at City Hall.",
        },
    )

    try:
        t_res = admin_client.post(
            "/api/permits/admin/types",
            json={"name": "Delayed Fee Type", "kind": "construction", "sort_order": 98},
        )
        assert t_res.status_code == 201
        ptype_id = t_res.json()["id"]

        u_res = admin_client.post(
            "/api/permits/admin/uses",
            json={"permit_type_id": ptype_id, "name": "Variable Scope", "fee_amount": "", "sort_order": 1},
        )
        assert u_res.status_code == 201
        puse_id = u_res.json()["id"]

        # 1. Submit with no fee -> confirmation email must NOT include payment link
        sub = admin_client.post(
            "/api/permits",
            json={
                "permit_type_id": ptype_id,
                "permit_use_id": puse_id,
                "applicant_name": "Alex Applicant",
                "applicant_email": "alex@example.com",
                "property_address": "202 Oak St",
                "accepted_terms": True,
            },
        )
        assert sub.status_code == 201, sub.text
        pid = sub.json()["id"]
        assert len(sent) == 1
        assert "Permit Application Received" in sent[0]["subject"]
        assert "Pay online:" not in sent[0]["body"]
        assert "Fee Amount:" not in sent[0]["body"]

        # 2. Staff sets fee_amount later while unpaid -> payment request email IS sent
        sent.clear()
        upd = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$175.00"})
        assert upd.status_code == 200, upd.text
        assert len(sent) == 1
        assert sent[0]["to"] == ["alex@example.com"]
        assert "Payment Request for Permit" in sent[0]["subject"]
        assert "$175.00" in sent[0]["body"]
        assert "Amount=175.00" in sent[0]["body"]

        # 3. Staff adds a fee ledger entry -> payment request email IS sent with updated balance
        sent.clear()
        fee_res = admin_client.post(
            f"/api/permits/{pid}/fees",
            json={"entry_type": "fee", "description": "Plan Review", "amount_dollars": 25.0},
        )
        assert fee_res.status_code == 201, fee_res.text
        assert len(sent) == 1
        assert "Payment Request for Permit" in sent[0]["subject"]
        assert "$25.00" in sent[0]["body"]

        # 4. Staff records the payment -> NO payment request sent
        sent.clear()
        paid_upd = agree(
            admin_client, "POST", f"/api/permits/{pid}/fees",
            json={"entry_type": "payment", "description": "Check", "amount_dollars": 200.0},
        )
        assert paid_upd.status_code == 201, paid_upd.text
        assert paid_upd.json()["payment_status"] == "paid"
        assert len(sent) == 0
    finally:
        admin_client.put("/api/permits/admin/settings", json=orig_settings)


def _requests_for_payment(sent):
    return [subject for _, subject, _ in sent if "Payment Request" in subject]


def test_a_calculated_fee_asks_the_applicant_to_pay_it(admin_client, applicant_client, monkeypatch):
    sql("UPDATE users SET email = 'alex@example.com', email_verified = TRUE WHERE role = 'applicant'")
    permit = make_permit(admin_client, applicant_client, fee="")
    sent = catch_mail(monkeypatch)
    url = f"/api/permits/{permit['id']}/fees/calculate"
    body = {"square_feet": 100, "rate_per_sqft": 2, "plan_review_pct": 0}
    ok(admin_client.post(url, json=body))
    assert _requests_for_payment(sent) == []
    ok(admin_client.post(url, json={**body, "add_to_ledger": True}))
    [subject] = _requests_for_payment(sent)
    assert "$200.00" in subject


@pytest.mark.parametrize(("listed", "upfront", "told"), [("$100.00", 0, "$100.00"), ("Free", 0, ""), ("$100.00", None, "")])
def test_staff_are_told_of_a_listed_fee_that_was_not_charged(admin_client, applicant_client, listed, upfront, told):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Listed"}), 201)
    use = ok(admin_client.post("/api/permits/admin/uses", json={
        "permit_type_id": kind["id"], "name": "Shed", "fee_amount": listed, "upfront_fee_cents": upfront}), 201)
    permit = ok(applicant_client.post("/api/permits", json={
        "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Alex",
        "property_address": "4 Elm St", "accepted_terms": True}), 201)
    url = f"/api/permits/{permit['id']}"
    assert ok(admin_client.get(url))["unassessed_listed_fee"] == told
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", permit["id"])
    assert ok(admin_client.get(url))["unassessed_listed_fee"] == ""
    sql("UPDATE permits SET status = 'submitted' WHERE id = %s", permit["id"])
    assert ok(applicant_client.get(url))["unassessed_listed_fee"] == ""
    for change in ({"status": "denied", "review_notes": "No."}, {"status": "under_review", "payment_status": "waived"}):
        ok(agree(admin_client, "PATCH", url, json=change))
        assert ok(admin_client.get(url))["unassessed_listed_fee"] == ""


def test_a_charged_permit_has_no_unassessed_fee(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$100.00")
    url = f"/api/permits/{permit['id']}"
    sql("UPDATE permits SET fee_amount = '' WHERE id = %s", permit["id"])
    assert ok(admin_client.get(url))["unassessed_listed_fee"] == "$100.00"
    ok(admin_client.post(f"{url}/fees", json={"description": "Fee", "amount_dollars": 5}), 201)
    sql("UPDATE permits SET fee_amount = '' WHERE id = %s", permit["id"])
    assert ok(admin_client.get(url))["unassessed_listed_fee"] == ""


def test_a_fee_paid_as_it_is_entered_asks_for_nothing(admin_client, applicant_client, monkeypatch):
    sql("UPDATE users SET email = 'alex@example.com', email_verified = TRUE WHERE role = 'applicant'")
    permit = make_permit(admin_client, applicant_client, fee="")
    sent = catch_mail(monkeypatch)
    paid = {"description": "Fee", "amount_dollars": 5, "status": "paid", "amount_paid_dollars": 5}
    ok(admin_client.post(f"/api/permits/{permit['id']}/fees", json=paid), 201)
    assert _requests_for_payment(sent) == []
