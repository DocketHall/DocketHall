# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.from tests.support.questions import agree


"""Session and sign in limits."""

from __future__ import annotations

import re
import time
import uuid

import pytest

from tests.support.questions import agree

MULTIPART = {"Content-Type": "multipart/form-data; boundary=b"}

# ------------------------------------------------------------- request bodies
def _chunks(total, seen, size=1024 * 1024):
    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.zip"\r\n\r\n'
    yield head
    for _ in range(total // size):
        seen.append(size)
        yield b"x" * size
    yield b"\r\n--b--\r\n"

PASSWORD = "SafePassword!234"

def _client(api_app):
    from fastapi.testclient import TestClient

    return TestClient(api_app, headers={"X-Requested-With": "test"})

def _register(api_app, **extra):
    client = _client(api_app)
    name = f"res_{uuid.uuid4().hex[:10]}"
    body = {"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": PASSWORD, **extra}
    res = client.post("/api/register", json=body)
    assert res.status_code == 201, res.text
    return client, body

@pytest.fixture()
def outbox(monkeypatch):
    from app.messages import mail

    sent = []
    monkeypatch.setenv("APP_BASE_URL", "http://localhost:8080")
    monkeypatch.setattr(mail, "send_direct_email", lambda to, subj, body, **kw: sent.append(body) or True)
    return sent

# ------------------------------------------------------------- email verification
def _token(body):
    return re.search(r"/#verify_email=([\w-]+)", body).group(1)

@pytest.fixture()
def rate_limits(monkeypatch):
    from app.limits import rate_limit

    monkeypatch.setattr(rate_limit, "is_rate_limiting_enabled", lambda: True)
    rate_limit.rate_limiter.reset()
    rate_limit.login_tracker.reset()
    yield rate_limit
    rate_limit.rate_limiter.reset()
    rate_limit.login_tracker.reset()


@pytest.mark.parametrize("path", ["/api/backup/import", "/api/records/documents", "/api/agendas/1/packet-pdf"])
def test_large_body_needs_sign_in_before_it_is_read(anon_client, monkeypatch, path):
    from starlette.formparsers import MultiPartParser

    async def never(self):
        raise AssertionError("the body was parsed")

    monkeypatch.setattr(MultiPartParser, "parse", never)
    res = anon_client.post(path, content=b"x" * (3 * 1024 * 1024), headers=MULTIPART)
    assert res.status_code == 401


def test_unsized_body_is_cut_off_at_the_anonymous_limit(anon_client):
    res = anon_client.post("/api/backup/import", content=_chunks(8 * 1024 * 1024, []), headers=MULTIPART)
    assert res.status_code == 401


def test_small_bodies_and_signed_in_uploads_still_reach_the_route(anon_client, admin_client):
    assert anon_client.post("/api/login", json={"username": "nobody", "password": "x"}).status_code == 401
    res = agree(
        admin_client, "POST", "/api/backup/import", files={"file": ("a.zip", b"x" * (3 * 1024 * 1024), "application/zip")}
    )
    assert res.status_code == 400
    assert "not a valid .zip" in res.text


def test_evidence_upload_limit_without_an_account(anon_client):
    big = b"x" * (27 * 1024 * 1024)
    assert anon_client.post("/api/complaints/999999/documents", files={"file": ("a.pdf", big)}).status_code == 413
    ok_size = b"x" * (3 * 1024 * 1024)
    res = anon_client.post("/api/complaints/999999/documents", files={"file": ("a.pdf", ok_size)})
    assert res.status_code in (403, 404)


def test_email_link_only_works_for_the_account_it_was_sent_for(api_app, anon_client, outbox):
    owner, _ = _register(api_app)
    token = _token(outbox[-1])
    stranger, _ = _register(api_app)

    assert anon_client.post("/api/email-verification/confirm", json={"token": token}).status_code == 401
    assert stranger.post("/api/email-verification/confirm", json={"token": token}).status_code == 403
    assert owner.get("/api/me").json()["email_verified"] is False
    assert owner.post("/api/email-verification/confirm", json={"token": token}).status_code == 200
    assert owner.get("/api/me").json()["email_verified"] is True


def test_an_email_link_never_confirms_somebody_elses_address(api_app, outbox):
    """Both have a link waiting, so each could be mistaken for the other's."""
    people = []
    for _ in range(2):
        client, _body = _register(api_app)
        people.append((client, _token(outbox[-1])))
    (first, firsts), (second, seconds) = people
    for client, others in ((first, seconds), (second, firsts)):
        assert client.post("/api/email-verification/confirm", json={"token": others}).status_code == 403
        assert client.get("/api/me").json()["email_verified"] is False
    for client, own in people:
        assert client.post("/api/email-verification/confirm", json={"token": own}).status_code == 200


def test_changing_email_cancels_reset_links(api_app, outbox):
    from app.db import pool

    client, body = _register(api_app)
    client.post("/api/password-reset/request", json={"identifier": body["username"]})
    uid = client.get("/api/me").json()["id"]
    res = client.put("/api/my-account/profile", json={"email": f"new-{body['email']}"})
    assert res.status_code == 200, res.text
    assert res.json()["email_verified"] is False
    with pool.connection() as conn:
        left = conn.execute("SELECT count(*) FROM password_reset_tokens WHERE user_id = %s", (uid,)).fetchone()[0]
    assert left == 0


# ------------------------------------------------------------- sessions and lockout
def test_session_cannot_be_extended_past_its_maximum(api_app):
    from app.auth import config as auth_config
    from app.db import pool

    client, _ = _register(api_app)
    uid = client.get("/api/me").json()["id"]
    with pool.connection() as conn:
        conn.execute(
            "UPDATE sessions SET created_at = now() - %s + interval '10 minutes', "
            "expires_at = now() + interval '1 minute' WHERE user_id = %s",
            (auth_config.SESSION_MAX_LIFETIME, uid),
        )
    assert client.post("/api/session/extend").status_code == 200
    with pool.connection() as conn:
        left = conn.execute(
            "SELECT extract(epoch FROM expires_at - now()) FROM sessions WHERE user_id = %s", (uid,)
        ).fetchone()[0]
    assert 540 < left <= 600


def test_support_token_expiry_is_bounded_by_password_confirmation():
    from app.auth import platform_support as auth_platform_support, config as auth_config

    limit = int(auth_config.SESSION_MAX_LIFETIME.total_seconds())
    started = int(time.time()) - limit + 60
    token = auth_platform_support.issue_platform_token("default", auth_time=started)
    assert int(token.split(".")[2]) == started + limit


def test_other_peoples_failures_do_not_lock_out_a_known_browser(api_app, rate_limits, monkeypatch):
    client, body = _register(api_app)
    creds = {"username": body["username"], "password": PASSWORD}
    assert client.post("/api/login", json=creds).status_code == 200
    # Failures by email and by username count against the same account.
    for i in range(20):
        name = body["email"] if i % 2 else body["username"]
        rate_limits.login_tracker.record_failure(body["username"], f"203.0.113.{i}")
        assert name
    monkeypatch.setattr(rate_limits, "get_client_ip", lambda request: "198.51.100.7")
    assert _client(api_app).post("/api/login", json=creds).status_code == 429
    assert client.post("/api/login", json=creds).status_code == 200


def test_failures_by_email_and_username_share_one_counter(api_app, rate_limits):
    _, body = _register(api_app)
    guesser = _client(api_app)
    for i in range(8):
        name = body["email"] if i % 2 else body["username"]
        assert guesser.post("/api/login", json={"username": name, "password": "wrong"}).status_code == 401
    assert guesser.post("/api/login", json={"username": body["email"], "password": "wrong"}).status_code == 429


def test_registration_conflicts_are_limited(api_app, rate_limits, monkeypatch):
    monkeypatch.setattr(rate_limits, "match_rate_limit_rule", lambda method, path: None)
    _, body = _register(api_app)
    client = _client(api_app)
    codes = [
        client.post("/api/register", json={"first_name": "Pat", "email": body["email"], "password": PASSWORD}).status_code
        for _ in range(6)
    ]
    assert codes == [409] * 5 + [429]


def test_ipv6_network_is_one_client(rate_limits):
    key = rate_limits.client_rate_key
    assert key("2001:db8:1:2::1") == key("2001:db8:1:2:ffff::9") != key("2001:db8:1:3::1")
    assert key("203.0.113.5") == "203.0.113.5" == key("::ffff:203.0.113.5")
    assert key("default:someone@example.com") == "default:someone@example.com"
    for i in range(3):
        assert rate_limits.rate_limiter.check("t6", f"2001:db8::{i + 1}", 3, 60)[0]
    assert not rate_limits.rate_limiter.check("t6", "2001:db8::99", 3, 60)[0]


def test_support_account_second_factor(api_app, monkeypatch):
    import base64

    from app.auth import two_factor as auth_two_factor

    secret = base64.b32encode(uuid.uuid4().bytes + b"1234").decode().rstrip("=")
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", "support2fa")
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", "Sup3rS3cretSupport!")
    monkeypatch.setenv("PLATFORM_SUPPORT_TOTP_SECRET", secret)
    creds = {"username": "support2fa", "password": "Sup3rS3cretSupport!"}
    missing = _client(api_app).post("/api/login", json=creds)
    assert missing.status_code == 401 and missing.headers.get("X-TOTP-Required") == "true"
    code = auth_two_factor._totp_code(secret, int(time.time()) // 30)
    assert _client(api_app).post("/api/login", json={**creds, "totp_code": code}).status_code == 200
    assert _client(api_app).post("/api/login", json={**creds, "totp_code": code}).status_code == 401


# ------------------------------------------------------------- admin rules
def test_admin_cannot_change_another_admins_email(admin_client):
    from app.auth import passwords as auth_passwords
    from app.db import pool

    name = f"admin_{uuid.uuid4().hex[:8]}"
    with pool.connection() as conn:
        uid = conn.execute(
            "INSERT INTO users (username, email, password_hash, role) VALUES (%s, %s, %s, 'admin') RETURNING id",
            (name, f"{name}@example.com", auth_passwords.hash_password(PASSWORD)),
        ).fetchone()[0]
    try:
        assert admin_client.patch(f"/api/users/{uid}", json={"email": "x@example.com"}).status_code == 403
        assert admin_client.patch(f"/api/users/{uid}", json={"title": "Clerk"}).status_code == 200
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM users WHERE id = %s", (uid,))


def test_every_backup_export_needs_a_recent_password(admin_client):
    from app.db import pool

    uid = admin_client.get("/api/me").json()["id"]
    with pool.connection() as conn:
        conn.execute("UPDATE sessions SET reauthenticated_at = now() - interval '1 hour' WHERE user_id = %s", (uid,))
    assert admin_client.get("/api/backup/export?include_users=false").status_code == 403
    assert admin_client.post("/api/backup/run-offsite").status_code == 403


def test_sso_auto_provisioning_needs_a_domain_list(admin_client):
    res = admin_client.put("/api/integrations/o365", json={
        "enabled": True, "tenant_id": "11111111-2222-3333-4444-555555555555",
        "client_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "client_secret": "s",
        "allowed_domains": " , ", "auto_provision": True, "default_role": "non_admin_staff",
    })
    assert res.status_code == 400 and "domains" in res.text


def test_platform_token_with_non_ascii_characters_is_refused(monkeypatch):
    from app.refusals import Refusal
    from app.tenancy import hosted_cities

    monkeypatch.setenv("PLATFORM_ADMIN_TOKEN", "expected")
    with pytest.raises(Refusal) as exc:
        hosted_cities._require_platform_token("caf\u00e9")
    assert exc.value.status_code == 403


@pytest.mark.parametrize("address", ["https://city.example.gov", "http://localhost:8080", ""])
def test_the_public_development_key_is_used_only_when_asked_for(monkeypatch, address):
    from app.credentials import crypto

    for var in ("SECRETS_ENCRYPTION_KEY", "SECRETS_ENCRYPTION_KEY_FILE", "SESSION_SECRET", "SESSION_SECRET_FILE",
                "DOCKETHALL_TEST_PG", "DEMO_MODE", "ENVIRONMENT", "MANAGED_HOSTING", "ALLOW_DEV_ENCRYPTION_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("APP_BASE_URL", address)
    with monkeypatch.context() as patch:
        patch.setenv("ALLOW_DEV_ENCRYPTION_KEY", "true")
        saved = crypto.encrypt_secret("smtp-password")  # by a server that already used that key
    for refused in ({}, {"DEMO_MODE": "true"}, {"ALLOW_DEV_ENCRYPTION_KEY": "true", "ENVIRONMENT": "production"},
                    {"ALLOW_DEV_ENCRYPTION_KEY": "true", "MANAGED_HOSTING": "true"}):
        with monkeypatch.context() as patch:
            for name, value in refused.items():
                patch.setenv(name, value)
            with pytest.raises(RuntimeError, match="SECRETS_ENCRYPTION_KEY"):
                crypto.check_key()
    monkeypatch.setenv("ALLOW_DEV_ENCRYPTION_KEY", "true")
    crypto.check_key()
    assert crypto.decrypt_secret(saved) == "smtp-password"


# ------------------------------------------------------------- database role
def test_app_does_not_work_as_a_superuser(api_client):
    from app import db

    with db.pool.connection() as conn:
        name, is_super = conn.execute(
            "SELECT current_user, rolsuper FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
    assert name == db.APP_ROLE and is_super is False


def test_objects_from_a_restored_dump_are_handed_to_the_app(api_client):
    import psycopg
    from app import db

    with psycopg.connect(db.conninfo()) as conn:
        conn.execute("CREATE SCHEMA tenant_ownertest")
        conn.execute("CREATE TABLE tenant_ownertest.t (id BIGSERIAL PRIMARY KEY)")
        conn.execute("CREATE SEQUENCE tenant_ownertest.loose")
    try:
        db._prepare_app_role()
        with db.raw_connection() as conn:
            conn.execute("INSERT INTO tenant_ownertest.t DEFAULT VALUES")
            conn.execute("ALTER TABLE tenant_ownertest.t ADD COLUMN note TEXT")
            conn.execute("SELECT nextval('tenant_ownertest.loose')")
    finally:
        with db.raw_connection() as conn:
            conn.execute("DROP SCHEMA tenant_ownertest CASCADE")
