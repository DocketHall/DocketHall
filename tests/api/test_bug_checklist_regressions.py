"""Regression tests for fixes in BUG_CHECKLIST.md."""

import uuid


def test_agenda_whitespace_title_preserved(admin_client):
    res = admin_client.post(
        "/api/agendas",
        json={"title": "Budget Workshop", "body": "City Council", "meeting_date": "2026-12-15"},
    )
    assert res.status_code == 201
    ag_id = res.json()["id"]
    try:
        patch = admin_client.patch(f"/api/agendas/{ag_id}", json={"title": "   "})
        assert patch.status_code == 200
        assert patch.json()["title"] == "Budget Workshop"
    finally:
        admin_client.delete(f"/api/agendas/{ag_id}")


def test_codification_duplicate_returns_409(admin_client):
    prefix = f"9{uuid.uuid4().hex[:3].upper()}"
    ch = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": prefix, "title": "Test Chapter"},
    )
    assert ch.status_code == 201
    ch_id = ch.json()["id"]
    try:
        dup_ch = admin_client.post(
            "/api/codification/chapters",
            json={"code_prefix": prefix, "title": "Duplicate Chapter"},
        )
        assert dup_ch.status_code == 409

        sec = admin_client.post(
            "/api/codification/sections",
            json={"chapter_id": ch_id, "section_number": f"{prefix}.010", "title": "Sec 1"},
        )
        assert sec.status_code == 201
        dup_sec = admin_client.post(
            "/api/codification/sections",
            json={"chapter_id": ch_id, "section_number": f"{prefix}.010", "title": "Sec 1 Dup"},
        )
        assert dup_sec.status_code == 409
    finally:
        admin_client.delete(f"/api/codification/chapters/{ch_id}")


def test_forms_and_pages_third_same_day_slug_collision(admin_client):
    title = f"Collision {uuid.uuid4().hex[:6]}"
    form_ids = []
    page_ids = []
    try:
        for _ in range(3):
            f_res = admin_client.post(
                "/api/forms",
                json={
                    "title": title,
                    "fields": [{"label": "Note"}, {"key": "email", "label": "Email", "type": "email"}],
                },
            )
            assert f_res.status_code == 201
            form_ids.append(f_res.json()["id"])

            p_res = admin_client.post("/api/pages", json={"title": title, "body": "Body"})
            assert p_res.status_code == 201
            page_ids.append(p_res.json()["id"])

        csv_res = admin_client.get(f"/api/forms/{form_ids[0]}/submissions.csv")
        assert csv_res.status_code == 200
        header = csv_res.text.splitlines()[0]
        assert "Email" in header
    finally:
        for fid in form_ids:
            admin_client.delete(f"/api/forms/{fid}")
        for pid in page_ids:
            admin_client.delete(f"/api/pages/{pid}")


def test_foia_created_at_and_whitespace_fulfilled(admin_client):
    res = admin_client.post(
        "/api/records/requests/public",
        json={
            "requester_name": "Alex Tester",
            "requester_email": "alex@example.com",
            "subject": "Checklist FOIA Test",
            "description": "Testing created_at and fulfilled_at",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["created_at"] is not None

    reqs = admin_client.get("/api/records/requests", params={"q": data["request_number"]}).json()
    req_id = reqs[0]["id"]
    try:
        upd = admin_client.patch(f"/api/records/requests/{req_id}", json={"status": "  FULFILLED  "})
        assert upd.status_code == 200
        assert upd.json()["status"] == "fulfilled"
        assert upd.json()["fulfilled_at"] is not None
    finally:
        admin_client.delete(f"/api/records/requests/{req_id}")


def test_public_share_card_and_gl_reconciliation(admin_client):
    n = admin_client.post(
        "/api/notices",
        json={"title": "Share Card Notice", "category": "news", "summary": "OG test", "is_published": True},
    )
    assert n.status_code == 201
    nid = n.json()["id"]
    try:
        r_share = admin_client.get("/api/public/share-card", params={"path": f"/notices/{nid}"})
        assert r_share.status_code == 200
        assert "Share Card Notice" in r_share.text
    finally:
        admin_client.delete(f"/api/notices/{nid}")

    r_rec = admin_client.get("/api/payments/reconciliation", params={"bill_type": "permit"})
    assert r_rec.status_code == 200
    assert "summary" in r_rec.json()


def test_login_records_auth_login_in_audit_log(admin_client):
    audit_res = admin_client.get("/api/audit", params={"target_type": "user", "q": "auth.login"})
    assert audit_res.status_code == 200
    items = audit_res.json().get("items", [])
    assert any(it.get("action") == "auth.login" for it in items)
