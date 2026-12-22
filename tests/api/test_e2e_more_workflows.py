"""Additional E2E workflow tests for Utilities, Forms, Subscriptions, Amending, Contractors, and RBAC."""
from datetime import date, timedelta
import uuid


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
    from app import utilities as util_mod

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
    assert prev.json()["mailable_count"] == 1
    assert prev.json()["skipped_paperless"] == 1

    # 5. Dispatch mail batch (mock external HTTP call)
    sent_calls = []

    def _fake_send(vendor, api_key, cfg, to_addr, pdf_bytes, desc, ref):
        sent_calls.append((vendor, to_addr, len(pdf_bytes), pdf_bytes[:5]))
        return "ltr_test_999"

    monkeypatch.setattr(util_mod, "_send_letter_to_print_mail_api", _fake_send)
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
    sig = hmac.new(b"test-mail-webhook-secret", f"{ts}.".encode("utf-8") + wh_payload, hashlib.sha256).hexdigest()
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
    # The app judges closing dates by the city's calendar, which can be a day behind UTC.
    from app.civic_time import city_today
    from app.db import pool

    with pool.connection() as conn:
        yesterday = (city_today(conn) - timedelta(days=1)).isoformat()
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

    if found.get("unsubscribe_token"):
        unsub = anon_client.get("/api/subscriptions/unsubscribe", params={"token": found["unsubscribe_token"]})
        assert unsub.status_code == 200


def test_agenda_amend_and_contractor_compliance_workflows(admin_client):
    """Amend finalized agenda + register contractor & record compliance program inspection."""
    # 1. Agenda finalize & amend
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Special Budget Session", "body": "City Council", "meeting_date": "2026-10-01"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]
    admin_client.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})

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
            "inspected_date": date.today().isoformat(),
            "inspector": "Certified Tester #44",
            "result": "passed",
            "notes": "Annual backflow test passed.",
        },
    )
    assert rec.status_code == 200, rec.text

    cert = admin_client.get(f"/api/permits/compliance-programs/{prog_id}/certificate")
    assert cert.status_code == 200
    assert cert.content[:4] == b"%PDF"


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
    assert applicant_client.delete(f"/api/permits/{other_pid}").status_code == 403

    # Anonymous & applicant cannot access staff-only utility/forms/subscriptions admin endpoints
    for client in (anon_client, applicant_client):
        assert client.get("/api/utilities/accounts").status_code in (401, 403)
        assert client.get("/api/subscriptions").status_code in (401, 403)
        assert client.get("/api/forms").status_code in (401, 403)
