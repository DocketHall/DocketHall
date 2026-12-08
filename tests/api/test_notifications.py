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
                "UPDATE users SET role = 'non_admin_staff', title = 'City Engineer' WHERE username = 'eng_notif'"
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
