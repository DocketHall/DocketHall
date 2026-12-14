"""API tests for role-aware Action Gavel pending notifications & resolution."""
from __future__ import annotations

from app.db import pool


def test_notifications_role_based_pending_and_resolve(admin_client, anon_client):
    # Register resident and engineer accounts via /api/register
    r_app = anon_client.post(
        "/api/register",
        json={"username": "res_notif", "email": "res_notif@example.com", "password": "Password123!"},
    )
    assert r_app.status_code == 201, r_app.text

    r_eng = anon_client.post(
        "/api/register",
        json={"username": "eng_notif", "email": "eng_notif@example.com", "password": "Password123!"},
    )
    assert r_eng.status_code == 201, r_eng.text

    # Seed an approved unpaid permit, a routed workflow step, a permit message, and an agenda proposal
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username = 'res_notif'")
            res_id = cur.fetchone()[0]
            cur.execute(
                "UPDATE users SET role = 'non_admin_staff', title = 'City Engineer', permissions = '[\"permits.manage\"]'::jsonb WHERE username = 'eng_notif'"
            )
            cur.execute(
                """
                INSERT INTO permits (permit_number, applicant_user_id, applicant_username, applicant_name, property_address, status, payment_status, fee_amount)
                VALUES ('P-NOTIF-1', %s, 'res_notif', 'Resident One', '100 Main St', 'approved', 'unpaid', '$50')
                RETURNING id
                """,
                (res_id,),
            )
            pid = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status)
                VALUES (%s, 'Engineering Review', 'Engineering', 'eng_notif', 'pending')
                """,
                (pid,),
            )
            cur.execute(
                """
                INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body)
                VALUES (%s, 'eng_notif', 'non_admin_staff', FALSE, 'Drainage plan looks good.')
                """,
                (pid,),
            )
            cur.execute(
                """
                INSERT INTO council_submissions (submitted_username, title, status)
                VALUES ('council_notif', 'Sidewalk Repair Proposal', 'pending')
                """
            )
        conn.commit()

    # 1. Resident sees Payment Due + New Message
    res_login = anon_client.post("/api/login", json={"username": "res_notif", "password": "Password123!"})
    assert res_login.status_code == 200
    res_pending = anon_client.get("/api/notifications/pending")
    assert res_pending.status_code == 200
    res_badges = {it["badge"] for it in res_pending.json()["items"]}
    assert "Payment Due" in res_badges
    assert "New Message" in res_badges

    # 2. Engineer sees Routed to You
    eng_login = anon_client.post("/api/login", json={"username": "eng_notif", "password": "Password123!"})
    assert eng_login.status_code == 200
    eng_pending = anon_client.get("/api/notifications/pending")
    assert eng_pending.status_code == 200
    assert any(it["badge"] == "Routed to You" for it in eng_pending.json()["items"])

    # 3. Admin/Clerk sees Feedback + Agenda Proposal, and can resolve one
    adm_pending = admin_client.get("/api/notifications/pending")
    assert adm_pending.status_code == 200
    adm_items = adm_pending.json()["items"]
    assert any(it["badge"] == "Feedback" for it in adm_items)
    proposal = next(it for it in adm_items if it["badge"] == "Agenda Proposal")

    r_res = admin_client.post("/api/notifications/resolve", json={"item_key": proposal["key"]})
    assert r_res.status_code == 200
    adm_after = admin_client.get("/api/notifications/pending").json()["items"]
    assert all(it["key"] != proposal["key"] for it in adm_after)


def test_all_public_submissions_gavel_and_channel_routing(admin_client, anon_client):
    """All public submissions appear in Gavel and respect per-event user/email/gavel routing."""
    from app import integrations

    # Enable full module set so all tables exist
    assert admin_client.post("/api/modules/admin/preset", json={"preset": "full"}).status_code == 200

    # Create a staff user with complaints.manage
    r_staff = anon_client.post(
        "/api/register",
        json={"username": "staff_notif2", "email": "staff_notif2@example.com", "password": "Password123!"},
    )
    assert r_staff.status_code == 201, r_staff.text

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username = 'staff_notif2'")
            staff2_id = cur.fetchone()[0]
            cur.execute(
                "UPDATE users SET role = 'admin_staff' WHERE id = %s",
                (staff2_id,),
            )
            # Seed a 311 work order, a complaint, a FOIA request, and a contested citation
            cur.execute(
                """
                INSERT INTO public_works_orders (work_order_number, category, location, description, priority, status)
                VALUES ('WO-NOTIF-1', 'Pothole', '200 Elm St', 'Large pothole', 'urgent', 'open')
                """
            )
            cur.execute(
                """
                INSERT INTO complaints (complaint_number, subject_property_address, conduct_description, complainant_name, status)
                VALUES ('CMP-NOTIF-1', '300 Pine St', 'Tall weeds', 'Neighbor', 'submitted')
                """
            )
            cur.execute(
                """
                INSERT INTO public_records_requests (request_number, requester_name, subject, status)
                VALUES ('FOIA-NOTIF-1', 'Jane Doe', 'Budget records', 'submitted')
                """
            )
            cur.execute(
                """
                INSERT INTO municipal_bills (reference_number, bill_type, description, amount_due, payment_status, dispute_status, dispute_notes)
                VALUES ('CIT-NOTIF-1', 'citation', 'Overtime parking', '$25.00', 'unpaid', 'contested', 'Meter was broken')
                """
            )
        conn.commit()

    # Default: admin sees all four items
    pending = admin_client.get("/api/notifications/pending")
    assert pending.status_code == 200
    badges = {it["badge"] for it in pending.json()["items"]}
    assert {"311 / Work Order", "New Complaint", "FOIA Request", "Citation Contested"}.issubset(badges)

    # Route complaints_work_order ONLY to staff2_id with gavel=True, email=False
    # and complaints_submitted with gavel=False, email=True
    r_put = admin_client.put(
        "/api/integrations/notifications/complaints",
        json={
            "rules": {
                "complaints_work_order": {
                    "user_ids": [staff2_id],
                    "extra_emails": "crew@city.gov",
                    "gavel_enabled": True,
                    "email_enabled": False,
                },
                "complaints_submitted": {
                    "user_ids": [staff2_id],
                    "extra_emails": "",
                    "gavel_enabled": False,
                    "email_enabled": True,
                },
            }
        },
    )
    assert r_put.status_code == 200, r_put.text
    saved = r_put.json()["rules"]
    assert saved["complaints_work_order"]["gavel_enabled"] is True
    assert saved["complaints_work_order"]["email_enabled"] is False
    assert saved["complaints_submitted"]["gavel_enabled"] is False
    assert saved["complaints_submitted"]["email_enabled"] is True

    # Verify email recipient resolution respects email_enabled flag
    with pool.connection() as conn:
        assert integrations._resolve_event_recipients(conn, "complaints_work_order") == []
        assert integrations._resolve_event_recipients(conn, "complaints_submitted") == ["staff_notif2@example.com"]

    # Admin (not staff2_id) should no longer see 311 / Work Order or New Complaint
    adm_badges = {it["badge"] for it in admin_client.get("/api/notifications/pending").json()["items"]}
    assert "311 / Work Order" not in adm_badges
    assert "New Complaint" not in adm_badges

    # staff2_id sees 311 / Work Order, but NOT New Complaint (gavel_enabled=False)
    assert anon_client.post("/api/login", json={"username": "staff_notif2", "password": "Password123!"}).status_code == 200
    s2_badges = {it["badge"] for it in anon_client.get("/api/notifications/pending").json()["items"]}
    assert "311 / Work Order" in s2_badges
    assert "New Complaint" not in s2_badges
