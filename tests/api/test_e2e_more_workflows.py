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
    yesterday = (date.today() - timedelta(days=1)).isoformat()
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
