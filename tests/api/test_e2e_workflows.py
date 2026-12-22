"""End-to-end multi-step workflow integration tests across core DocketHall modules."""
from datetime import date, timedelta
import uuid


def test_permit_full_lifecycle_resident_to_co(admin_client, applicant_client, anon_client):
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
    sched_date = (date.today() + timedelta(days=3)).isoformat()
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
        json={"result": "failed", "inspector": "inspector_bob", "notes": "Missing hurricane ties"},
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
            "scheduled_date": (date.today() + timedelta(days=5)).isoformat(),
            "requested_window": "Afternoon (12pm-4pm)",
        },
    )
    assert reinsp_res.status_code == 201
    reinsp_id = reinsp_res.json()["inspections"][-1]["id"]

    pass_res = admin_client.patch(
        f"/api/permits/{pid}/inspections/{reinsp_id}",
        json={"result": "passed", "inspector": "inspector_bob", "notes": "Ties installed, passed"},
    )
    assert pass_res.status_code == 200
    assert pass_res.json()["inspections"][-1]["result"] == "passed"

    # A quoted fee has to be settled before the permit can be closed
    quoted = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$75.00"})
    assert quoted.status_code == 200, quoted.text
    unpaid_close = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert unpaid_close.status_code == 400
    assert "balance" in unpaid_close.json()["detail"].lower()
    balance = admin_client.get(f"/api/permits/{pid}").json()["fee_summary"]["balance_due_cents"]
    paid = admin_client.post(
        f"/api/permits/{pid}/fees",
        json={"entry_type": "payment", "description": "Counter payment", "amount_dollars": balance / 100, "payment_method": "check"},
    )
    assert paid.status_code == 201, paid.text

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

    renewed = applicant_client.post(f"/api/permits/{orig_id}/renew")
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

    sample_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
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
    nov = admin_client.post(
        f"/api/complaints/{cid}/nov",
        json={
            "issuing_official": "Officer Smith",
            "required_action": "Mow lawn and clear weeds below 6 inches.",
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
    deny2 = admin_client.patch(
        f"/api/calendar/reservations/{r2_id}",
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
    fin = admin_client.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})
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
    assert "Adopt Annual Budget" in draft.json()["minutes_notes"]
    assert draft.json()["minutes_status"] == "draft"

    # Approve minutes
    appr = admin_client.patch(f"/api/agendas/{aid}", json={"minutes_status": "approved"})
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

    rev = admin_client.delete(f"/api/agendas/{aid}/minutes-pdf")
    assert rev.status_code == 200
    assert rev.json()["has_uploaded_minutes"] is False
