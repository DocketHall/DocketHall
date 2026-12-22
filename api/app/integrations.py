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
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Optional external integrations (e.g. Google Cloud API key configuration & validation)."""
from concurrent.futures import ThreadPoolExecutor
import contextvars
import json
import logging
import os
import re
import smtplib
import threading
import urllib.error
import urllib.request
from email.message import EmailMessage
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import (
    has_permission,
    is_managed_hosting,
    require_admin,
    require_infra_admin,
    require_not_demo_mode,
    require_permission,
    require_recent_reauth,
)
from .crypto import decrypt_config_secrets, decrypt_secret, encrypt_config_secrets, encrypt_secret
from .blog_utils import validate_optional_email
from .db import pool

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
logger = logging.getLogger(__name__)
_EMAIL_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="smtp-mail")
_MAX_PENDING_EMAIL_TASKS = 64
_EMAIL_QUEUE_SEM = threading.BoundedSemaphore(_MAX_PENDING_EMAIL_TASKS)


def _submit_background_email(fn, label: str) -> bool:
    """Queue `fn`. Returns False when the queue is full and the email was dropped."""
    if not _EMAIL_QUEUE_SEM.acquire(blocking=False):
        logger.warning("Email background queue full (%d pending); dropping %s", _MAX_PENDING_EMAIL_TASKS, label)
        return False
    ctx = contextvars.copy_context()

    def _worker() -> None:
        try:
            fn()
        finally:
            _EMAIL_QUEUE_SEM.release()

    try:
        _EMAIL_EXECUTOR.submit(ctx.run, _worker)
    except Exception:
        _EMAIL_QUEUE_SEM.release()
        raise
    return True

GOOGLE_DISCOVERY_URL = "https://www.googleapis.com/discovery/v1/apis?fields=kind"

SCHEMA = """
CREATE TABLE IF NOT EXISTS core_integrations (
    provider        TEXT PRIMARY KEY,
    enabled         BOOLEAN NOT NULL DEFAULT FALSE,
    api_key         TEXT NOT NULL DEFAULT '',
    project_id      TEXT NOT NULL DEFAULT '',
    config          JSONB NOT NULL DEFAULT '{}'::jsonb,
    validated_at    TIMESTAMPTZ,
    last_status     TEXT NOT NULL DEFAULT '',
    updated_by      TEXT NOT NULL DEFAULT '',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE core_integrations ADD COLUMN IF NOT EXISTS config JSONB NOT NULL DEFAULT '{}'::jsonb;
"""


def bootstrap() -> None:
    from .webhooks import WEBHOOK_SCHEMA

    with pool.connection() as conn:
        with conn.transaction():
            from .locks import AdvisoryLock
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.INTEGRATIONS_SCHEMA,))
            conn.execute(SCHEMA)
            conn.execute(WEBHOOK_SCHEMA)
            from .auth import _read_env_or_file

            smtp_email = os.environ.get("SMTP_SENDER_EMAIL", "").strip()
            smtp_pass = _read_env_or_file("SMTP_PASSWORD")
            smtp_user = os.environ.get("SMTP_USERNAME", "").strip()
            if smtp_email and smtp_pass:
                smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
                try:
                    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
                except ValueError:
                    smtp_port = 587
                cfg_seed: dict = {"smtp_host": smtp_host, "smtp_port": smtp_port}
                if smtp_user:
                    cfg_seed["smtp_username"] = smtp_user
                conflict_clause = (
                    "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE, api_key = EXCLUDED.api_key, "
                    "project_id = EXCLUDED.project_id, config = EXCLUDED.config, "
                    "last_status = 'Managed by environment', updated_by = 'system', updated_at = now()"
                    if is_managed_hosting()
                    else "ON CONFLICT (provider) DO NOTHING"
                )
                conn.execute(
                    "INSERT INTO core_integrations "
                    "(provider, enabled, api_key, project_id, config, last_status, updated_by, updated_at) "
                    "VALUES ('gmail_smtp', TRUE, %s, %s, %s, 'Seeded from environment', 'system', now()) "
                    + conflict_clause,
                    (encrypt_secret(smtp_pass), smtp_email, Jsonb(cfg_seed)),
                )


def _mask_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "••••••••"
    return f"{k[:4]}••••••••{k[-4:]}"


def get_google_cloud_api_key() -> str | None:
    """Return the configured Google Cloud API key if enabled, else None."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT api_key FROM core_integrations WHERE provider = 'google_cloud' AND enabled = TRUE"
        ).fetchone()
    if not row or not (row[0] or "").strip():
        return None
    return decrypt_secret(row[0].strip())


def _validate_google_api_key(api_key: str) -> tuple[bool, str]:
    """Validate a Google Cloud API key by calling Google's Discovery API."""
    from .auth import is_demo_mode
    if is_demo_mode():
        return False, "External API key validation is disabled in the public demo."
    key = (api_key or "").strip()
    if not key:
        return False, "API key cannot be empty."

    req = urllib.request.Request(
        GOOGLE_DISCOVERY_URL,
        headers={"X-Goog-Api-Key": key, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return True, "Valid Google Cloud API key (Discovery API responded 200 OK)."
            return False, f"Unexpected response from Google Cloud API (HTTP {resp.status})."
    except urllib.error.HTTPError as exc:
        body_bytes = exc.read(64 * 1024)
        msg = f"HTTP {exc.code}"
        reason = ""
        try:
            payload = json.loads(body_bytes.decode("utf-8"))
            err = payload.get("error") or {}
            if err.get("message"):
                msg = err["message"]
            for d in err.get("details") or []:
                if isinstance(d, dict) and d.get("reason"):
                    reason = d["reason"]
                    break
        except Exception:
            pass
        if reason in ("API_KEY_SERVICE_BLOCKED", "SERVICE_DISABLED") or (
            exc.code == 403 and "permission denied on the service" in msg.lower()
        ):
            return True, "Valid Google Cloud API key (authenticated; restricted to selected Google Cloud APIs)."
        return False, f"Google Cloud rejected the API key: {msg}"
    except Exception:
        logger.warning("Unable to reach Google Cloud API for validation", exc_info=True)
        return False, "Unable to reach Google Cloud API for validation."


def _load_google_cloud_state(conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'google_cloud'"
    ).fetchone()
    if not row:
        return {
            "provider": "google_cloud",
            "enabled": False,
            "has_api_key": False,
            "api_key_masked": "",
            "project_id": "",
            "validated_at": None,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    plain_key = decrypt_secret(row[1] or "")
    return {
        "provider": "google_cloud",
        "enabled": bool(row[0]),
        "has_api_key": bool(plain_key.strip()),
        "api_key_masked": _mask_key(plain_key),
        "project_id": row[2] or "",
        "validated_at": row[3].isoformat() if row[3] else None,
        "last_status": row[4] or "",
        "updated_by": row[5] or "",
        "updated_at": row[6].isoformat() if row[6] else None,
    }


class GoogleCloudConfigIn(BaseModel):
    api_key: str | None = Field(None, max_length=512)
    project_id: str | None = Field(None, max_length=128)
    enabled: bool | None = None
    validate_key: bool = True


class GoogleCloudValidateIn(BaseModel):
    api_key: str | None = Field(None, max_length=512)


@router.get("/google-cloud")
def get_google_cloud_config(user: dict = Depends(require_admin)):
    with pool.connection() as conn:
        state = _load_google_cloud_state(conn)
    if is_managed_hosting() and not user.get("is_platform_support"):
        return {
            "provider": "google_cloud",
            "managed": True,
            "enabled": state["enabled"],
            "has_api_key": state["has_api_key"],
        }
    return state


@router.put("/google-cloud")
def update_google_cloud_config(
    body: GoogleCloudConfigIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying Google Cloud configuration")
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, project_id, validated_at, last_status "
            "FROM core_integrations WHERE provider = 'google_cloud'"
        ).fetchone()

    cur_enabled = bool(existing[0]) if existing else False
    cur_key = decrypt_secret((existing[1] or "") if existing else "")
    cur_project = (existing[2] or "") if existing else ""
    cur_val_at = existing[3] if existing else None
    cur_status = (existing[4] or "") if existing else ""

    new_key = cur_key if body.api_key is None else body.api_key.strip()
    new_project = cur_project if body.project_id is None else body.project_id.strip()
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if new_enabled and not new_key:
        raise HTTPException(status_code=400, detail="An API key is required to enable Google Cloud integration")

    validated_sql = "%s"
    validated_param = cur_val_at
    new_status = cur_status

    if body.api_key is not None:
        if new_key == "":
            new_enabled = False
            validated_param = None
            new_status = ""
        elif body.validate_key:
            ok, msg = _validate_google_api_key(new_key)
            if not ok:
                raise HTTPException(status_code=400, detail=msg)
            validated_sql = "now()"
            validated_param = None
            new_status = msg
        else:
            validated_param = None
            new_status = "Saved without validation"

    with pool.connection() as conn:
        if validated_sql == "now()":
            conn.execute(
                """
                INSERT INTO core_integrations
                    (provider, enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at)
                VALUES ('google_cloud', %s, %s, %s, now(), %s, %s, now())
                ON CONFLICT (provider) DO UPDATE SET
                    enabled = EXCLUDED.enabled,
                    api_key = EXCLUDED.api_key,
                    project_id = EXCLUDED.project_id,
                    validated_at = now(),
                    last_status = EXCLUDED.last_status,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """,
                (new_enabled, encrypt_secret(new_key), new_project, new_status, admin["username"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO core_integrations
                    (provider, enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at)
                VALUES ('google_cloud', %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (provider) DO UPDATE SET
                    enabled = EXCLUDED.enabled,
                    api_key = EXCLUDED.api_key,
                    project_id = EXCLUDED.project_id,
                    validated_at = EXCLUDED.validated_at,
                    last_status = EXCLUDED.last_status,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """,
                (new_enabled, encrypt_secret(new_key), new_project, validated_param, new_status, admin["username"]),
            )
        state = _load_google_cloud_state(conn)
    record_audit(
        admin["username"],
        "integrations.google_cloud_updated",
        "core_integrations",
        "google_cloud",
        f"Updated Google Cloud integration (enabled={new_enabled})",
    )
    return state


@router.post("/google-cloud/validate")
def validate_google_cloud_key(body: GoogleCloudValidateIn, admin: dict = Depends(require_infra_admin)):
    require_not_demo_mode("Validating Google Cloud API key")
    testing_saved = body.api_key is None or not body.api_key.strip()
    with pool.connection() as conn:
        if testing_saved:
            row = conn.execute(
                "SELECT api_key FROM core_integrations WHERE provider = 'google_cloud'"
            ).fetchone()
            key_to_test = decrypt_secret((row[0] or "").strip()) if row else ""
            if not key_to_test:
                raise HTTPException(status_code=400, detail="No Google Cloud API key is currently configured")
        else:
            key_to_test = body.api_key.strip()

    ok, msg = _validate_google_api_key(key_to_test)
    if testing_saved:
        with pool.connection() as conn:
            conn.execute(
                "UPDATE core_integrations SET "
                "validated_at = CASE WHEN %s THEN now() ELSE validated_at END, "
                "last_status = %s, updated_by = %s, updated_at = now() "
                "WHERE provider = 'google_cloud'",
                (ok, msg, admin["username"]),
            )
            state = _load_google_cloud_state(conn)
    else:
        with pool.connection() as conn:
            state = _load_google_cloud_state(conn)

    record_audit(
        admin["username"],
        "integrations.google_cloud_validated",
        "core_integrations",
        "google_cloud",
        f"Validated Google Cloud API key (valid={ok}, saved={testing_saved})",
    )
    return {"valid": ok, "message": msg, "config": state}


@router.delete("/google-cloud")
def delete_google_cloud_config(
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Removing Google Cloud configuration")
    with pool.connection() as conn:
        conn.execute("DELETE FROM core_integrations WHERE provider = 'google_cloud'")
        state = _load_google_cloud_state(conn)
    record_audit(
        admin["username"],
        "integrations.google_cloud_deleted",
        "core_integrations",
        "google_cloud",
        "Deleted Google Cloud integration",
    )
    return state


# ------------------------------------------------------------------ Outgoing SMTP & Per-Module Notification Routing
_VALID_NOTIFICATION_MODULES = {"agendas", "permits", "complaints", "calendar", "notices", "forms", "records", "blog", "citations", "sla"}


def _load_email_state(conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()
    if not row:
        return {
            "provider": "gmail_smtp",
            "enabled": False,
            "configured": False,
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 587,
            "smtp_username": "",
            "sender_email": "",
            "has_password": False,
            "password_masked": "",
            "validated_at": None,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    cfg = row[3] if isinstance(row[3], dict) else {}
    plain_pw = decrypt_secret(row[1] or "")
    return {
        "provider": "gmail_smtp",
        "enabled": bool(row[0]),
        # True only when a message would actually be sent.
        "configured": bool(row[0] and plain_pw.strip() and (row[2] or "").strip()),
        "smtp_host": (cfg.get("smtp_host") or "smtp.gmail.com").strip(),
        "smtp_port": int(cfg.get("smtp_port") or 587),
        "smtp_username": (cfg.get("smtp_username") or "").strip(),
        "sender_email": row[2] or "",
        "has_password": bool(plain_pw.strip()),
        "password_masked": _mask_key(plain_pw),
        "validated_at": row[4].isoformat() if row[4] else None,
        "last_status": row[5] or "",
        "updated_by": row[6] or "",
        "updated_at": row[7].isoformat() if row[7] else None,
    }


def _resolve_smtp_target(raw_host: str, *, resolve_dns: bool = True) -> tuple[str, str | None]:
    import ipaddress
    import socket

    host = (raw_host or "").strip()
    if not host:
        host = "smtp.gmail.com"
    if "://" in host or "/" in host or any(c.isspace() for c in host):
        raise ValueError("Invalid SMTP host format")
    allow_private = os.environ.get("ALLOW_PRIVATE_SMTP_HOST", "").strip().lower() in ("1", "true", "yes")
    low = host.lower().strip("[]")
    if low in ("localhost", "localhost.localdomain", "metadata.google.internal") or low.endswith(".localhost"):
        raise ValueError("SMTP host cannot target localhost or metadata hosts")

    def _check_ip(addr_str: str) -> str:
        ip = ipaddress.ip_address(addr_str)
        if getattr(ip, "ipv4_mapped", None) is not None:
            ip = ip.ipv4_mapped
        if allow_private:
            if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                raise ValueError("SMTP host cannot target loopback or link-local IPs")
        else:
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                raise ValueError("SMTP host cannot target private or internal IP addresses")
        return str(ip)

    if not allow_private:
        from .external_search import validate_public_url
        validate_public_url(f"https://{host}", resolve_dns=False)

    try:
        checked = _check_ip(low)
        return host, checked
    except ValueError as exc:
        if "cannot target" in str(exc):
            raise

    if not resolve_dns:
        return host, None

    try:
        infos = socket.getaddrinfo(low, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("SMTP host could not be resolved") from exc
    if not infos:
        raise ValueError("SMTP host could not be resolved")
    pinned_ip: str | None = None
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            checked = _check_ip(sockaddr[0])
            if pinned_ip is None:
                pinned_ip = checked
    if pinned_ip is None:
        raise ValueError("SMTP host could not be resolved")
    return host, pinned_ip


def _validate_smtp_host(raw_host: str, *, resolve_dns: bool = True) -> str:
    host, _ = _resolve_smtp_target(raw_host, resolve_dns=resolve_dns)
    return host


class _PinnedSMTP(smtplib.SMTP):
    """SMTP client that connects directly to a pre-validated IP while preserving TLS SNI/hostname."""

    def __init__(self, host: str, port: int, pinned_ip: str, timeout: float = 15):
        self._pinned_ip = pinned_ip
        super().__init__(host=host, port=port, timeout=timeout)

    def _get_socket(self, host, port, timeout):
        import socket
        return socket.create_connection((self._pinned_ip, port), timeout, self.source_address)


class _PinnedSMTP_SSL(smtplib.SMTP_SSL):
    """SMTP_SSL client that connects directly to a pre-validated IP while preserving TLS SNI/hostname."""

    def __init__(self, host: str, port: int, pinned_ip: str, timeout: float = 15, context=None):
        self._pinned_ip = pinned_ip
        super().__init__(host=host, port=port, timeout=timeout, context=context)

    def _get_socket(self, host, port, timeout):
        import socket
        new_socket = socket.create_connection((self._pinned_ip, port), timeout, self.source_address)
        return self.context.wrap_socket(new_socket, server_hostname=self._host)


def _send_smtp_mail(
    smtp_host: str,
    smtp_port: int,
    sender_email: str,
    app_password: str,
    to_emails: list[str],
    subject: str,
    body: str,
    *,
    smtp_username: str = "",
    extra_headers: dict[str, str] | None = None,
) -> None:
    from .auth import is_demo_mode
    if is_demo_mode():
        return
    smtp_host, pinned_ip = _resolve_smtp_target(smtp_host, resolve_dns=True)
    msg = EmailMessage()
    msg["From"] = sender_email
    msg["To"] = ", ".join(to_emails)
    msg["Subject"] = subject
    for name, value in (extra_headers or {}).items():
        msg[name] = value
    msg.set_content(body)
    import ssl
    login_user = (smtp_username or "").strip() or sender_email
    port_num = int(smtp_port)
    tls_ctx = ssl.create_default_context()
    if port_num == 465:
        with _PinnedSMTP_SSL(smtp_host, port_num, pinned_ip or smtp_host, timeout=15, context=tls_ctx) as smtp:
            smtp.login(login_user, app_password)
            smtp.send_message(msg)
    else:
        with _PinnedSMTP(smtp_host, port_num, pinned_ip or smtp_host, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls(context=tls_ctx)
            smtp.ehlo()
            smtp.login(login_user, app_password)
            smtp.send_message(msg)


def load_notification_routing(conn) -> dict:
    row = conn.execute(
        "SELECT config FROM core_integrations WHERE provider = 'email_routing'"
    ).fetchone()
    return dict(row[0]) if (row and isinstance(row[0], dict)) else {}


def should_show_gavel_event(routing: dict, event_key: str, user_id: int, has_default_perm: bool) -> bool:
    if not has_default_perm:
        return False
    rule = routing.get(event_key)
    if not isinstance(rule, dict):
        return True
    if rule.get("gavel_enabled") is False:
        return False
    user_ids = [int(uid) for uid in (rule.get("user_ids") or []) if isinstance(uid, int) or str(uid).isdigit()]
    if user_ids:
        return user_id in user_ids
    return True


def _resolve_event_recipients(conn, event_key: str) -> list[str]:
    routing = load_notification_routing(conn)
    ev = routing.get(event_key)
    if not isinstance(ev, dict):
        return []
    if ev.get("email_enabled") is False:
        return []

    recipients: list[str] = []
    seen: set[str] = set()

    user_ids = [int(uid) for uid in (ev.get("user_ids") or []) if isinstance(uid, int) or str(uid).isdigit()]
    if user_ids:
        u_rows = conn.execute(
            "SELECT email FROM users WHERE id = ANY(%s) AND is_active = TRUE AND email <> '' "
            "AND role NOT IN ('applicant', 'read_only')",
            (user_ids,),
        ).fetchall()
        for (em,) in u_rows:
            clean = (em or "").strip()
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                recipients.append(clean)

    for raw_em in (ev.get("extra_emails") or "").split(","):
        clean = raw_em.strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            recipients.append(clean)

    return recipients


def _is_allowed_host(netloc: str) -> bool:
    """Validate host header against ALLOWED_HOSTS env var (fail-closed when unset)."""
    raw = os.environ.get("ALLOWED_HOSTS", "").strip()
    if not raw:
        return False
    clean_netloc = (netloc or "").strip()
    if not clean_netloc or "@" in clean_netloc or "/" in clean_netloc or "\\" in clean_netloc:
        return False
    host = clean_netloc.split(":", 1)[0].strip().lower()
    if not host:
        return False
    for pat in (p.strip().lower() for p in raw.split(",") if p.strip()):
        if pat.startswith("*."):
            if host == pat[2:] or host.endswith(pat[1:]):
                return True
        elif host == pat:
            return True
    return False


def get_app_base_url(request: Request | None = None, *, require_configured: bool = True) -> str:
    """Resolve the public base URL for links in notification emails."""
    from .tenancy import get_current_tenant_slug, is_multi_tenant, resolve_tenant_base_url

    if is_multi_tenant():
        tenant_url = resolve_tenant_base_url()
        if tenant_url:
            return tenant_url
        if (get_current_tenant_slug() or "default").lower() != "default":
            return ""
    env_url = os.environ.get("APP_BASE_URL", "").strip().rstrip("/")
    if env_url:
        return env_url
    if require_configured:
        # Only trust localhost when APP_BASE_URL is unset so Origin/Host cannot poison reset/SSO links.
        # Allow FastAPI TestClient's synthetic "testserver" host strictly under CIVICDESK_TEST_PG=1.
        if request is not None:
            raw_host = (request.headers.get("host") or "").strip()
            if "@" in raw_host or "/" in raw_host or "\\" in raw_host:
                return ""
            host = raw_host.split(":", 1)[0].strip().lower()
            allowed_local = ("localhost", "127.0.0.1")
            if os.environ.get("CIVICDESK_TEST_PG", "").strip() == "1":
                allowed_local = ("localhost", "127.0.0.1", "testserver")
            if host in allowed_local:
                return f"http://{raw_host}"
        return ""
    if request is not None:
        origin = (request.headers.get("origin") or "").strip().rstrip("/")
        if origin.startswith(("http://", "https://")):
            po = urlparse(origin)
            if _is_allowed_host(po.netloc):
                return origin
        referer = (request.headers.get("referer") or "").strip()
        if referer.startswith(("http://", "https://")):
            p = urlparse(referer)
            if p.scheme and p.netloc and _is_allowed_host(p.netloc):
                return f"{p.scheme}://{p.netloc}"
        raw_proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip().lower()
        proto = raw_proto if raw_proto in ("http", "https") else "http"
        host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
        if host and _is_allowed_host(host):
            return f"{proto}://{host}"
    return "http://localhost:8080"


def send_notification_email(
    event_key: str,
    subject: str,
    body: str,
    *,
    link_path: str = "",
    request: Request | None = None,
) -> int:
    """Best-effort background email notification routed per-module/event to selected users & emails.

    Returns how many recipients it was queued for (0 when email is off or nobody is selected).
    """
    if link_path:
        base = get_app_base_url(request, require_configured=True)
        if base:
            path = link_path if link_path.startswith("/") else f"/{link_path}"
            body = f"{body}\n\nOpen in DocketHall (login required if not signed in): {base}{path}"
    try:
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT enabled, api_key, project_id, config "
                "FROM core_integrations WHERE provider = 'gmail_smtp'"
            ).fetchone()
            if not row or not row[0]:
                return 0
            app_pw = decrypt_secret((row[1] or "").strip())
            sender = (row[2] or "").strip()
            cfg = row[3] if isinstance(row[3], dict) else {}
            if not sender or not app_pw:
                return 0
            smtp_host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
            smtp_port = int(cfg.get("smtp_port") or 587)
            smtp_user = (cfg.get("smtp_username") or "").strip()
            recipients = _resolve_event_recipients(conn, event_key)
    except Exception:
        logger.warning("Failed loading SMTP config for notification event %s", event_key, exc_info=True)
        return 0

    if not recipients:
        return 0

    def _worker():
        try:
            _send_smtp_mail(smtp_host, smtp_port, sender, app_pw, recipients, subject, body, smtp_username=smtp_user)
        except Exception:
            logger.warning("Background notification email failed for event %s", event_key, exc_info=True)

    return len(recipients) if _submit_background_email(_worker, f"notification:{event_key}") else 0


def send_direct_email(
    to_emails: list[str],
    subject: str,
    body: str,
    *,
    link_path: str = "",
    request: Request | None = None,
) -> int:
    """Best-effort background email directly to explicit recipient addresses (e.g. permit applicant).

    Returns how many recipients it was queued for.
    """
    cleaned = [e.strip() for e in to_emails if e and "@" in e]
    if not cleaned:
        return 0
    if link_path:
        base = get_app_base_url(request, require_configured=True)
        if base:
            path = link_path if link_path.startswith("/") else f"/{link_path}"
            body = f"{body}\n\nOpen in DocketHall (login required if not signed in): {base}{path}"
    try:
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT enabled, api_key, project_id, config "
                "FROM core_integrations WHERE provider = 'gmail_smtp'"
            ).fetchone()
            if not row or not row[0]:
                return 0
            app_pw = decrypt_secret((row[1] or "").strip())
            sender = (row[2] or "").strip()
            cfg = row[3] if isinstance(row[3], dict) else {}
            if not sender or not app_pw:
                return 0
            smtp_host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
            smtp_port = int(cfg.get("smtp_port") or 587)
            smtp_user = (cfg.get("smtp_username") or "").strip()
    except Exception:
        logger.warning("Failed loading SMTP config for direct email", exc_info=True)
        return 0

    def _worker():
        try:
            _send_smtp_mail(smtp_host, smtp_port, sender, app_pw, cleaned, subject, body, smtp_username=smtp_user)
        except Exception:
            logger.warning("Background direct email failed", exc_info=True)

    return len(cleaned) if _submit_background_email(_worker, "direct_email") else 0


class EmailConfigIn(BaseModel):
    smtp_host: str | None = Field(None, max_length=255)
    smtp_port: int | None = Field(None, ge=1, le=65535)
    smtp_username: str | None = Field(None, max_length=254)
    sender_email: str | None = Field(None, max_length=254)
    app_password: str | None = Field(None, max_length=512)
    enabled: bool | None = None


_MAX_NOTIFICATION_RECIPIENTS = 25
_MAX_NOTIFICATION_USER_IDS = 50


def _parse_and_validate_email_list(raw: str, *, field_label: str, max_count: int = _MAX_NOTIFICATION_RECIPIENTS) -> list[str]:
    if any(ord(c) < 32 or c == "\x7f" for c in (raw or "")):
        raise HTTPException(status_code=400, detail=f"{field_label} contains invalid characters")
    emails = [e.strip() for e in (raw or "").split(",") if e.strip()]
    if len(emails) > max_count:
        raise HTTPException(status_code=400, detail=f"{field_label} may contain at most {max_count} email addresses")
    for em in emails:
        try:
            validate_optional_email(em)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid email address in {field_label}") from exc
    return emails


class EmailTestIn(BaseModel):
    to_email: str = Field("", max_length=2000)


class NotificationRuleIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=_MAX_NOTIFICATION_USER_IDS)
    extra_emails: str = Field("", max_length=2000)
    email_enabled: bool = True
    gavel_enabled: bool = True


class ModuleNotificationsIn(BaseModel):
    rules: dict[str, NotificationRuleIn] = Field(default_factory=dict, max_length=100)


@router.get("/email")
def get_email_config(user: dict = Depends(require_admin)):
    with pool.connection() as conn:
        state = _load_email_state(conn)
    if is_managed_hosting() and not user.get("is_platform_support"):
        return {
            "provider": "gmail_smtp",
            "managed": True,
            "enabled": state["enabled"],
            "configured": state["configured"],
            "has_password": state["has_password"],
        }
    return state


def _require_new_secret(cur_secret: str, new_secret_given: bool, before: tuple, after: tuple, detail: str) -> None:
    """A stored secret stays with the server it was entered for: moving it elsewhere needs it typed again."""
    if cur_secret.strip() and not new_secret_given and before != after:
        raise HTTPException(status_code=400, detail=detail)


def _smtp_destination(cfg: dict) -> tuple[str, int, str]:
    return (
        (cfg.get("smtp_host") or "smtp.gmail.com").strip().lower(),
        int(cfg.get("smtp_port") or 587),
        (cfg.get("smtp_username") or "").strip(),
    )


def _print_mail_destination(cfg: dict) -> tuple[str, str, str, int | None]:
    vendor = (cfg.get("vendor") or "lob").strip().lower()
    url = urlparse(str(cfg.get("api_url") or _PRINT_VENDOR_DEFAULT_URLS.get(vendor, "")).strip())
    scheme = url.scheme.lower()
    return vendor, scheme, (url.hostname or "").lower(), url.port or {"https": 443, "http": 80}.get(scheme)


@router.put("/email")
def update_email_config(
    body: EmailConfigIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying outgoing email configuration")
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, project_id, config FROM core_integrations WHERE provider = 'gmail_smtp'"
        ).fetchone()

    cur_enabled = bool(existing[0]) if existing else False
    cur_pw = decrypt_secret((existing[1] or "") if existing else "")
    cur_sender = (existing[2] or "") if existing else ""
    cur_cfg = dict(existing[3]) if (existing and isinstance(existing[3], dict)) else {}
    cur_destination = _smtp_destination(cur_cfg)

    if body.sender_email is None:
        new_sender = cur_sender
    else:
        from .blog_utils import validate_optional_email
        try:
            new_sender = validate_optional_email(body.sender_email)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    new_pw = cur_pw if (body.app_password is None or not body.app_password.strip()) else body.app_password.replace(" ", "").strip()
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if body.smtp_host is not None:
        raw_host = body.smtp_host.strip() or "smtp.gmail.com"
        try:
            cur_cfg["smtp_host"] = _validate_smtp_host(raw_host, resolve_dns=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if body.smtp_port is not None:
        cur_cfg["smtp_port"] = max(1, min(65535, int(body.smtp_port)))
    if body.smtp_username is not None:
        cur_cfg["smtp_username"] = body.smtp_username.strip()
    _require_new_secret(
        cur_pw, bool((body.app_password or "").strip()), cur_destination, _smtp_destination(cur_cfg),
        "You changed the SMTP server, port, or username. Enter the SMTP password again so the saved one is not sent to a different server.",
    )

    if new_enabled and (not new_sender or not new_pw):
        raise HTTPException(status_code=400, detail="Sender email and SMTP password/app password are required to enable email notifications")

    with pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO core_integrations
                (provider, enabled, api_key, project_id, config, last_status, updated_by, updated_at)
            VALUES ('gmail_smtp', %s, %s, %s, %s, 'Saved', %s, now())
            ON CONFLICT (provider) DO UPDATE SET
                enabled = EXCLUDED.enabled,
                api_key = EXCLUDED.api_key,
                project_id = EXCLUDED.project_id,
                config = EXCLUDED.config,
                last_status = 'Saved',
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            """,
            (new_enabled, encrypt_secret(new_pw), new_sender, Jsonb(cur_cfg), admin["username"]),
        )
        state = _load_email_state(conn)
    record_audit(
        admin["username"],
        "integrations.email_updated",
        "core_integrations",
        "gmail_smtp",
        f"Updated SMTP email integration (enabled={new_enabled})",
    )
    return state


@router.post("/email/test")
def test_email_config(body: EmailTestIn, admin: dict = Depends(require_infra_admin)):
    require_not_demo_mode("Testing outgoing email configuration")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT api_key, project_id, config FROM core_integrations WHERE provider = 'gmail_smtp'"
        ).fetchone()
    if not row or not (row[0] or "").strip() or not (row[1] or "").strip():
        raise HTTPException(status_code=400, detail="Save your Sender Email and SMTP Password first")

    app_pw = decrypt_secret(row[0].strip())
    sender = row[1].strip()
    cfg = row[2] if isinstance(row[2], dict) else {}
    smtp_host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    smtp_port = int(cfg.get("smtp_port") or 587)
    smtp_user = (cfg.get("smtp_username") or "").strip()
    recipients = _parse_and_validate_email_list(body.to_email, field_label="Test recipient email")
    if not recipients:
        raise HTTPException(status_code=400, detail="Enter a test recipient email address")

    try:
        _send_smtp_mail(
            smtp_host,
            smtp_port,
            sender,
            app_pw,
            recipients,
            "DocketHall Test Notification",
            "This is a test email from DocketHall confirming your outgoing SMTP notification settings work.",
            smtp_username=smtp_user,
        )
        msg = f"Test email sent to {', '.join(recipients)}."
        with pool.connection() as conn:
            conn.execute(
                "UPDATE core_integrations SET validated_at = now(), last_status = %s, updated_by = %s, updated_at = now() "
                "WHERE provider = 'gmail_smtp'",
                (msg, admin["username"]),
            )
            state = _load_email_state(conn)
        record_audit(
            admin["username"],
            "integrations.email_tested",
            "core_integrations",
            "gmail_smtp",
            f"SMTP test succeeded (recipients={len(recipients)})",
        )
        return {"ok": True, "message": msg, "config": state}
    except Exception:
        logger.warning("SMTP test email failed", exc_info=True)
        err_msg = "SMTP test failed"
        with pool.connection() as conn:
            conn.execute(
                "UPDATE core_integrations SET last_status = %s, updated_by = %s, updated_at = now() "
                "WHERE provider = 'gmail_smtp'",
                (err_msg, admin["username"]),
            )
        record_audit(
            admin["username"],
            "integrations.email_test_failed",
            "core_integrations",
            "gmail_smtp",
            f"SMTP test failed (recipients={len(recipients)})",
        )
        raise HTTPException(status_code=400, detail="SMTP test failed. Check server logs or SMTP settings.")


@router.delete("/email")
def delete_email_config(
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Removing outgoing email configuration")
    with pool.connection() as conn:
        conn.execute("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")
        state = _load_email_state(conn)
    record_audit(
        admin["username"],
        "integrations.email_deleted",
        "core_integrations",
        "gmail_smtp",
        "Deleted SMTP email integration",
    )
    return state


class PrintMailConfigIn(BaseModel):
    enabled: bool | None = None
    vendor: str | None = Field(None, max_length=64)
    api_url: str | None = Field(None, max_length=2048)
    api_key: str | None = Field(None, max_length=512)
    webhook_secret: str | None = Field(None, max_length=512)
    from_name: str | None = Field(None, max_length=160)
    from_address_line1: str | None = Field(None, max_length=200)
    from_city: str | None = Field(None, max_length=100)
    from_state: str | None = Field(None, max_length=32)
    from_zip: str | None = Field(None, max_length=32)
    address_placement: str | None = Field(None, max_length=64)
    color: bool | None = None


_PRINT_VENDOR_DEFAULT_URLS = {
    "lob": "https://api.lob.com/v1/letters",
    "postgrid": "https://api.postgrid.com/print-mail/v1/letters",
}


def _load_print_mail_state(conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, config, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'print_mail'"
    ).fetchone()
    if not row:
        return {
            "provider": "print_mail",
            "enabled": False,
            "vendor": "lob",
            "api_url": "https://api.lob.com/v1/letters",
            "has_api_key": False,
            "api_key_masked": "",
            "has_webhook_secret": False,
            "webhook_secret_masked": "",
            "from_name": "",
            "from_address_line1": "",
            "from_city": "",
            "from_state": "",
            "from_zip": "",
            "address_placement": "insert_blank_page",
            "color": False,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    cfg = decrypt_config_secrets(row[2] if isinstance(row[2], dict) else {}, ("webhook_secret",))
    plain_key = decrypt_secret(row[1] or "")
    return {
        "provider": "print_mail",
        "enabled": bool(row[0]),
        "vendor": (cfg.get("vendor") or "lob").strip(),
        "api_url": (cfg.get("api_url") or "https://api.lob.com/v1/letters").strip(),
        "has_api_key": bool(plain_key.strip()),
        "api_key_masked": _mask_key(plain_key),
        "has_webhook_secret": bool((cfg.get("webhook_secret") or "").strip()),
        "webhook_secret_masked": _mask_key(cfg.get("webhook_secret") or ""),
        "from_name": (cfg.get("from_name") or "").strip(),
        "from_address_line1": (cfg.get("from_address_line1") or "").strip(),
        "from_city": (cfg.get("from_city") or "").strip(),
        "from_state": (cfg.get("from_state") or "").strip(),
        "from_zip": (cfg.get("from_zip") or "").strip(),
        "address_placement": (cfg.get("address_placement") or "insert_blank_page").strip(),
        "color": bool(cfg.get("color", False)),
        "last_status": row[3] or "",
        "updated_by": row[4] or "",
        "updated_at": row[5].isoformat() if row[5] else None,
    }


@router.get("/print-mail")
def get_print_mail_config(user: dict = Depends(require_admin)):
    with pool.connection() as conn:
        state = _load_print_mail_state(conn)
    if is_managed_hosting() and not user.get("is_platform_support"):
        return {
            "provider": "print_mail",
            "managed": True,
            "enabled": state["enabled"],
            "has_api_key": state["has_api_key"],
        }
    return state


@router.put("/print-mail")
def update_print_mail_config(
    body: PrintMailConfigIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying Print & Mail configuration")
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'print_mail'"
        ).fetchone()
    cur_enabled = bool(existing[0]) if existing else False
    cur_key = decrypt_secret((existing[1] or "") if existing else "")
    cur_cfg = decrypt_config_secrets(existing[2] if (existing and isinstance(existing[2], dict)) else {}, ("webhook_secret",))
    cur_destination = _print_mail_destination(cur_cfg)

    new_key = cur_key if (body.api_key is None or not body.api_key.strip()) else body.api_key.strip()
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if body.vendor is not None:
        v = body.vendor.strip().lower()
        cur_cfg["vendor"] = v if v in ("lob", "postgrid", "custom_webhook") else "lob"
    active_vendor = (cur_cfg.get("vendor") or "lob").strip().lower()
    _VENDOR_ALLOWED_HOSTS = {
        "lob": {"api.lob.com"},
        "postgrid": {"api.postgrid.com"},
    }
    if body.api_url is not None:
        raw_api_url = body.api_url.strip()
        if raw_api_url:
            from .external_search import validate_public_url

            parsed_url = urlparse(raw_api_url)
            allow_http = os.environ.get("ALLOW_INSECURE_HTTP_WEBHOOKS", "").strip().lower() in ("1", "true", "yes")
            if parsed_url.scheme != "https" and not (allow_http and parsed_url.scheme == "http"):
                raise HTTPException(status_code=400, detail="Print & Mail API URL must use https://")
            if active_vendor in _VENDOR_ALLOWED_HOSTS:
                host = (parsed_url.hostname or "").strip().lower()
                if host not in _VENDOR_ALLOWED_HOSTS[active_vendor]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"API URL host must match official {active_vendor} endpoint ({', '.join(sorted(_VENDOR_ALLOWED_HOSTS[active_vendor]))})",
                    )
            try:
                raw_api_url = validate_public_url(raw_api_url, resolve_dns=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        cur_cfg["api_url"] = raw_api_url or _PRINT_VENDOR_DEFAULT_URLS.get(active_vendor, "https://api.lob.com/v1/letters")
    elif active_vendor in _VENDOR_ALLOWED_HOSTS and cur_cfg.get("api_url"):
        parsed_cur = urlparse(str(cur_cfg["api_url"]).strip())
        if (parsed_cur.hostname or "").strip().lower() not in _VENDOR_ALLOWED_HOSTS[active_vendor]:
            cur_cfg["api_url"] = _PRINT_VENDOR_DEFAULT_URLS[active_vendor]
    _require_new_secret(
        cur_key, bool((body.api_key or "").strip()), cur_destination, _print_mail_destination(cur_cfg),
        "You changed the print vendor or the API address. Enter the API key again so the saved one is not sent to a different company.",
    )
    for fld in ("from_name", "from_address_line1", "from_city", "from_state", "from_zip"):
        val = getattr(body, fld)
        if val is not None:
            cur_cfg[fld] = val.strip()
    if body.address_placement is not None:
        ap = body.address_placement.strip()
        cur_cfg["address_placement"] = ap if ap in ("insert_blank_page", "top_first_page") else "insert_blank_page"
    if body.color is not None:
        cur_cfg["color"] = bool(body.color)
    if body.webhook_secret is not None and body.webhook_secret.strip():
        cur_cfg["webhook_secret"] = body.webhook_secret.strip()
    if active_vendor == "custom_webhook" and new_enabled:
        host = (urlparse(str(cur_cfg.get("api_url") or "")).hostname or "").lower()
        if not host or any(host in hosts for hosts in _VENDOR_ALLOWED_HOSTS.values()):
            raise HTTPException(status_code=400, detail="Enter the API endpoint URL of your print-mail webhook")

    if new_enabled:
        if not new_key:
            raise HTTPException(status_code=400, detail="Print & Mail API key is required to enable automated mailing")
        if not (cur_cfg.get("from_address_line1") and cur_cfg.get("from_city") and cur_cfg.get("from_state") and cur_cfg.get("from_zip")):
            raise HTTPException(status_code=400, detail="Return street address, city, state, and ZIP are required")

    with pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO core_integrations
                (provider, enabled, api_key, config, last_status, updated_by, updated_at)
            VALUES ('print_mail', %s, %s, %s, 'Saved', %s, now())
            ON CONFLICT (provider) DO UPDATE SET
                enabled = EXCLUDED.enabled,
                api_key = EXCLUDED.api_key,
                config = EXCLUDED.config,
                last_status = 'Saved',
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            """,
            (new_enabled, encrypt_secret(new_key), Jsonb(encrypt_config_secrets(cur_cfg, ("webhook_secret",))), admin["username"]),
        )
        state = _load_print_mail_state(conn)
    record_audit(
        admin["username"],
        "integrations.print_mail_updated",
        "core_integrations",
        "print_mail",
        f"Updated Print & Mail integration (vendor={active_vendor}, enabled={new_enabled})",
    )
    return state


@router.delete("/print-mail")
def delete_print_mail_config(
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Removing Print & Mail configuration")
    with pool.connection() as conn:
        conn.execute("DELETE FROM core_integrations WHERE provider = 'print_mail'")
        state = _load_print_mail_state(conn)
    record_audit(
        admin["username"],
        "integrations.print_mail_deleted",
        "core_integrations",
        "print_mail",
        "Deleted Print & Mail integration",
    )
    return state


@router.get("/notification-users")
def list_notification_users(
    _: dict = Depends(require_permission("settings.manage", "agendas.manage", "permits.manage", "complaints.manage", "calendar.manage", "notices.manage", "forms.manage", "records.manage", "blog.manage", "citations.manage")),
):
    """Return active staff/admin users for gavel and email notification routing."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, username, role, email, title FROM users "
            "WHERE is_active = TRUE AND role NOT IN ('applicant', 'read_only') ORDER BY username"
        ).fetchall()
    return [
        {"id": r[0], "username": r[1], "role": r[2], "email": r[3] or "", "title": r[4] or ""}
        for r in rows
    ]


def _require_module_pref_access(module_id: str, user: dict) -> None:
    if module_id not in _VALID_NOTIFICATION_MODULES:
        raise HTTPException(status_code=404, detail="Unknown notification module")
    if not (has_permission(user, "settings.manage") or has_permission(user, f"{module_id}.manage")):
        raise HTTPException(status_code=403, detail="Insufficient permissions")


@router.get("/notifications/{module_id}")
def get_module_notifications(
    module_id: str,
    user: dict = Depends(require_permission("settings.manage", "agendas.manage", "permits.manage", "complaints.manage", "calendar.manage", "notices.manage", "forms.manage", "records.manage", "blog.manage", "citations.manage")),
):
    _require_module_pref_access(module_id, user)
    prefix = f"{module_id}_"
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT config FROM core_integrations WHERE provider = 'email_routing'"
        ).fetchone()
    all_rules = row[0] if (row and isinstance(row[0], dict)) else {}
    mod_rules = {
        k: {
            "user_ids": list(v.get("user_ids") or []),
            "extra_emails": v.get("extra_emails") or "",
            "email_enabled": v.get("email_enabled") is not False,
            "gavel_enabled": v.get("gavel_enabled") is not False,
        }
        for k, v in all_rules.items()
        if k.startswith(prefix) and isinstance(v, dict)
    }
    return {"module_id": module_id, "rules": mod_rules}


@router.put("/notifications/{module_id}")
def update_module_notifications(
    module_id: str,
    body: ModuleNotificationsIn,
    user: dict = Depends(require_permission("settings.manage", "agendas.manage", "permits.manage", "complaints.manage", "calendar.manage", "notices.manage", "forms.manage", "records.manage", "blog.manage", "citations.manage")),
):
    require_not_demo_mode("Modifying notification routing")
    _require_module_pref_access(module_id, user)
    prefix = f"{module_id}_"
    _EV_KEY_RE = re.compile(r"^[a-z0-9_]{1,64}$")
    validated_rules: dict[str, dict] = {}
    for ev_key, rule in body.rules.items():
        if not ev_key.startswith(prefix):
            continue
        if not _EV_KEY_RE.match(ev_key):
            raise HTTPException(status_code=400, detail="Invalid notification event key")
        clean_extra = _parse_and_validate_email_list(rule.extra_emails, field_label="Extra notification emails")
        validated_rules[ev_key] = {
            "user_ids": sorted({int(uid) for uid in rule.user_ids})[:_MAX_NOTIFICATION_USER_IDS],
            "extra_emails": ", ".join(clean_extra),
            "email_enabled": bool(rule.email_enabled),
            "gavel_enabled": bool(rule.gavel_enabled),
        }
    all_uids = sorted({uid for r in validated_rules.values() for uid in r["user_ids"]})
    with pool.connection() as conn:
        with conn.transaction():
            saved = load_notification_routing(conn)
            already_saved = {
                uid for k, r in saved.items() if k.startswith(prefix) and isinstance(r, dict)
                for uid in (r.get("user_ids") or [])
            }
            if all_uids:
                valid_rows = conn.execute(
                    "SELECT id FROM users WHERE id = ANY(%s) AND is_active = TRUE AND role NOT IN ('applicant', 'read_only')",
                    (all_uids,),
                ).fetchall()
                valid_uids = {r[0] for r in valid_rows}
                # Someone selected earlier may since have been disabled: drop them quietly.
                if set(all_uids) - valid_uids - already_saved:
                    raise HTTPException(
                        status_code=400,
                        detail="Notification recipients must be active staff or administrator accounts",
                    )
                for r in validated_rules.values():
                    r["user_ids"] = [uid for uid in r["user_ids"] if uid in valid_uids]
            conn.execute(
                "INSERT INTO core_integrations (provider, enabled, config, updated_by, updated_at) "
                "VALUES ('email_routing', TRUE, '{}'::jsonb, %s, now()) "
                "ON CONFLICT (provider) DO NOTHING",
                (user["username"],),
            )
            row = conn.execute(
                "SELECT config FROM core_integrations WHERE provider = 'email_routing' FOR UPDATE"
            ).fetchone()
            all_rules = dict(row[0]) if (row and isinstance(row[0], dict)) else {}
            for k in list(all_rules.keys()):
                if k.startswith(prefix):
                    del all_rules[k]
            all_rules.update(validated_rules)
            conn.execute(
                """
                UPDATE core_integrations
                SET config = %s, updated_by = %s, updated_at = now()
                WHERE provider = 'email_routing'
                """,
                (Jsonb(all_rules), user["username"]),
            )
    record_audit(
        user["username"],
        "integrations.notifications_updated",
        "core_integrations",
        module_id,
        f"Updated notification routing for {module_id}",
    )
    return get_module_notifications(module_id, user)


from .webhooks import router as _webhooks_router  # noqa: E402

router.include_router(_webhooks_router)
