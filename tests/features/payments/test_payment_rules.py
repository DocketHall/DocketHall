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

"""Payment rules."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

import pytest
from app.payments import stripe_api
from app.db import pool
from app.modules.citations.bills import bill_fine
from app.limits import lookup_guard
from tests.support.questions import agree
from tests.support.payments import post_bill
from tests.support.pdf_files import small_pdf

WEBHOOK_SECRET = "whsec_test_rules"

def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _ok(res, status=200):
    assert res.status_code == status, res.text
    return res.json()

@pytest.fixture()
def pay(anon_client, monkeypatch):
    """Deliver a signed Stripe webhook for a captured payment."""
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))

    def send(item_type: str, item_id: int, cents: int) -> str:
        session_id = f"cs_test_{uuid.uuid4().hex}"
        raw = json.dumps({
            "type": "checkout.session.completed",
            "data": {"object": {
                "id": session_id, "currency": "usd", "amount_total": cents, "payment_status": "paid",
                "metadata": {"item_type": item_type, "item_id": str(item_id), "tenant_slug": "default"},
            }},
        }).encode()
        ts = str(int(time.time()))
        sig = hmac.new(WEBHOOK_SECRET.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
        res = anon_client.post("/api/payments/webhook", content=raw, headers={"stripe-signature": f"t={ts},v1={sig}"})
        assert res.status_code == 200, res.text
        return session_id

    return send

def _held(admin, session_id):
    return [p for p in _ok(admin.get("/api/payments/unapplied")) if p["session_id"] == session_id]

def _catalog(admin, fee="$100.00", **type_fields):
    tag = _uid()
    t = _ok(admin.post("/api/permits/admin/types", json={"name": f"Type {tag}", **type_fields}), 201)
    u = _ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": t["id"], "name": f"Use {tag}", "fee_amount": fee}), 201)
    return {"permit_type_id": t["id"], "permit_use_id": u["id"]}

def _permit(client, catalog, **fields):
    return _ok(client.post("/api/permits", json={
        **catalog, "applicant_name": "Alex Applicant", "property_address": f"{uuid.uuid4().int % 90000 + 10000} Rule St",
        "accepted_terms": True, **fields,
    }), 201)

def _draft(client, catalog, **fields):
    draft = _permit(client, catalog, save_as_draft=True, **fields)
    assert draft["status"] == "draft"
    return draft

def _sql(query, *params):
    with pool.connection() as conn:
        cur = conn.execute(query, params)
        return cur.fetchone() if cur.description else None

def _paid_draft(admin, client, catalog):
    draft = _draft(client, catalog)
    payment = {"entry_type": "payment", "description": "Counter", "amount_dollars": 20}
    assert agree(admin, "POST", f"/api/permits/{draft['id']}/fees", json=payment).status_code == 201
    return draft

PDF = small_pdf()

@pytest.fixture()
def sent(monkeypatch):
    mails = []

    def capture(to_emails, subject, body, **kwargs):
        mails.append({"to": to_emails, "subject": subject, "body": body, **kwargs})
        return len(to_emails)

    for mod in ("permits.applications.applying", "permits.routes", "permits.notices", "permits.status.changes", "reservations.program_mail"):
        monkeypatch.setattr(f"app.modules.{mod}.send_direct_email", capture)
    return mails

def _me(client) -> dict:
    return _ok(client.get("/api/me"))

def _verify_email(client) -> str:
    me = _me(client)
    me = me.get("user", me)
    _sql("UPDATE users SET email_verified = TRUE WHERE username = %s", me["username"])
    return _sql("SELECT email FROM users WHERE username = %s", me["username"])[0]

def _staff(admin, client, *, title="", permissions=("permits.manage",)):
    """Turn the registered applicant behind `client` into a staff member."""
    me = _me(client)
    username = me.get("user", me)["username"]
    _sql(
        "UPDATE users SET role = 'non_admin_staff', title = %s, permissions = %s::jsonb WHERE username = %s",
        title, json.dumps(list(permissions)), username,
    )

def _bill(admin, **over):
    return post_bill(admin, {"bill_type": "utility", "payer_name": "Jane Doe", "amount_due": "$84.17", **over})

def _lookup(client, q, verify=""):
    return client.get("/api/payments/bills/public-lookup", params={"q": q, "verify": verify})

def _program(admin, fee="$0.00", capacity=1):
    return _ok(admin.post("/api/calendar/programs", json={
        "title": f"Camp {_uid()}", "start_date": "2099-06-01", "capacity": capacity, "fee_amount": fee}), 201)["id"]

def _register(client, program_id, email="", **over):
    return _ok(client.post(f"/api/calendar/programs/{program_id}/register", json={
        "participant_name": f"Kid {_uid()}", "contact_email": email, "contact_phone": "555-0100", **over}), 201)

def _expire(reg):
    _sql("UPDATE program_registrations SET hold_expires_at = now() - interval '1 minute' WHERE id = %s AND hold_expires_at IS NOT NULL", reg["id"])

def _status(reg):
    return _sql("SELECT status FROM program_registrations WHERE id = %s", reg["id"])[0]


def test_draft_permit_cannot_be_paid_and_a_late_payment_is_held(admin_client, applicant_client, pay):
    draft = _draft(applicant_client, _catalog(admin_client))
    refused = applicant_client.post("/api/payments/checkout", json={"item_type": "permit", "item_id": draft["id"]})
    assert refused.status_code == 400 and "Submit" in refused.json()["detail"]

    held = _held(admin_client, pay("permit", draft["id"], 10000))
    assert [(p["amount_cents"], p["reason"]) for p in held] == [(10000, "permit application has not been submitted")]
    assert _ok(admin_client.get(f"/api/permits/{draft['id']}"))["payment_status"] == "unpaid"


def test_every_online_permit_payment_is_in_the_ledger(admin_client, applicant_client, pay):
    permit = _permit(applicant_client, _catalog(admin_client, pricing_mode="quote_required"))
    pay("permit", permit["id"], 10000)
    entries = _ok(admin_client.get(f"/api/permits/{permit['id']}"))["fee_entries"]
    assert sorted((e["entry_type"], e["amount_cents"]) for e in entries) == [("fee", 10000), ("payment", 10000)]


def test_paid_draft_keeps_its_type_and_owes_only_the_difference(admin_client, applicant_client):
    cheap = _catalog(admin_client, fee="$20.00")
    dear = _catalog(admin_client, fee="$900.00")
    draft = _paid_draft(admin_client, applicant_client, cheap)
    refused = applicant_client.patch(f"/api/permits/{draft['id']}/draft", json=dear)
    assert refused.status_code == 409, refused.text
    assert agree(applicant_client, "DELETE", f"/api/permits/{draft['id']}").status_code == 409

    # The payment counts once: the fee is settled and is not asked for again.
    done = _ok(applicant_client.post(f"/api/permits/{draft['id']}/submit", json={"accepted_terms": True}))
    assert done["payment_status"] == "paid"
    assert (done["fee_summary"]["payments_cents"], done["fee_summary"]["balance_due_cents"]) == (2000, 0)


def test_paid_draft_of_a_fixed_fee_type_is_credited(admin_client, applicant_client):
    catalog = _catalog(admin_client, fee="$20.00", pricing_mode="fixed_instant", base_fee_cents=5000)
    draft = _paid_draft(admin_client, applicant_client, catalog)
    done = _ok(applicant_client.post(f"/api/permits/{draft['id']}/submit", json={"accepted_terms": True}))
    summary = done["fee_summary"]
    assert (summary["fees_assessed_cents"], summary["payments_cents"], summary["balance_due_cents"]) == (5000, 2000, 3000)
    assert done["payment_status"] == "unpaid"


def test_permit_shows_the_registered_contractor(admin_client, applicant_client):
    c = _ok(admin_client.post("/api/permits/contractors", json={"license_number": f"L-{_uid()}", "business_name": "Real Builders"}), 201)
    permit = _permit(applicant_client, _catalog(admin_client), contractor_id=c["id"], contractor_name="Someone Else", contractor_license="X-1")
    assert (permit["contractor_name"], permit["contractor_license"]) == ("Real Builders", c["license_number"])


def test_survey_access_needs_staff_to_confirm_the_parcel(admin_client, applicant_client):
    parcel_id, address = f"PID-{_uid()}", f"{uuid.uuid4().int % 90000 + 10000} Survey Rd"
    parcel = _ok(admin_client.post("/api/permits/parcels", json={"parcel_id": parcel_id, "address": address}), 201)
    survey = _ok(admin_client.post(
        f"/api/permits/parcels/{parcel['id']}/surveys", data={"survey_type": "boundary"}, files={"file": ("s.pdf", PDF, "application/pdf")},
    ), 201)
    permit = _permit(applicant_client, _catalog(admin_client), property_address=address, parcel_id=parcel_id)
    # Issued on payment, without staff review of the property.
    _sql("UPDATE permits SET status = 'issued' WHERE id = %s", permit["id"])

    lookup = f"/api/permits/surveys/lookup?parcel_id={parcel_id}"
    survey_id = _sql("SELECT id FROM property_surveys WHERE property_id = %s", parcel["id"])[0]
    assert survey
    assert _ok(applicant_client.get(lookup))["count"] == 0
    assert applicant_client.get(f"/api/permits/surveys/{survey_id}/download").status_code in (403, 404)
    _ok(applicant_client.post(
        f"/api/permits/{permit['id']}/documents", data={"doc_category": "Survey", "title": "Mine"}, files={"file": ("m.pdf", PDF, "application/pdf")},
    ), 201)
    assert _sql("SELECT COUNT(*) FROM property_surveys WHERE property_id = %s", parcel["id"])[0] == 1

    confirmed = _ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"parcel_verified": True}))
    assert confirmed["parcel_verified"] is True
    assert _ok(applicant_client.get(lookup))["count"] == 2  # the applicant's own survey is now on file too
    assert applicant_client.get(f"/api/permits/surveys/{survey_id}/download").status_code == 200


def test_applicant_cannot_confirm_their_own_parcel(admin_client, applicant_client):
    permit = _permit(applicant_client, _catalog(admin_client))
    assert applicant_client.patch(f"/api/permits/{permit['id']}", json={"parcel_verified": True}).status_code == 403


def test_permit_mail_goes_only_to_a_verified_or_staff_entered_address(admin_client, applicant_client, sent):
    catalog = _catalog(admin_client)
    _permit(applicant_client, catalog, applicant_email="stranger@example.net")
    assert not [m for m in sent if "stranger@example.net" in m["to"]]

    own = _verify_email(applicant_client)
    permit = _permit(applicant_client, catalog, applicant_email="stranger@example.net")
    assert [m["to"] for m in sent if own in m["to"]]
    assert not [m for m in sent if "stranger@example.net" in m["to"]]

    sent.clear()
    _ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"applicant_email": "spouse@example.net"}))
    _ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "under_review"}))
    assert any("spouse@example.net" in m["to"] for m in sent)

    sent.clear()
    _permit(admin_client, catalog, applicant_email="counter@example.net")
    assert any("counter@example.net" in m["to"] for m in sent)


def test_staff_only_fields_are_hidden_from_the_applicant(admin_client, applicant_client):
    permit = _permit(applicant_client, _catalog(admin_client))
    pid = permit["id"]
    _ok(agree(admin_client, "POST", f"/api/permits/{pid}/fees", json={"entry_type": "fee", "description": "Extra", "amount_dollars": 5, "notes": "internal note"}), 201)
    _sql(
        "UPDATE permits SET assigned_to = 'reviewer1', "
        "planning_data = '{\"abutting_owners\": [{\"name\": \"Neighbor\", \"address\": \"\", \"parcel_id\": \"\"}], \"agenda_backlog_id\": 4, \"zoning_district\": \"R1\"}' WHERE id = %s", pid,
    )
    mine = _ok(applicant_client.get(f"/api/permits/{pid}"))
    staff = _ok(admin_client.get(f"/api/permits/{pid}"))
    assert mine["assigned_to"] == "" and staff["assigned_to"] == "reviewer1"
    assert mine["planning_data"] == {"zoning_district": "R1"} and "abutting_owners" in staff["planning_data"]
    assert {(e["notes"], e["recorded_by"]) for e in mine["fee_entries"]} == {("", "")}
    assert "internal note" in {e["notes"] for e in staff["fee_entries"]}
    assert "internal note" not in applicant_client.get("/api/permits/mine").text


def test_as_built_decision_needs_the_configured_role(admin_client, applicant_client, anon_client):
    catalog = _catalog(admin_client, requires_as_built=True, as_built_approver_role="city_engineer")
    permit = _permit(admin_client, catalog)
    _sql("UPDATE permits SET as_built_status = 'under_review' WHERE id = %s", permit["id"])
    _sql("INSERT INTO permit_documents (permit_id, doc_category, title, filename, content_type, size_bytes, object_key, uploaded_by) "
         "VALUES (%s, 'As-Built', 'Plan', 'plan.pdf', 'application/pdf', 1, 'none', 'alex')", permit["id"])
    url = f"/api/permits/{permit['id']}/as-built/review"
    _staff(admin_client, applicant_client, title="Permit Technician")
    refused = applicant_client.post(url, json={"action": "approve"})
    assert refused.status_code == 403 and "City Engineer" in refused.json()["detail"]
    _staff(admin_client, applicant_client, title="Assistant City Engineer")
    assert _ok(agree(applicant_client, "POST", url, json={"action": "approve"}))["as_built_status"] == "approved"


def test_account_lookup_needs_a_reference_street_number_or_name(admin_client, anon_client):
    acct = f"ACCT-{_uid()}"
    bill = _bill(admin_client, account_number=acct, service_address="412 Oak Ave, Millbrook, MN 55001")
    for weak in ("", "55001", "413", "jane", "84.17", "$84.17"):
        assert _ok(_lookup(anon_client, acct, weak)) == [], weak
    # Five non-empty weak guesses lock this address out of the account; reset before testing valid proofs.
    lookup_guard.forget_wrong_guesses()
    for proof in (bill["reference_number"], "412", "doe", "Jane Doe"):
        assert [b["id"] for b in _ok(_lookup(anon_client, acct, proof))] == [bill["id"]], proof


def test_complaint_details_do_not_open_a_citation(admin_client, anon_client):
    complaint = f"CMP-{_uid()}"
    with pool.connection() as conn, conn.transaction():
        bill_fine(conn, complaint_number=complaint, property_address="7 Elm St", ordinance_section="4-2", fine_cents=5000)
    ref = _sql("SELECT reference_number FROM municipal_bills WHERE account_number = %s", complaint)[0]
    assert _ok(_lookup(anon_client, complaint, "50.00")) == []
    assert _ok(_lookup(anon_client, ref, complaint)) == []
    assert _ok(_lookup(anon_client, ref, "50.00")) == []
    assert len(_ok(_lookup(anon_client, ref, "7"))) == 1


def test_contest_and_receipt_need_a_second_detail(admin_client, anon_client):
    ref = _bill(admin_client, bill_type="citation", service_address="9 Pine St")["reference_number"]
    receipt = f"/api/payments/public/bills/{ref}/receipt.pdf"
    contest = {"reference_number": ref, "reason": "Not my car", "contact_email": "pat@example.com"}
    assert anon_client.get(receipt).status_code == 404
    assert anon_client.post("/api/payments/public/bills/contest", json=contest).status_code == 404
    assert _sql("SELECT count(*) FROM citation_bills WHERE dispute_status <> ''")[0] == 0
    assert anon_client.get(receipt, params={"verify": "doe"}).content.startswith(b"%PDF")
    _ok(anon_client.post("/api/payments/public/bills/contest", json={**contest, "verify": "doe"}))


def test_signed_in_customer_needs_no_second_detail_once_verified(admin_client, applicant_client):
    me = _me(applicant_client)
    email = _sql("SELECT email FROM users WHERE username = %s", me.get("user", me)["username"])[0]
    ref = _bill(admin_client, payer_email=email)["reference_number"]
    assert _ok(_lookup(applicant_client, ref)) == []
    _verify_email(applicant_client)
    assert len(_ok(_lookup(applicant_client, ref))) == 1
    assert applicant_client.get(f"/api/payments/public/bills/{ref}/receipt.pdf").status_code == 200


@pytest.fixture()
def look_up_from(anon_client, monkeypatch):
    """Look up a bill or account from a chosen address. The limits hold even with rate limiting off."""
    came_from = []
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setattr(lookup_guard, "get_client_ip", lambda _request: came_from[-1])

    def look_up(address, term, verify, client=anon_client):
        came_from.append(address)
        return _lookup(client, term, verify)

    return look_up


def test_wrong_details_from_others_do_not_shut_out_whoever_knows_the_bill(admin_client, applicant_client, look_up_from):
    acct = f"ACCT-{_uid()}"
    bill = _bill(admin_client, account_number=acct, payer_email=_verify_email(applicant_client))
    for n in range(1, 41):
        assert _ok(look_up_from(f"203.0.113.{n}", acct, "1.00")) == []
    assert len(_ok(look_up_from("198.51.100.1", acct, bill["reference_number"]))) == 1
    # The guessers had one try each, and the bill's owner needs none.
    waiting = look_up_from("203.0.113.40", acct, bill["reference_number"])
    assert waiting.status_code == 429 and 900 < int(waiting.headers["retry-after"]) <= 3601
    assert "minutes" in waiting.json()["detail"]
    assert len(_ok(look_up_from("203.0.113.40", acct, "", applicant_client))) == 1


def test_a_customer_may_mistype_a_few_times(admin_client, look_up_from):
    bill = _bill(admin_client, payer_name="Jane Doe")
    for _ in range(4):
        assert _ok(look_up_from("203.0.113.1", bill["reference_number"], "Dow")) == []
    assert len(_ok(look_up_from("203.0.113.1", bill["reference_number"], "doe"))) == 1
    assert _ok(look_up_from("203.0.113.1", bill["reference_number"], "Dow")) == []
    assert look_up_from("203.0.113.1", bill["reference_number"], "doe").status_code == 429


def test_one_address_cannot_try_a_name_on_account_after_account(admin_client, look_up_from):
    acct = f"ACCT-{_uid()}"
    _bill(admin_client, account_number=acct, amount_due="35.00")
    for n in range(15):
        assert _ok(look_up_from("2001:db8::1", f"NOBODY-{n}", "doe")) == []
    assert look_up_from("2001:db8::2", acct, "doe").status_code == 429  # the same network
    assert len(_ok(look_up_from("203.0.113.1", acct, "doe"))) == 1


def test_bill_with_payment_history_cannot_be_deleted(admin_client):
    bill = _bill(admin_client, bill_type="citation")
    url = f"/api/payments/bills/{bill['id']}"
    _ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "10.00", "payment_method": "cash"}))
    assert admin_client.delete(url).status_code == 409
    assert _sql("SELECT COUNT(*) FROM bill_transactions WHERE bill_id = %s", bill["id"])[0] == 1
    assert agree(admin_client, "DELETE", f"/api/payments/bills/{_bill(admin_client, bill_type='citation')['id']}").status_code == 200


def test_payment_on_a_refunded_bill_is_held(admin_client, pay):
    bill = _bill(admin_client)
    _sql("UPDATE municipal_bills SET payment_status = 'refunded' WHERE id = %s", bill["id"])
    held = _held(admin_client, pay("bill", bill["id"], 8417))
    assert len(held) == 1 and "refunded" in held[0]["reason"]
    assert _sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"])[0] == "refunded"


def test_approval_never_closes_another_account_silently(admin_client):
    number, address = f"PRI-{_uid()}", f"{_uid()} Birch St"

    def create(num, **over):
        return _ok(admin_client.post("/api/utilities/accounts", json={
            "account_number": num, "customer_name": "Nora Neighbor", "service_address": address, **over}), 201)

    prior, pending = create(number), create(f"APP-{_uid()}", status="pending")
    url = f"/api/utilities/accounts/{pending['id']}/approve"
    refused = admin_client.post(url)
    assert refused.status_code == 409
    assert number in refused.json()["detail"] and "Nora Neighbor" in refused.json()["detail"]
    status = "SELECT status FROM utility_accounts WHERE id = %s"
    assert (_sql(status, prior["id"])[0], _sql(status, pending["id"])[0]) == ("active", "pending")
    _ok(agree(admin_client, "POST", url))
    assert (_sql(status, prior["id"])[0], _sql(status, pending["id"])[0]) == ("closed", "active")


def test_unpaid_hold_expires_and_the_waitlist_moves_up(admin_client, anon_client, sent):
    program = _program(admin_client, "$25.00")
    first = _register(anon_client, program, "a@example.com")
    assert first["status"] == "confirmed" and first["hold_expires_at"]
    second = _register(anon_client, program, "b@example.com")
    assert second["status"] == "waitlisted" and not second["hold_expires_at"]
    _expire(first)
    assert anon_client.get("/api/calendar/programs/public").status_code == 200
    assert (_status(first), _status(second)) == ("cancelled", "confirmed")
    assert _sql("SELECT hold_expires_at > now() FROM program_registrations WHERE id = %s", second["id"])[0]
    assert any(m["to"] == ["b@example.com"] and "Waitlist" in m["subject"] for m in sent)


def test_paid_or_staff_confirmed_or_older_registrations_never_expire(admin_client, anon_client, pay):
    program = _program(admin_client, "$25.00", capacity=9)
    paid, confirmed, older = (_register(anon_client, program) for _ in range(3))
    pay("program_registration", paid["id"], 2500)
    assert _ok(admin_client.patch(f"/api/calendar/programs/registrations/{confirmed['id']}", json={"status": "confirmed"}))["hold_expires_at"] is None
    _sql("UPDATE program_registrations SET hold_expires_at = NULL WHERE id = %s", older["id"])
    for reg in (paid, confirmed, older):
        _expire(reg)
    rows = _ok(admin_client.get(f"/api/calendar/programs/{program}/registrations"))
    assert [r["status"] for r in rows] == ["confirmed"] * 3
    assert {r["hold_expires_at"] for r in rows} == {None}


def test_payment_after_the_hold_expired_is_held_for_staff(admin_client, anon_client, pay):
    program = _program(admin_client, "$25.00")
    reg = _register(anon_client, program)
    _expire(reg)
    anon_client.get("/api/calendar/programs/public")
    assert len(_held(admin_client, pay("program_registration", reg["id"], 2500))) == 1


def test_free_spot_is_kept_by_the_emailed_link(admin_client, anon_client, sent):
    program = _program(admin_client)
    reg = _register(anon_client, program, "free@example.com")
    assert reg["confirmation_emailed"] is True and "confirm_token" not in reg
    link = next(m["link_path"] for m in sent if m["to"] == ["free@example.com"])
    token = link.split("confirm_registration=")[1].split("#")[0]
    url = f"/api/calendar/programs/{program}/register"
    assert anon_client.post(url, json={"confirm_token": "wrong"}).status_code == 404
    assert anon_client.post(url, json={"confirm_token": token}).json()["registration_number"] == reg["registration_number"]
    _expire(reg)
    anon_client.get("/api/calendar/programs/public")
    assert _status(reg) == "confirmed"


def test_verified_resident_gets_a_free_spot_at_once(admin_client, applicant_client):
    reg = _register(applicant_client, _program(admin_client), _verify_email(applicant_client))
    assert reg["status"] == "confirmed" and reg["hold_expires_at"] is None
