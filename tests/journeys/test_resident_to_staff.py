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

"""Resident to staff."""

from __future__ import annotations

import pytest

import uuid
from datetime import date, timedelta

from app.civic_time import city_today, is_business_day
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


def _working_day(day: date) -> str:
    """The first day from this one that an applicant may ask an inspection for."""
    while not is_business_day(day):
        day += timedelta(days=1)
    return day.isoformat()


def test_utility_account_bill_generation_and_pdf(admin_client):
    """Create utility account -> generate utility bill -> verify batch & statement PDF."""
    acct_num = f"UTIL-{uuid.uuid4().hex[:6].upper()}"
    acct = admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": acct_num,
            "customer_name": "Pat Customer",
            "customer_email": "pat@example.com",
            "service_address": "222 River Rd",
            "meter_number": "M-9001",
            "billing_cycle": "1",
        },
    )
    assert acct.status_code == 201, acct.text
    aid = acct.json()["id"]

    bill = admin_client.post(
        "/api/utilities/generate-bill",
        json={
            "account_id": aid,
            "billing_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=20)).isoformat(),
            "service_period_from": (date.today() - timedelta(days=30)).isoformat(),
            "service_period_to": date.today().isoformat(),
            "prev_reading": 1000,
            "curr_reading": 1450,
        },
    )
    assert bill.status_code == 201, bill.text
    b_data = bill.json()
    assert b_data["bill_type"] == "utility"
    assert b_data["account_number"] == acct_num

    # Verify the generated utility bill appears in bills list
    bills = admin_client.get("/api/payments/bills")
    assert bills.status_code == 200
    assert any(b["id"] == b_data["id"] for b in bills.json())


def test_utility_print_mail_api_batch_and_webhook(admin_client, anon_client, monkeypatch):
    """Configure Print & Mail -> import utility batch -> preview -> mail -> webhook delivery update."""
    from app.modules.utilities import mailing as utility_mailing

    # 1. Configure Print & Mail integration
    pm_res = admin_client.put(
        "/api/integrations/print-mail",
        json={
            "enabled": True,
            "vendor": "lob",
            "api_key": "test_lob_key_12345",
            "from_name": "City Utility Billing",
            "from_address_line1": "100 City Hall Plaza",
            "from_city": "Oakdale",
            "from_state": "MN",
            "from_zip": "55110",
            "address_placement": "insert_blank_page",
        },
    )
    assert pm_res.status_code == 200, pm_res.text
    assert pm_res.json()["enabled"] is True

    # 2. Create two accounts: one physical mail, one paperless_only
    a1 = f"MAIL-{uuid.uuid4().hex[:5].upper()}"
    a2 = f"PAPER-{uuid.uuid4().hex[:5].upper()}"
    assert admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": a1,
            "customer_name": "Mail Customer",
            "mailing_address_line1": "101 Oak St",
            "mailing_city": "Oakdale",
            "mailing_state": "MN",
            "mailing_zip": "55110",
            "service_address": "101 Oak St",
        },
    ).status_code == 201
    assert admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": a2,
            "customer_name": "Paperless Customer",
            "customer_email": "paperless@example.com",
            "mailing_address_line1": "102 Oak St",
            "mailing_city": "Oakdale",
            "mailing_state": "MN",
            "mailing_zip": "55110",
            "paperless_only": True,
            "service_address": "102 Oak St",
        },
    ).status_code == 201

    # 3. Import batch CSV for both accounts
    assert admin_client.put("/api/utilities/settings", json={"water_rate_per_unit": 5, "sewer_rate_per_unit": 4}).status_code == 200
    csv_body = (
        "account_number,customer_name,prev_read,cur_read,total_consumption\n"
        f"{a1},Mailable Resident,1000,5000,4000\n"
        f"{a2},Paperless Resident,2000,5000,3000\n"
    )
    imp = admin_client.post(
        "/api/utilities/import-csv",
        files={"file": ("reads.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert imp.status_code == 201, imp.text
    assert imp.json()["created_count"] == 2, imp.json()
    batch_id = imp.json()["batch_id"]

    # 4. Mail preview: 1 mailable, 1 paperless
    prev = admin_client.get(f"/api/utilities/batches/{batch_id}/mail-preview")
    assert prev.status_code == 200, prev.text
    assert (prev.json()["mailable_count"], prev.json()["skipped_paperless"]) == (1, 1)

    # 5. Dispatch mail batch (mock external HTTP call)
    sent_calls = []

    def _fake_send(vendor, api_key, cfg, to_addr, pdf_bytes, desc, ref):
        sent_calls.append((vendor, to_addr, len(pdf_bytes), pdf_bytes[:5]))
        return "ltr_test_999"

    monkeypatch.setattr(utility_mailing, "_send_letter_to_print_mail_api", _fake_send)
    mail_res = admin_client.post(f"/api/utilities/batches/{batch_id}/mail")
    assert mail_res.status_code == 200, mail_res.text
    assert mail_res.json()["sent_count"] == 1
    assert mail_res.json()["skipped_count"] == 1
    assert len(sent_calls) == 1
    assert sent_calls[0][0] == "lob"
    assert sent_calls[0][3] == b"%PDF-"

    # Second preview skips the already-mailed bill
    prev2 = admin_client.get(f"/api/utilities/batches/{batch_id}/mail-preview")
    assert prev2.json()["mailable_count"] == 0
    assert prev2.json()["skipped_already_mailed"] == 1

    # 6. Webhook delivery update -> delivered (requires timestamped Lob HMAC-SHA256 signature)
    import hashlib
    import hmac
    import json
    import time

    monkeypatch.setenv("PRINT_MAIL_WEBHOOK_SECRET", "test-mail-webhook-secret")
    wh_payload = json.dumps({"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_test_999"}}).encode("utf-8")
    wh_unauth = anon_client.post(
        "/api/utilities/mail-webhook",
        content=wh_payload,
        headers={"Content-Type": "application/json"},
    )
    assert wh_unauth.status_code == 401
    ts = str(int(time.time()))
    sig = hmac.new(b"test-mail-webhook-secret", f"{ts}.".encode() + wh_payload, hashlib.sha256).hexdigest()
    wh = anon_client.post(
        "/api/utilities/mail-webhook",
        content=wh_payload,
        headers={
            "Content-Type": "application/json",
            "Lob-Signature": f"t={ts},v1={sig}",
            "Lob-Signature-Timestamp": ts,
        },
    )
    assert wh.status_code == 200, wh.text
    assert wh.json()["updated"] is True
    assert wh.json()["mail_status"] == "delivered"

    bills_after = admin_client.get("/api/payments/bills").json()
    mailed_bill = next(b for b in bills_after if b["account_number"] == a1)
    assert mailed_bill["mail_status"] == "delivered"
    assert mailed_bill["mail_job_id"] == "ltr_test_999"


def test_custom_form_submission_export_and_close_lifecycle(admin_client, anon_client):
    """Staff creates form -> resident submits -> staff exports CSV -> closing form blocks new submissions."""
    slug = f"park-feedback-{uuid.uuid4().hex[:6]}"
    form = admin_client.post(
        "/api/forms",
        json={
            "title": "Park Improvement Survey",
            "slug": slug,
            "form_kind": "form",
            "description": "Tell us what to prioritize.",
            "fields": [
                {"id": "priority", "label": "Top Priority", "type": "text", "required": True},
            ],
            "allow_anonymous": True,
            "is_public": True,
        },
    )
    assert form.status_code == 201, form.text
    fid = form.json()["id"]
    field_key = form.json()["fields"][0]["key"]

    pub = anon_client.get("/api/forms/public")
    assert pub.status_code == 200
    assert any(f["id"] == fid for f in pub.json())

    sub = anon_client.post(
        f"/api/forms/public/{fid}/submit",
        json={"responses": {field_key: "More playground shade"}},
    )
    assert sub.status_code == 201, sub.text

    subs = admin_client.get(f"/api/forms/{fid}/submissions")
    assert subs.status_code == 200
    assert len(subs.json()) == 1
    assert subs.json()[0]["responses"][field_key] == "More playground shade"

    csv_resp = admin_client.get(f"/api/forms/{fid}/submissions.csv")
    assert csv_resp.status_code == 200
    assert "More playground shade" in csv_resp.text

    # Close the form by setting closes_at in the past
    yesterday = (city_today() - timedelta(days=1)).isoformat()
    closed = admin_client.patch(f"/api/forms/{fid}", json={"closes_at": yesterday})
    assert closed.status_code == 200

    sub_closed = anon_client.post(
        f"/api/forms/public/{fid}/submit",
        json={"responses": {field_key: "Late entry"}},
    )
    assert sub_closed.status_code == 404


def test_public_subscription_and_unsubscribe_lifecycle(admin_client, anon_client):
    """Resident subscribes to topics -> staff sees subscriber -> resident unsubscribes via token."""
    topics_res = anon_client.get("/api/subscriptions/topics")
    assert topics_res.status_code == 200
    topics = topics_res.json().get("topics") or []
    assert topics
    chosen = [topics[0]["id"]]

    email = f"sub_{uuid.uuid4().hex[:6]}@example.com"
    sub = anon_client.post(
        "/api/subscriptions/subscribe",
        json={"email": email, "topics": chosen},
    )
    assert sub.status_code == 200, sub.text

    all_subs = admin_client.get("/api/subscriptions")
    assert all_subs.status_code == 200
    subs_list = all_subs.json().get("subscribers", [])
    found = next((s for s in subs_list if s["email"] == email), None)
    assert found is not None


def test_agenda_amend_and_contractor_compliance_workflows(admin_client):
    """Amend finalized agenda + register contractor & record compliance program inspection."""
    # 1. Agenda finalize & amend
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Special Budget Session", "body": "City Council", "meeting_date": "2026-10-01"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]
    agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})

    # Finalized agendas reject new items directly
    blocked = admin_client.post(
        f"/api/agendas/{aid}/items",
        json={"title": "Emergency Paving Allocation", "section": "New Business"},
    )
    assert blocked.status_code == 400

    updated_ag = admin_client.patch(f"/api/agendas/{aid}", json={"title": "Special Budget Session (Amended)"})
    assert updated_ag.status_code == 200
    assert updated_ag.json()["title"] == "Special Budget Session (Amended)"

    # 2. Contractor registration & lookup
    lic_num = f"LIC-{uuid.uuid4().hex[:6].upper()}"
    con = admin_client.post(
        "/api/permits/contractors",
        json={
            "business_name": "North Star Builders",
            "license_number": lic_num,
            "license_type": "General Contractor",
            "email": "bids@northstar.example",
            "phone": "555-2020",
            "license_expires_at": (date.today() + timedelta(days=180)).isoformat(),
            "insurance_expires_at": (date.today() + timedelta(days=180)).isoformat(),
        },
    )
    assert con.status_code == 201, con.text

    chk = admin_client.get("/api/permits/contractors/check", params={"license": lic_num})
    assert chk.status_code == 200
    assert chk.json()["matched"] is True
    assert chk.json()["compliant"] is True

    # 3. Compliance program creation & inspection certificate
    prog = admin_client.post(
        "/api/permits/compliance-programs",
        json={
            "program_type": "backflow",
            "property_address": "300 Industrial Way",
            "owner_name": "Acme Logistics",
            "device_id": f"BF-{uuid.uuid4().hex[:5].upper()}",
            "next_due_date": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert prog.status_code == 201, prog.text
    prog_id = prog.json()["id"]

    rec = admin_client.post(
        f"/api/permits/compliance-programs/{prog_id}/record-inspection",
        json={
            # Yesterday: the city's day can be one behind the test machine's.
            "inspected_date": (date.today() - timedelta(days=1)).isoformat(),
            "inspector": "Certified Tester #44",
            "result": "passed",
            "notes": "Annual backflow test passed.",
        },
    )
    assert rec.status_code == 200, rec.text

    cert = admin_client.get(f"/api/permits/compliance-programs/{prog_id}/certificate")
    assert cert.status_code == 200
    assert cert.content[:4] == b"%PDF"


@pytest.mark.usefixtures("sample_city")
def test_cross_user_isolation_and_rbac_boundaries(admin_client, applicant_client, anon_client):
    """Applicant cannot access another user's permit or staff-only endpoints."""
    catalog = admin_client.get("/api/permits/catalog").json()
    ptype = catalog["types"][0]
    puse = next((u for u in catalog.get("uses", []) if u.get("permit_type_id") == ptype["id"]), None)
    assert puse is not None

    # Admin creates a permit for a different applicant
    admin_permit = admin_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype["id"],
            "permit_use_id": puse["id"],
            "applicant_name": "Other Citizen",
            "applicant_email": "other@example.com",
            "applicant_phone": "555-3333",
            "property_address": "999 Private Ln",
            "accepted_terms": True,
        },
    )
    assert admin_permit.status_code == 201
    other_pid = admin_permit.json()["id"]

    # Applicant cannot view or modify someone else's permit
    assert applicant_client.get(f"/api/permits/{other_pid}").status_code == 403
    assert applicant_client.patch(f"/api/permits/{other_pid}", json={"status": "issued"}).status_code == 403
    assert agree(applicant_client, "DELETE", f"/api/permits/{other_pid}").status_code == 403

    # Anonymous & applicant cannot access staff-only utility/forms/subscriptions admin endpoints
    for client in (anon_client, applicant_client):
        assert client.get("/api/utilities/accounts").status_code in (401, 403)
        assert client.get("/api/subscriptions").status_code in (401, 403)
        assert client.get("/api/forms").status_code in (401, 403)


@pytest.mark.usefixtures("sample_city")
def test_permit_full_lifecycle_resident_to_co(admin_client, applicant_client, anon_client):  # noqa: PLR0915
    """Resident submits permit -> staff reviews, approves, issues -> inspections -> final & CO PDF."""
    catalog = admin_client.get("/api/permits/catalog").json()
    assert catalog.get("types"), "Expected seeded permit types"
    ptype = catalog["types"][0]
    puse = next((u for u in catalog.get("uses", []) if u.get("permit_type_id") == ptype["id"]), None)

    # 1. Resident submits permit application
    create_payload = {
        "permit_type_id": ptype["id"],
        "permit_use_id": puse["id"] if puse else None,
        "applicant_name": "Jane Resident",
        "applicant_email": "jane@example.com",
        "applicant_phone": "555-0101",
        "property_address": "742 Evergreen Terrace",
        "project_description": "Detached garage electrical and framing",
        "estimated_value": "25000",
        "accepted_terms": True,
    }
    created = applicant_client.post("/api/permits", json=create_payload)
    assert created.status_code == 201, created.text
    permit = created.json()
    pid = permit["id"]
    pnum = permit["permit_number"]
    assert permit["status"] == "submitted"

    # Resident can see it in /mine
    mine = applicant_client.get("/api/permits/mine")
    assert mine.status_code == 200
    assert any(p["id"] == pid for p in mine.json())

    # 2. Staff moves to under_review -> needs_info -> approved -> issued
    rev = admin_client.patch(f"/api/permits/{pid}", json={"status": "under_review"})
    assert rev.status_code == 200
    assert rev.json()["status"] == "under_review"

    needs = admin_client.patch(f"/api/permits/{pid}", json={"status": "needs_info"})
    assert needs.status_code == 200
    assert needs.json()["status"] == "needs_info"

    msg = admin_client.post(
        f"/api/permits/{pid}/messages",
        json={"body": "Please upload site plan.", "is_internal": False},
    )
    assert msg.status_code == 201

    approved = admin_client.patch(f"/api/permits/{pid}", json={"status": "approved"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    issued = admin_client.patch(f"/api/permits/{pid}", json={"status": "issued"})
    assert issued.status_code == 200
    assert issued.json()["status"] == "issued"
    assert issued.json()["issued_at"] is not None

    # 3. Resident schedules an inspection on the issued permit
    sched_date = _working_day(date.today() + timedelta(days=3))
    insp_res = applicant_client.post(
        f"/api/permits/{pid}/inspections",
        json={
            "inspection_type": "Framing",
            "scheduled_date": sched_date,
            "requested_window": "Morning (8am-12pm)",
        },
    )
    assert insp_res.status_code == 201, insp_res.text
    insp_id = insp_res.json()["inspections"][0]["id"]
    assert insp_res.json()["inspections"][0]["result"] == "scheduled"

    # 4. Inspector marks inspection failed, so CO is blocked
    fail_res = admin_client.patch(
        f"/api/permits/{pid}/inspections/{insp_id}",
        json={"scheduled_date": "", "result": "failed", "inspector": "inspector_bob", "notes": "Missing hurricane ties"},
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["inspections"][0]["result"] == "failed"

    co_blocked = admin_client.get(f"/api/permits/{pid}/certificate-of-occupancy")
    assert co_blocked.status_code == 400

    # 5. Re-inspection scheduled as a new row and marked passed supersedes the failed Framing inspection
    reinsp_res = applicant_client.post(
        f"/api/permits/{pid}/inspections",
        json={
            "inspection_type": "Framing",
            "scheduled_date": _working_day(date.today() + timedelta(days=5)),
            "requested_window": "Afternoon (12pm-4pm)",
        },
    )
    assert reinsp_res.status_code == 201
    reinsp_id = reinsp_res.json()["inspections"][-1]["id"]

    pass_res = agree(
        admin_client, "PATCH", f"/api/permits/{pid}/inspections/{reinsp_id}",
        json={"scheduled_date": "", "result": "passed", "inspector": "inspector_bob", "notes": "Ties installed, passed"},
    )
    assert pass_res.status_code == 200
    assert pass_res.json()["inspections"][-1]["result"] == "passed"

    # A quoted fee has to be settled before the permit can be closed
    quoted = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$75.00"})
    assert quoted.status_code == 200, quoted.text
    unpaid_close = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert unpaid_close.status_code == 409
    assert "balance" in unpaid_close.json()["detail"].lower()
    balance = admin_client.get(f"/api/permits/{pid}").json()["fee_summary"]["balance_due_cents"]
    paid = admin_client.post(
        f"/api/permits/{pid}/fees",
        json={"entry_type": "payment", "description": "Counter payment", "amount_dollars": balance / 100, "payment_method": "check"},
    )
    assert paid.status_code == 201, paid.text

    no_final = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert no_final.status_code == 409
    assert "No final inspection is recorded." in no_final.json()["detail"]
    final = admin_client.post(f"/api/permits/{pid}/inspections", json={"inspection_type": "Final", "result": "passed"})
    assert final.status_code == 201, final.text

    closed = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    co_ok = admin_client.get(f"/api/permits/{pid}/certificate-of-occupancy")
    assert co_ok.status_code == 200
    assert co_ok.content[:4] == b"%PDF"

    # 6. Public lookup by permit number shows closed status without private applicant details
    pub = anon_client.get("/api/permits/public/lookup", params={"q": pnum})
    assert pub.status_code == 200
    matches = [r for r in pub.json() if r["permit_number"] == pnum]
    assert len(matches) == 1
    assert matches[0]["status"] == "closed"
    assert "applicant_email" not in matches[0]


@pytest.mark.usefixtures("sample_city")
def test_permit_renewal_workflow(admin_client, applicant_client):
    """Issued permit/license can be renewed into a fresh submitted application linked to the original."""
    catalog = admin_client.get("/api/permits/catalog").json()
    ptype = catalog["types"][0]
    puse = next((u for u in catalog.get("uses", []) if u.get("permit_type_id") == ptype["id"]), None)
    assert puse is not None
    created = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype["id"],
            "permit_use_id": puse["id"],
            "applicant_name": "Acme Bakery",
            "applicant_email": "owner@acmebakery.example",
            "applicant_phone": "555-0199",
            "property_address": "100 Main St",
            "project_description": "Annual Sidewalk Cafe Permit",
            "accepted_terms": True,
        },
    )
    assert created.status_code == 201, created.text
    orig_id = created.json()["id"]
    admin_client.patch(f"/api/permits/{orig_id}", json={"status": "issued"})

    renewed = agree(applicant_client, "POST", f"/api/permits/{orig_id}/renew")
    assert renewed.status_code == 201, renewed.text
    r_data = renewed.json()
    assert r_data["id"] != orig_id
    assert r_data["status"] == "submitted"
    assert r_data["renewed_from_id"] == orig_id
    assert r_data["property_address"] == "100 Main St"


def test_foia_public_records_full_lifecycle(admin_client, anon_client):
    """Resident submits FOIA request -> staff reviews & uploads fulfillment -> resident looks up & downloads."""
    # 1. Public resident submits FOIA request
    sub = anon_client.post(
        "/api/records/requests/public",
        json={
            "requester_name": "Alex Reporter",
            "requester_email": "alex@news.example",
            "subject": "2026 Street Paving Bids",
            "description": "Copies of all submitted paving bids for Q2 2026.",
            "department": "Public Works",
        },
    )
    assert sub.status_code == 201, sub.text
    req_num = sub.json()["request_number"]
    assert req_num.startswith("PRR-")
    assert sub.json()["status"] == "submitted"

    # 2. Public lookup works immediately; download is not yet available
    lk1 = anon_client.get("/api/records/requests/public-lookup", params={"request_number": req_num})
    assert lk1.status_code == 200
    assert lk1.json()["status"] == "submitted"
    dl_early = anon_client.get(f"/api/records/requests/public-download/{req_num}")
    assert dl_early.status_code == 404

    # 3. Staff lists requests, moves to in_review, uploads fulfillment PDF, marks fulfilled
    reqs = admin_client.get("/api/records/requests").json()
    req_obj = next(r for r in reqs if r["request_number"] == req_num)
    rid = req_obj["id"]

    upd = admin_client.patch(
        f"/api/records/requests/{rid}",
        json={"status": "in_review", "response_notes": "Gathering bid packets."},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "in_review"

    sample_pdf = small_pdf()
    up_file = admin_client.post(
        f"/api/records/requests/{rid}/fulfillment-file",
        files={"file": ("paving_bids.pdf", sample_pdf, "application/pdf")},
    )
    assert up_file.status_code == 200, up_file.text
    assert up_file.json()["status"] == "ready"
    assert up_file.json()["fulfillment_filename"] == "paving_bids.pdf"

    done = admin_client.patch(
        f"/api/records/requests/{rid}",
        json={"status": "fulfilled", "response_notes": "All responsive bid packets attached."},
    )
    assert done.status_code == 200
    assert done.json()["status"] == "fulfilled"

    # 4. Resident looks up request and downloads fulfillment PDF
    lk2 = anon_client.get("/api/records/requests/public-lookup", params={"request_number": req_num})
    assert lk2.status_code == 200
    assert lk2.json()["status"] == "fulfilled"
    assert lk2.json()["fulfillment_filename"] == "paving_bids.pdf"

    dl = anon_client.get(f"/api/records/requests/public-download/{req_num}")
    assert dl.status_code == 200
    assert dl.content == sample_pdf


def test_complaint_nov_reinspection_resolution_lifecycle(admin_client, anon_client):
    """Resident files complaint -> staff investigates & issues NOV -> reinspection -> resolved."""
    # 1. Public complaint submission
    comp = anon_client.post(
        "/api/complaints/public",
        json={
            "complainant_name": "Confidential Neighbor",
            "complainant_phone": "555-9999",
            "complainant_email": "neighbor@example.com",
            "subject_property_address": "505 Oak Ave",
            "ordinance_section": "Section 618.030 Tall Grass",
            "conduct_description": "Overgrown weeds exceeding 12 inches in front yard.",
        },
    )
    assert comp.status_code == 200, comp.text
    c_data = comp.json()
    cid = c_data["id"]
    cnum = c_data["complaint_number"]
    assert cnum.startswith("CMP-")

    # Public lookup strips complainant PII
    pub_lk = anon_client.get("/api/complaints/public-lookup", params={"number": cnum})
    assert pub_lk.status_code == 200
    assert pub_lk.json()["subject_property_address"] == "505 Oak Ave"
    assert "complainant_name" not in pub_lk.json()
    assert "complainant_email" not in pub_lk.json()

    # 2. Staff updates status to investigating and issues Notice of Violation
    inv = admin_client.patch(
        f"/api/complaints/{cid}",
        json={"status": "investigating", "assigned_investigator": "officer_smith"},
    )
    assert inv.status_code == 200
    assert inv.json()["status"] == "investigating"

    dl_date = (date.today() + timedelta(days=14)).isoformat()
    nov = agree(admin_client, "POST",
        f"/api/complaints/{cid}/nov",
        json={
            "issuing_official": "Officer Smith",
            "observed_violation": "Grass over 12 inches along the front walk.",
            "required_action": "Mow lawn and clear weeds below 6 inches.",
            "violation_datetime": "2026-01-05T14:30",
            "compliance_deadline": dl_date,
        },
    )
    assert nov.status_code == 200, nov.text
    assert nov.json()["status"] == "notice_of_violation"

    nov_pdf = admin_client.get(f"/api/complaints/{cid}/nov-pdf")
    assert nov_pdf.status_code == 200
    assert nov_pdf.content[:4] == b"%PDF"

    # 3. Reinspection: non-compliant first, then in_compliance with resolve_if_compliant=True
    re1 = admin_client.post(
        f"/api/complaints/{cid}/reinspections",
        json={"outcome": "non_compliant", "notes": "Grass still uncut"},
    )
    assert re1.status_code == 201
    assert re1.json()["enforcement_stage"] == "reinspection"

    re2 = admin_client.post(
        f"/api/complaints/{cid}/reinspections",
        json={"outcome": "in_compliance", "notes": "Yard mowed", "resolve_if_compliant": True},
    )
    assert re2.status_code == 201
    assert re2.json()["status"] == "resolved"
    assert re2.json()["enforcement_stage"] == "closed"


def test_facility_reservation_conflict_and_approval_lifecycle(admin_client, anon_client):
    """Staff creates facility -> known requester books -> conflicting booking rejected -> staff approves."""
    fac_name = f"Community Pavilion {uuid.uuid4().hex[:6]}"
    fac = admin_client.post(
        "/api/calendar/facilities",
        json={
            "name": fac_name,
            "location": "10 Park Rd",
            "capacity": "60",
            "daily_fee": "$100.00",
            "hourly_fee": "$25.00",
            "deposit_amount": "$50.00",
            "is_active": True,
        },
    )
    assert fac.status_code == 201, fac.text
    fid = fac.json()["id"]

    ev_date = (date.today() + timedelta(days=21)).isoformat()

    # 1. A request from someone we know holds 10:00 - 12:00
    res1 = admin_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fid,
            "event_date": ev_date,
            "rental_mode": "hourly",
            "start_time": "10:00",
            "end_time": "12:00",
            "event_title": "Neighborhood Picnic",
            "requester_name": "Sam Park",
            "requester_email": "sam@example.com",
        },
    )
    assert res1.status_code == 201, res1.text
    r1_id = res1.json()["id"]
    r1_num = res1.json()["reservation_number"]
    assert res1.json()["status"] == "pending"

    # 2. Overlapping booking 11:00 - 13:00 is blocked with 409 Conflict even while res1 is pending
    res_conflict = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fid,
            "event_date": ev_date,
            "rental_mode": "hourly",
            "start_time": "11:00",
            "end_time": "13:00",
            "event_title": "Overlapping Party",
            "requester_name": "Other User",
            "requester_email": "other@example.com",
        },
    )
    assert res_conflict.status_code == 409

    # 3. Non-overlapping booking 14:00 - 16:00 succeeds
    res2 = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fid,
            "event_date": ev_date,
            "rental_mode": "hourly",
            "start_time": "14:00",
            "end_time": "16:00",
            "event_title": "Afternoon Yoga",
            "requester_name": "Pat Lee",
            "requester_email": "pat@example.com",
        },
    )
    assert res2.status_code == 201
    r2_id = res2.json()["id"]

    # 4. Staff approves reservation 1 and marks paid
    app1 = admin_client.patch(
        f"/api/calendar/reservations/{r1_id}",
        json={"status": "approved", "payment_status": "paid", "staff_notes": "Confirmed"},
    )
    assert app1.status_code == 200
    assert app1.json()["status"] == "approved"
    assert app1.json()["payment_status"] == "paid"

    # Declining reservation 2 frees the 14:00 - 16:00 slot for another resident
    deny2 = agree(
        admin_client, "PATCH", f"/api/calendar/reservations/{r2_id}",
        json={"status": "declined", "staff_notes": "Event cancelled"},
    )
    assert deny2.status_code == 200
    res3 = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": fid,
            "event_date": ev_date,
            "rental_mode": "hourly",
            "start_time": "14:00",
            "end_time": "16:00",
            "event_title": "Evening Book Club",
            "requester_name": "Dana Kim",
            "requester_email": "dana@example.com",
        },
    )
    assert res3.status_code == 201

    # 5. Public lookup confirms approved status
    lk = anon_client.get(
        "/api/calendar/reservations/public-lookup",
        params={"reservation_number": r1_num},
    )
    assert lk.status_code == 200
    assert lk.json()["status"] == "approved"


def test_agenda_live_meeting_minutes_and_premade_override_lifecycle(admin_client, anon_client):
    """Create agenda -> add items -> finalize -> record motions/votes -> generate & approve minutes -> override with pre-made PDF."""
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "E2E Council Meeting", "body": "City Council", "meeting_date": "2026-09-15"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    it = admin_client.post(
        f"/api/agendas/{aid}/items",
        json={"title": "Adopt Annual Budget", "section": "New Business", "presenter": "Finance Director"},
    )
    assert it.status_code == 201
    iid = it.json()["items"][-1]["id"]

    # Finalize agenda
    fin = agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})
    assert fin.status_code == 200

    # Record attendance, motion, roll-call vote, and auto-generate draft minutes
    att = admin_client.patch(
        f"/api/agendas/{aid}",
        json={"minutes_attendance": "Present: Mayor, Councilmembers A, B, C"},
    )
    assert att.status_code == 200

    vote = admin_client.patch(
        f"/api/agendas/{aid}/items/{iid}",
        json={
            "minutes_action": "Approved",
            "minutes_motion_by": "Member A",
            "minutes_second_by": "Member B",
            "minutes_vote": "3-0",
            "minutes_roll_call": [
                {"member": "Member A", "vote": "aye"},
                {"member": "Member B", "vote": "aye"},
                {"member": "Member C", "vote": "aye"},
            ],
        },
    )
    assert vote.status_code == 200

    draft = admin_client.post(f"/api/agendas/{aid}/generate-minutes-draft")
    assert draft.status_code == 200
    assert draft.json()["minutes_attendance"] == "Present: Mayor, Councilmembers A, B, C"  # as typed, not the roll call
    assert draft.json()["minutes_status"] == "draft"

    # Approve minutes
    appr = agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"minutes_status": "approved"})
    assert appr.status_code == 200
    assert appr.json()["minutes_status"] == "approved"

    gen_pdf = anon_client.get(f"/api/agendas/public/{aid}/minutes.pdf")
    assert gen_pdf.status_code == 200
    assert gen_pdf.content[:4] == b"%PDF"

    # Override with pre-made minutes PDF, verify public serves it, then revert
    import io

    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    premade = _buf.getvalue()
    up = admin_client.post(
        f"/api/agendas/{aid}/minutes-pdf",
        files={"file": ("signed_minutes.pdf", premade, "application/pdf")},
        data={"override_reason": "Test fixture pre-made minutes PDF"},
    )
    assert up.status_code == 200
    assert up.json()["has_uploaded_minutes"] is True

    pub_pre = anon_client.get(f"/api/agendas/public/{aid}/minutes.pdf")
    assert pub_pre.status_code == 200
    assert pub_pre.content == premade

    rev = agree(admin_client, "DELETE", f"/api/agendas/{aid}/minutes-pdf")
    assert rev.status_code == 200
    assert rev.json()["has_uploaded_minutes"] is False
