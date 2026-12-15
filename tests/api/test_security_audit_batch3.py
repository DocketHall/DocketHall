"""Security regression tests for Batch 3 audit fixes (SSO, ALLOWED_HOSTS, DEMO_MODE)."""

from starlette.requests import Request

from app.integrations import get_app_base_url


def test_sso_error_redirect_url_encoded(anon_client):
    res = anon_client.get(
        "/api/auth/o365/callback?error=access_denied%26injected%3D1",
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["location"] == "/?sso_error=sso_failed"
    assert "injected" not in res.headers["location"]

    ok_res = anon_client.get(
        "/api/auth/o365/callback?error=access_denied",
        follow_redirects=False,
    )
    assert ok_res.status_code == 302
    assert ok_res.headers["location"] == "/?sso_error=access_denied"


def test_get_app_base_url_respects_allowed_hosts(monkeypatch):
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.setenv("ALLOWED_HOSTS", "portal.city.gov,*.dockethall.com")

    evil_req = Request(
        {
            "type": "http",
            "scheme": "https",
            "path": "/",
            "headers": [(b"host", b"evil.attacker.com"), (b"origin", b"https://evil.attacker.com")],
        }
    )
    assert get_app_base_url(evil_req, require_configured=False) == "http://localhost:8080"

    ok_req = Request(
        {
            "type": "http",
            "scheme": "https",
            "path": "/",
            "headers": [(b"host", b"oak.dockethall.com"), (b"origin", b"https://oak.dockethall.com")],
        }
    )
    assert get_app_base_url(ok_req, require_configured=False) == "https://oak.dockethall.com"


def test_demo_mode_blocks_password_reset_confirm_and_backup_import(admin_client, anon_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")

    reset_res = anon_client.post(
        "/api/password-reset/confirm",
        json={"token": "dummy-token", "new_password": "NewPassword123!"},
    )
    assert reset_res.status_code == 403

    imp_res = admin_client.post(
        "/api/backup/import",
        files={"file": ("backup.zip", b"not-a-zip", "application/zip")},
    )
    assert imp_res.status_code == 403
