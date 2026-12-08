"""API tests for Parks & Recreation program catalog, capacity/waitlist, auto-promotion, and CSV roster."""
from __future__ import annotations


def test_program_registration_capacity_waitlist_and_auto_promote(admin_client, applicant_client, anon_client):
    assert anon_client.get("/api/calendar/programs").status_code == 401
    assert applicant_client.get("/api/calendar/programs").status_code == 403

    prog = admin_client.post(
        "/api/calendar/programs",
        json={
            "title": "Youth Soccer Clinic",
            "category": "Youth Sports",
            "age_group": "Ages 6-10",
            "location": "North Park",
            "schedule_summary": "Sat 9:00 AM - 11:00 AM",
            "start_date": "2026-12-20",
            "capacity": 1,
            "fee_amount": "$25.00",
            "is_public": True,
            "status": "open",
        },
    )
    assert prog.status_code == 201, prog.text
    prog_id = prog.json()["id"]
    assert prog.json()["spots_remaining"] == 1

    pub_list = anon_client.get("/api/calendar/programs/public")
    assert pub_list.status_code == 200
    assert any(p["id"] == prog_id and p["spots_remaining"] == 1 for p in pub_list.json())

    # First registrant gets confirmed
    r1 = anon_client.post(
        f"/api/calendar/programs/{prog_id}/register",
        json={
            "participant_name": "Alex Rivera",
            "participant_age": "8",
            "guardian_name": "Maria Rivera",
            "contact_email": "maria@example.com",
        },
    )
    assert r1.status_code == 201, r1.text
    reg1 = r1.json()
    assert reg1["status"] == "confirmed"
    assert reg1["payment_status"] == "unpaid"
    assert reg1["registration_number"].startswith("REG-")

    # Second registrant gets waitlisted automatically
    r2 = anon_client.post(
        f"/api/calendar/programs/{prog_id}/register",
        json={
            "participant_name": "Sam Lee",
            "participant_age": "9",
            "guardian_name": "Chris Lee",
            "contact_email": "chris@example.com",
        },
    )
    assert r2.status_code == 201, r2.text
    reg2 = r2.json()
    assert reg2["status"] == "waitlisted"

    # Public lookup works
    lk = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg2['registration_number']}")
    assert lk.status_code == 200, lk.text
    assert lk.json()["status"] == "waitlisted"

    # Cancelling reg1 auto-promotes reg2 to confirmed
    cancel = admin_client.patch(
        f"/api/calendar/programs/registrations/{reg1['id']}",
        json={"status": "cancelled"},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json().get("promoted_registration_number") == reg2["registration_number"]

    lk_after = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg2['registration_number']}")
    assert lk_after.status_code == 200
    assert lk_after.json()["status"] == "confirmed"

    # Roster CSV export
    csv_res = admin_client.get(f"/api/calendar/programs/{prog_id}/registrations/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Alex Rivera" in csv_res.text and "Sam Lee" in csv_res.text
