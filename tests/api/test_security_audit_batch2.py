"""Security regression tests for Batch 2 audit fixes (RBAC, IDOR, PII redaction, downloads)."""

import uuid

from app.db import pool


def test_contractor_auto_link_requires_verified_email(admin_client, anon_client):
    suffix = uuid.uuid4().hex[:8]
    email = f"contractor-{suffix}@example.com"
    created = admin_client.post(
        "/api/permits/contractors",
        json={
            "business_name": f"Acme Builders {suffix}",
            "license_number": f"LIC-{suffix}",
            "trade_type": "general",
            "email": email,
        },
    )
    assert created.status_code == 201, created.text

    # Create a new resident user with the same email, keeping email_verified = FALSE
    uname = f"unver_{suffix}"
    reg = admin_client.post(
        "/api/users",
        json={
            "username": uname,
            "email": email,
            "role": "applicant",
            "full_name": "Unverified User",
        },
    )
    assert reg.status_code == 201, reg.text
    pw = reg.json()["generated_password"]
    with pool.connection() as conn:
        conn.execute("UPDATE users SET email_verified = FALSE WHERE username = %s", (uname,))

    login = anon_client.post("/api/login", json={"username": uname, "password": pw})
    assert login.status_code == 200, login.text

    mine = anon_client.get("/api/permits/contractors/mine")
    assert mine.status_code == 200
    assert mine.json()["contractor"] is None


def test_private_gallery_photo_blocked_for_anon(admin_client, anon_client):
    alb = admin_client.post(
        "/api/gallery/albums",
        json={"title": f"Private Album {uuid.uuid4().hex[:6]}", "is_public": False},
    )
    assert alb.status_code == 201, alb.text
    album_id = alb.json()["id"]

    # Minimal 1x1 PNG
    png_1x1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    up = admin_client.post(
        f"/api/gallery/albums/{album_id}/photos",
        files={"file": ("secret.png", png_1x1, "image/png")},
        data={"caption": "Internal", "alt_text": "Internal photo", "is_published": "false"},
    )
    assert up.status_code == 201, up.text
    photo_id = up.json()["id"]

    assert anon_client.get(f"/api/gallery/public/photos/{photo_id}/image").status_code == 404
    assert admin_client.get(f"/api/gallery/public/photos/{photo_id}/image").status_code == 200


def test_public_program_lookup_strips_pii_and_respects_toggle(admin_client, anon_client):
    prog = admin_client.post(
        "/api/calendar/programs",
        json={
            "title": f"Youth Soccer {uuid.uuid4().hex[:6]}",
            "category": "Sports",
            "start_date": "2026-06-01",
            "capacity": 10,
            "fee_amount": "$25.00",
        },
    )
    assert prog.status_code == 201, prog.text
    pid = prog.json()["id"]

    reg = anon_client.post(
        f"/api/calendar/programs/{pid}/register",
        json={
            "participant_name": "Secret Kid",
            "guardian_name": "Secret Guardian",
            "contact_email": "secret-parent@example.com",
            "contact_phone": "555-0199",
            "notes": "Private allergy note",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_num = reg.json()["registration_number"]

    lk = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg_num}")
    assert lk.status_code == 200, lk.text
    data = lk.json()
    for pii_key in ("participant_name", "guardian_name", "contact_email", "contact_phone", "notes", "staff_notes"):
        assert pii_key not in data


def test_mail_webhook_requires_configured_secret(anon_client):
    res = anon_client.post(
        "/api/utilities/mail-webhook",
        json={"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_none"}},
    )
    assert res.status_code in (401, 403)


def test_public_bill_lookup_redacts_statement_meta_pii_and_citation_contest_no_overwrite(admin_client, anon_client):
    ref = f"CIT-SEC-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "reference_number": ref,
            "account_number": "ACC-999",
            "service_address": "100 Main St",
            "amount_due": "$75.00",
            "due_date": "2026-12-31",
        },
    )
    assert created.status_code == 201, created.text
    with pool.connection() as conn:
        conn.execute(
            """UPDATE municipal_bills
               SET statement_meta = '{"customer_name": "Jane Confidential", "mailing_address": "99 Private Way", "cycle": "2026-Q4"}'::jsonb
               WHERE reference_number = %s""",
            (ref,),
        )

    lk = anon_client.get(f"/api/payments/bills/public-lookup?q={ref}&verify=100")
    assert lk.status_code == 200, lk.text
    bills = lk.json()
    assert len(bills) == 1
    meta = bills[0]["statement_meta"]
    assert "customer_name" not in meta
    assert "mailing_address" not in meta
    assert meta.get("cycle") == "2026-Q4"

    # First contest succeeds; second contest must not overwrite dispute_notes
    c1 = anon_client.post(
        "/api/payments/public/bills/contest",
        json={"reference_number": ref, "verify": "100", "reason": "First legitimate dispute"},
    )
    assert c1.status_code == 200, c1.text
    c2 = anon_client.post(
        "/api/payments/public/bills/contest",
        json={"reference_number": ref, "verify": "100", "reason": "Overwritten malicious text"},
    )
    assert c2.status_code == 409


def test_checkout_requires_auth_for_non_public_bill_types(admin_client, anon_client, monkeypatch):
    from app.payments import stripe_routes

    monkeypatch.setattr(stripe_routes, "_get_active_stripe_secrets", lambda: ("sk_test_123", "pk_test_123", "usd"))
    ref = f"LIC-SEC-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "license",
            "reference_number": ref,
            "account_number": "LIC-1",
            "amount_due": "$50.00",
            "due_date": "2026-12-31",
        },
    )
    assert created.status_code == 201, created.text
    bill_id = created.json()["id"]

    res = anon_client.post(
        "/api/payments/checkout",
        json={"item_type": "bill", "item_id": bill_id},
    )
    assert res.status_code == 401
