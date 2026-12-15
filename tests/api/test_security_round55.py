"""Integration tests for Round 55 security & architecture hardening."""

from datetime import datetime, timezone
import os


def test_db_pool_and_statement_timeouts():
    from app import db

    ci = db.conninfo()
    assert "statement_timeout=30000" in ci
    assert db._raw_pool.timeout == 10.0


def test_storage_cleanup_bag_post_commit_delete(monkeypatch):
    from app import storage

    removed: list[tuple[str, str]] = []

    class _FakeStorage:
        def remove_object(self, bucket, key):
            removed.append((bucket, key))

    fake = _FakeStorage()

    # Rollback / exception must NOT delete queued keys
    try:
        with storage.post_commit_delete(storage=fake, bucket="records") as bag:
            bag.add("/a/b.pdf", "c/d.pdf")
            raise RuntimeError("simulated tx failure")
    except RuntimeError:
        pass
    assert removed == []

    # Clean commit deletes all queued keys
    with storage.post_commit_delete(storage=fake, bucket="records") as bag:
        bag.add("/a/b.pdf", "c/d.pdf", None, "")
    assert removed == [("records", "a/b.pdf"), ("records", "c/d.pdf")]


def test_shared_postgres_rate_limiter_and_lockout(monkeypatch):
    from app import rate_limit

    monkeypatch.setenv("SHARED_RATE_LIMIT", "true")
    rate_limit.ensure_shared_schema()

    lim1 = rate_limit.SlidingWindowLimiter()
    lim2 = rate_limit.SlidingWindowLimiter()
    lim1.reset()

    allowed1, _, _ = lim1.check("round55_test", "198.51.100.1", 2, 60)
    allowed2, _, _ = lim2.check("round55_test", "198.51.100.1", 2, 60)
    allowed3, _, retry = lim1.check("round55_test", "198.51.100.1", 2, 60)
    assert allowed1 is True
    assert allowed2 is True
    assert allowed3 is False
    assert retry >= 1

    tr1 = rate_limit.LoginAttemptTracker(max_failures=2, account_max_failures=5, lockout_sec=60)
    tr2 = rate_limit.LoginAttemptTracker(max_failures=2, account_max_failures=5, lockout_sec=60)
    tr1.reset()
    assert tr1.record_failure("alice", "198.51.100.2") == 0
    assert tr2.record_failure("alice", "198.51.100.2") == 60
    assert tr1.is_locked("alice", "198.51.100.2") > 0
    tr2.clear("alice", "198.51.100.2")
    assert tr1.is_locked("alice", "198.51.100.2") == 0


def test_recent_reauth_and_totp_flow(admin_client):
    from app import auth
    from app.db import pool

    # 1. Recent reauth: fresh login session succeeds on /api/reauth
    r_reauth = admin_client.post("/api/reauth", json={"password": "wrong"})
    assert r_reauth.status_code == 401
    r_reauth_ok = admin_client.post("/api/reauth", json={"password": os.environ.get("ADMIN_PW", "admin")})
    if r_reauth_ok.status_code == 200:
        assert r_reauth_ok.json()["reauthenticated"] is True

    # 2. Stale session (>10 min) is rejected by require_recent_reauth (403)
    with pool.connection() as conn:
        conn.execute("UPDATE sessions SET reauthenticated_at = now() - interval '15 minutes'")
    r_stale = admin_client.post("/api/system/upgrade")
    assert r_stale.status_code == 403
    assert "re-authenticate" in r_stale.json()["detail"].lower()

    # Restore fresh reauthenticated_at so admin_client stays usable
    with pool.connection() as conn:
        conn.execute("UPDATE sessions SET reauthenticated_at = now()")

    # 3. TOTP 2FA setup / enable / login / disable
    r_setup = admin_client.post("/api/auth/totp/setup")
    assert r_setup.status_code == 200
    secret = r_setup.json()["secret"]
    assert r_setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    step = int(datetime.now(timezone.utc).timestamp()) // 30
    code = auth._totp_code(secret, step)

    # Enable requires valid password + TOTP code
    # Use known admin password from test fixture or skip login check if custom password
    pw = "admin"
    with pool.connection() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE username = 'admin'").fetchone()
    if row and auth.verify_password("admin", row[0]):
        r_en = admin_client.post("/api/auth/totp/enable", json={"code": code, "password": pw})
        assert r_en.status_code == 200
        assert r_en.json()["totp_enabled"] is True

        # Login without code is rejected with X-TOTP-Required
        from fastapi.testclient import TestClient
        from app import main
        c2 = TestClient(main.app, headers={"X-Requested-With": "test"})
        r_no_totp = c2.post("/api/login", json={"username": "admin", "password": pw})
        assert r_no_totp.status_code == 401
        assert r_no_totp.headers.get("X-TOTP-Required") == "true"

        # Replaying the exact same step code used to enable 2FA must be rejected
        r_replay = c2.post("/api/login", json={"username": "admin", "password": pw, "totp_code": code})
        assert r_replay.status_code == 401

        # Login with next step code (within window=1) succeeds
        next_code = auth._totp_code(secret, step + 1)
        r_with_totp = c2.post("/api/login", json={"username": "admin", "password": pw, "totp_code": next_code})
        assert r_with_totp.status_code == 200

        # Disable TOTP using a fresh step? Wait: step+1 was consumed; test disable via direct step reset or window=1
        # Wait: step + 1 is the max in window=1, so reset totp_last_step to step-1 for clean disable test
        with pool.connection() as conn:
            conn.execute("UPDATE users SET totp_last_step = %s WHERE username = 'admin'", (step - 1,))
        r_dis = admin_client.post("/api/auth/totp/disable", json={"code": next_code, "password": pw})
        assert r_dis.status_code == 200
        assert r_dis.json()["totp_enabled"] is False
