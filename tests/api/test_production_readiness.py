"""Integration tests for production readiness, payments/refunds, schedulers, CSV importers, and legal templates."""
from datetime import date, datetime, timedelta, timezone
import uuid


def test_readiness_and_request_id_header(anon_client):
    """GET /api/ready verifies DB + storage connectivity and returns X-Request-ID."""
    res = anon_client.get("/api/ready", headers={"X-Request-ID": "req-test-123"})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ready"
    assert res.json()["checks"]["database"]["ok"] is True
    assert res.json()["checks"]["storage"]["ok"] is True
    assert res.headers.get("X-Request-ID") == "req-test-123"


def test_rate_limiting_and_login_brute_force_protection(anon_client, monkeypatch):
    """Rate limiter and login brute-force tracker return 429 with Retry-After when enabled."""
    from app import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    rate_limit.login_tracker.reset()

    try:
        # 1. Trigger login brute-force lockout after 8 failed attempts
        uname = f"locktest_{uuid.uuid4().hex[:6]}"
        for _ in range(8):
            r = anon_client.post("/api/login", json={"username": uname, "password": "wrong"})
            assert r.status_code == 401
        locked = anon_client.post("/api/login", json={"username": uname, "password": "wrong"})
        assert locked.status_code == 429
        assert int(locked.headers.get("Retry-After", "0")) >= 1

        # 2. Trigger public endpoint sliding-window rate limit (password-reset limit is 5 / 300s)
        rate_limit.rate_limiter.reset()
        for _ in range(5):
            r = anon_client.post("/api/password-reset", json={"email": "nobody@example.com"})
            assert r.status_code in (200, 400, 404)
        throttled = anon_client.post("/api/password-reset", json={"email": "nobody@example.com"})
        assert throttled.status_code == 429
    finally:
        rate_limit.rate_limiter.reset()
        rate_limit.login_tracker.reset()


def test_partial_payments_refunds_transactions_and_auto_late_fees(admin_client):
    """Test partial payment status, transaction ledger, refunds, and automated late-fee runner."""
    from app import payments

    past_due = (date.today() - timedelta(days=10)).isoformat()
    bill = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "utility",
            "payer_name": "Pat Payer",
            "payer_email": "pat@example.com",
            "description": "Water Bill",
            "amount_due": "$100.00",
            "due_date": past_due,
        },
    )
    assert bill.status_code == 201, bill.text
    bid = bill.json()["id"]

    # 1. Partial payment sets status to 'partial'
    p1 = admin_client.post(
        f"/api/payments/bills/{bid}/record-payment",
        json={"payment_amount": "40.00", "payment_method": "check", "payment_ref": "CHK-101"},
    )
    assert p1.status_code == 200
    assert p1.json()["payment_status"] == "partial"
    assert p1.json()["amount_paid"] == "$40.00"

    # 2. Automated late fees apply to overdue partial/unpaid bills
    cfg = admin_client.put(
        "/api/payments/automation-settings",
        json={
            "auto_late_fees_enabled": True,
            "grace_days": 5,
            "flat_fee": "$15.00",
            "percent_fee": 0.0,
            "delinquency_notice_days": 7,
            "send_emails": False,
        },
    )
    assert cfg.status_code == 200
    run_res = payments.run_daily_late_fees_and_delinquency()
    assert run_res["enabled"] is True
    assert run_res["late_fees_applied"] >= 1

    # 3. Over-refund is rejected (400); valid partial refund updates status and ledger
    bad_ref = admin_client.post(
        f"/api/payments/bills/{bid}/refund",
        json={"refund_amount": "90.00", "refund_method": "check"},
    )
    assert bad_ref.status_code == 400

    ok_ref = admin_client.post(
        f"/api/payments/bills/{bid}/refund",
        json={"refund_amount": "40.00", "refund_method": "check", "refund_ref": "CHK-202", "reason": "Returned check"},
    )
    assert ok_ref.status_code == 200
    assert ok_ref.json()["payment_status"] == "unpaid"  # a returned check leaves the debt owed
    assert ok_ref.json()["amount_paid"] == "$0.00"

    txns = admin_client.get(f"/api/payments/bills/{bid}/transactions")
    assert txns.status_code == 200
    kinds = [t["kind"] for t in txns.json()]
    assert "payment" in kinds and "refund" in kinds


def test_scheduled_notice_and_agenda_auto_publishing(admin_client):
    """Scheduled notices and agendas with past publish timestamps auto-publish when runner runs."""
    from app import agendas, notices

    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()

    # 1. Draft notice with past publish_at
    n = admin_client.post(
        "/api/notices",
        json={
            "title": "Scheduled Water Main Notice",
            "category": "public_notice",
            "summary": "Scheduled maintenance.",
            "publish_at": past_iso,
            "is_published": False,
        },
    )
    assert n.status_code == 201, n.text
    nid = n.json()["id"]
    assert n.json()["is_published"] is False

    pub_n = notices.run_scheduled_publishing()
    assert pub_n >= 1
    n_list = admin_client.get("/api/notices/public").json()
    assert any(item["id"] == nid for item in n_list)

    # 2. Draft agenda with past scheduled_publish_at
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Scheduled Auto-Publish Agenda", "body": "City Council", "meeting_date": "2026-12-20"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]
    upd = admin_client.patch(f"/api/agendas/{aid}", json={"scheduled_publish_at": past_iso})
    assert upd.status_code == 200

    pub_a = agendas.run_scheduled_publishing()
    assert pub_a >= 1
    loaded = admin_client.get(f"/api/agendas/{aid}").json()
    assert loaded["finalized_at"] is not None


def test_bulk_csv_importers_parcels_contractors_and_permits(admin_client):
    """Bulk CSV importers for parcels, contractors, and historical permits work with templates."""
    # 1. Parcels template + import
    tpl_p = admin_client.get("/api/permits/parcels/import-template.csv")
    assert tpl_p.status_code == 200
    pid = f"PAR-{uuid.uuid4().hex[:6].upper()}"
    csv_p = f"parcel_id,address,owner_name\n{pid},500 Import Rd,Jane Owner\n".encode()
    imp_p = admin_client.post("/api/permits/parcels/import-csv", files={"file": ("parcels.csv", csv_p, "text/csv")})
    assert imp_p.status_code == 200
    assert imp_p.json()["imported"] == 1

    # 2. Contractors template + import
    tpl_c = admin_client.get("/api/permits/contractors/import-template.csv")
    assert tpl_c.status_code == 200
    lic = f"LIC-{uuid.uuid4().hex[:6].upper()}"
    csv_c = f"license_number,business_name,license_type,status\n{lic},CSV Builders LLC,Electrical,active\n".encode()
    imp_c = admin_client.post("/api/permits/contractors/import-csv", files={"file": ("contractors.csv", csv_c, "text/csv")})
    assert imp_c.status_code == 200
    assert imp_c.json()["imported"] == 1

    # 3. Historical permits template + import
    tpl_h = admin_client.get("/api/permits/import-template.csv")
    assert tpl_h.status_code == 200
    pnum = f"PRM-HIST-{uuid.uuid4().hex[:6].upper()}"
    csv_h = (
        "permit_number,permit_type_name,applicant_name,property_address,fee_amount,payment_status,status\n"
        f"{pnum},Building Permit,Old Owner,100 Legacy Way,$100.00,paid,closed\n"
    ).encode()
    imp_h = admin_client.post("/api/permits/import-csv", files={"file": ("permits.csv", csv_h, "text/csv")})
    assert imp_h.status_code == 200
    assert imp_h.json()["imported"] == 1


def test_legal_and_accessibility_templates_seed_idempotently(admin_client, anon_client):
    """Seeding legal & accessibility templates creates hidden drafts once and skips on repeat."""
    tpls = admin_client.get("/api/pages/legal-templates")
    assert tpls.status_code == 200
    assert len(tpls.json()) == 3

    s1 = admin_client.post("/api/pages/seed-legal-templates")
    assert s1.status_code == 200
    assert set(s1.json()["created"]) == {"accessibility-statement", "privacy-policy", "terms-of-use"}

    s2 = admin_client.post("/api/pages/seed-legal-templates")
    assert s2.status_code == 200
    assert s2.json()["created"] == []
    assert set(s2.json()["skipped"]) == {"accessibility-statement", "privacy-policy", "terms-of-use"}

    pub = anon_client.get("/api/pages/public")
    assert pub.status_code == 200
    slugs = {p["slug"] for p in pub.json().get("pages", [])}
    # The templates contain placeholders, so residents must not see them until staff publish them.
    assert not {"accessibility-statement", "privacy-policy", "terms-of-use"} & slugs
    seeded = [p for p in admin_client.get("/api/pages").json() if p["slug"] == "privacy-policy"]
    assert admin_client.patch(f"/api/pages/{seeded[0]['id']}", json={"is_public": True}).status_code == 200
    slugs = {p["slug"] for p in anon_client.get("/api/pages/public").json()["pages"]}
    assert "privacy-policy" in slugs
