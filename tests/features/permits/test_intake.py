"""Applications staff enter for residents, and documents an application still needs."""

import uuid

import pytest
from psycopg.errors import CheckViolation
from tests.support.pdf_files import small_pdf


@pytest.fixture()
def db(api_client):
    from app.db import pool

    def run(query, params=()):
        with pool.connection() as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else None

    return run


def _ok(res):
    assert res.status_code in (200, 201), res.text
    return res.json()


def _apply(client, admin, *, use_fields=None, **fields):
    tag = uuid.uuid4().hex[:8]
    ptype = _ok(admin.post("/api/permits/admin/types", json={"name": f"Type {tag}"}))
    use = _ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype["id"], "name": f"Use {tag}", **(use_fields or {})}))
    return _ok(client.post("/api/permits", json={
        "permit_type_id": ptype["id"], "permit_use_id": use["id"], "applicant_name": "Pat Resident",
        "property_address": f"{tag} Elm St", "accepted_terms": True, **fields,
    }))


def _resident(client, db, *, verified):
    me = client.get("/api/me").json()
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    db("UPDATE users SET email = %s, email_verified = %s WHERE username = %s", (email, verified, me["username"]))
    return me["username"], email


def _verification(db, username, email):
    """What the link in the email sends."""
    from app.auth.sessions import issue_email_verification_token
    from app.db import pool

    user_id = db("SELECT id FROM users WHERE username = %s", (username,))[0][0]
    with pool.connection() as conn:
        body = issue_email_verification_token(conn, user_id, username, email, "http://localhost")[2]
    return {"token": body.split("verify_email=")[1].split()[0]}


def _mine(client):
    return {p["id"] for p in _ok(client.get("/api/permits/mine"))}


def test_counter_application_appears_for_the_resident_with_that_verified_address(admin_client, applicant_client, db):
    username, email = _resident(applicant_client, db, verified=True)
    permit = _apply(admin_client, admin_client, applicant_email=email.upper())
    assert permit["applicant_username"] == username
    assert permit["id"] in _mine(applicant_client)


def test_unverified_address_gets_nothing_until_it_is_verified(admin_client, applicant_client, db):
    username, email = _resident(applicant_client, db, verified=False)
    permit = _apply(admin_client, admin_client, applicant_email=email)
    assert permit["id"] not in _mine(applicant_client)
    assert applicant_client.get(f"/api/permits/{permit['id']}").status_code == 403

    _ok(applicant_client.post("/api/email-verification/confirm", json=_verification(db, username, email)))
    assert permit["id"] in _mine(applicant_client)


def test_permits_are_given_to_their_resident_while_the_module_is_off(admin_client, applicant_client, db):
    username, email = _resident(applicant_client, db, verified=False)
    permit = _apply(admin_client, admin_client, applicant_email=email)
    db("UPDATE core_modules SET enabled = FALSE WHERE module_id = 'permits'")
    _ok(applicant_client.post("/api/email-verification/confirm", json=_verification(db, username, email)))
    assert db("SELECT applicant_username FROM permits WHERE id = %s", (permit["id"],))[0][0] == username


def test_an_address_is_not_verified_if_its_permits_cannot_be_given(admin_client, applicant_client, db):
    username, email = _resident(applicant_client, db, verified=False)
    permit = _apply(admin_client, admin_client, applicant_email=email)
    token = _verification(db, username, email)
    verified = "SELECT email_verified FROM users WHERE username = %s"
    audits = "SELECT count(*) FROM core_audit_log WHERE action = 'user.email_verified' AND actor_username = %s"
    db(f"ALTER TABLE permits ADD CONSTRAINT refuse_everyone CHECK (applicant_username <> '{username}')")
    try:
        with pytest.raises(CheckViolation):
            applicant_client.post("/api/email-verification/confirm", json=token)
    finally:
        db("ALTER TABLE permits DROP CONSTRAINT refuse_everyone")
    assert db(verified, (username,))[0][0] is False and db(audits, (username,))[0][0] == 0
    _ok(applicant_client.post("/api/email-verification/confirm", json=token))  # the link still works
    assert db(verified, (username,))[0][0] is True and db(audits, (username,))[0][0] == 1
    assert permit["id"] in _mine(applicant_client)


def test_address_typed_by_an_applicant_never_moves_a_permit(admin_client, applicant_client, api_app, db):
    from fastapi.testclient import TestClient

    _, email = _resident(applicant_client, db, verified=True)
    other = TestClient(api_app, headers={"X-Requested-With": "test"})
    name = f"other_{uuid.uuid4().hex[:8]}"
    _ok(other.post("/api/register", json={"first_name": "Pat", "username": name, "password": "Correct-Horse-9-Battery", "email": f"{name}@example.com"}))
    permit = _apply(other, admin_client, applicant_email=email)
    assert permit["id"] not in _mine(applicant_client) and permit["id"] in _mine(other)


def test_missing_documents_are_listed_until_they_are_added(admin_client, applicant_client):
    permit = _apply(applicant_client, admin_client, use_fields={"requires_plans": True, "requires_survey": True})
    assert permit["missing_documents"] == ["Design Plans", "Land Survey / Photos"]
    updated = _ok(applicant_client.post(
        f"/api/permits/{permit['id']}/documents", data={"doc_category": "Design Plans"},
        files={"file": ("plans.pdf", small_pdf(), "application/pdf")},
    ))
    assert updated["missing_documents"] == ["Land Survey / Photos"]


def test_registered_contractor_certificate_counts_as_insurance(admin_client, db):
    contractor = _ok(admin_client.post("/api/permits/contractors", json={"license_number": uuid.uuid4().hex[:8], "business_name": "Test Builders"}))
    fields = {"use_fields": {"requires_coi": True}, "contractor_id": contractor["id"]}
    assert _apply(admin_client, admin_client, **fields)["missing_documents"] == ["Certificate of Insurance"]
    db("UPDATE contractor_licenses SET coi_object_key = 'coi.pdf' WHERE id = %s", (contractor["id"],))
    assert _apply(admin_client, admin_client, **fields)["missing_documents"] == []
    db("UPDATE contractor_licenses SET insurance_expires_at = '2020-01-01' WHERE id = %s", (contractor["id"],))
    assert _apply(admin_client, admin_client, **fields)["missing_documents"] == ["Certificate of Insurance"]
