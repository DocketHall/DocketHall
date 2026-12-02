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


def test_form_forward_emails_on_submit(admin_client, monkeypatch):
    sent_calls = []
    from app import integrations

    def fake_send_direct_email(recipients, subject, body, **kwargs):
        sent_calls.append((list(recipients), subject, body))

    monkeypatch.setattr(integrations, "send_direct_email", fake_send_direct_email)

    f_res = admin_client.post(
        "/api/forms",
        json={
            "title": "Planner Consultation Test",
            "allow_anonymous": False,
            "forward_emails": "planner@birchwood.gov, engineer@birchwood.gov",
            "fields": [{"key": "topic", "label": "Topic", "type": "text", "required": True}],
        },
    )
    assert f_res.status_code == 201
    fid = f_res.json()["id"]
    assert f_res.json()["forward_emails"] == "planner@birchwood.gov, engineer@birchwood.gov"
    try:
        pub = admin_client.get("/api/forms/public").json()
        pub_match = next(f for f in pub if f["id"] == fid)
        assert "forward_emails" not in pub_match

        sub = admin_client.post(
            f"/api/forms/public/{fid}/submit",
            json={"submitter_name": "Pat", "submitter_email": "pat@example.com", "responses": {"topic": "Setback"}},
        )
        assert sub.status_code == 201
        assert any(
            recips == ["planner@birchwood.gov", "engineer@birchwood.gov"] and "Setback" in body
            for recips, _subj, body in sent_calls
        )

        # Verify AI list_forms + update_form tools work together
        from app.ai_assistant import _execute_tool
        from app.ai_tools_ext import execute_ext_tool
        from app.db import pool

        staff_user = {"id": 1, "username": "admin", "role": "admin", "permissions": []}
        listed, _ = _execute_tool("list_forms", {"query": "Planner Consultation Test"}, staff_user)
        assert listed["ok"] and any(f["id"] == fid for f in listed["forms"])
        with pool.connection() as conn:
            updated, act = execute_ext_tool(
                conn,
                "update_form",
                {"form_id": fid, "description": "First 60 minutes per property per year are free."},
                staff_user,
            )
            assert updated["ok"] and updated["form_id"] == fid
            assert act["route"] == "/app/forms-manage"
    finally:
        admin_client.delete(f"/api/forms/{fid}")


def test_missing_s3_permit_document_returns_404_not_500(admin_client):
    cat = admin_client.get("/api/permits/public/catalog").json()
    types = cat.get("types") or []
    uses = cat.get("uses") or []
    if not types or not uses:
        return
    ptype_id = types[0]["id"]
    matching_uses = [u for u in uses if u.get("permit_type_id") in (None, ptype_id)] or uses
    p_res = admin_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": matching_uses[0]["id"],
            "applicant_name": "Missing File",
            "applicant_email": "mf@example.com",
            "property_address": "100 Main St",
            "description": "Missing file 404 test",
            "accepted_terms": True,
        },
    )
    assert p_res.status_code == 201
    pid = p_res.json()["id"]
    from app.db import pool
    with pool.connection() as conn:
        did = conn.execute(
            "INSERT INTO permit_documents (permit_id, filename, object_key) VALUES (%s, 'missing.pdf', 'permits/missing/nope.pdf') RETURNING id",
            (pid,),
        ).fetchone()[0]
    try:
        dl = admin_client.get(f"/api/permits/{pid}/documents/{did}/download")
        assert dl.status_code == 404
    finally:
        admin_client.delete(f"/api/permits/{pid}")


def test_form_fields_and_options_round_trip(admin_client, anon_client):
    created = admin_client.post(
        "/api/forms",
        json={
            "title": "Mascot Poll Round-Trip Test",
            "form_kind": "poll",
            "description": "Vote for mascot",
            "is_public": True,
            "fields": [
                {
                    "key": "squirrel_color",
                    "section": "Vote",
                    "label": "Favorite squirrel?",
                    "type": "radio",
                    "required": True,
                    "options": ["red", "gray"],
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    fid = created.json()["id"]
    try:
        patched = admin_client.patch(
            f"/api/forms/{fid}",
            json={
                "fields": [
                    {
                        "key": "squirrel_color",
                        "section": "Vote",
                        "label": "Favorite squirrel?",
                        "type": "radio",
                        "required": True,
                        "options": ["red", "gray", "black"],
                    },
                    {
                        "key": "backup_choice",
                        "section": "Vote",
                        "label": "Second choice?",
                        "type": "select",
                        "required": False,
                        "options": ["fox", "flying"],
                    },
                ]
            },
        )
        assert patched.status_code == 200, patched.text
        p_fields = patched.json()["fields"]
        assert p_fields[0]["options"] == ["red", "gray", "black"]
        assert p_fields[1]["options"] == ["fox", "flying"]

        pub = anon_client.get("/api/forms/public")
        assert pub.status_code == 200
        match = [f for f in pub.json() if f["id"] == fid]
        assert len(match) == 1
        assert match[0]["fields"][0]["options"] == ["red", "gray", "black"]
        assert match[0]["fields"][1]["options"] == ["fox", "flying"]
    finally:
        admin_client.delete(f"/api/forms/{fid}")
