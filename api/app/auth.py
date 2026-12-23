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

"""Users, password hashing and cookie sessions."""
import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, UTC

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .crypto import decrypt_secret, encrypt_secret
from .db import pool, raw_connection

SESSION_COOKIE = "cg_session"
SESSION_TTL = timedelta(hours=int(os.environ.get("SESSION_TTL_HOURS", "8")))
# However often it is extended, a session ends this long after sign-in.
SESSION_MAX_LIFETIME = max(SESSION_TTL, timedelta(hours=int(os.environ.get("SESSION_MAX_HOURS", "24"))))
DEVICE_COOKIE = "cg_device"
DEVICE_COOKIE_TTL = timedelta(days=180)
_env_cookie_secure = os.environ.get("COOKIE_SECURE", "").strip().lower()
if _env_cookie_secure in ("true", "1", "yes"):
    COOKIE_SECURE = True
elif _env_cookie_secure in ("false", "0", "no"):
    COOKIE_SECURE = False
else:
    COOKIE_SECURE = os.environ.get("APP_BASE_URL", "").strip().lower().startswith("https://")
PBKDF2_ITERATIONS = 600_000


def is_demo_mode() -> bool:
    """Return True when the server is running in public demo mode."""
    return os.environ.get("DEMO_MODE", "").strip().lower() in ("1", "true", "yes")


def is_managed_hosting() -> bool:
    """Return True when infrastructure (SMTP, S3, Gemini, Google Cloud) is managed by the host."""
    return os.environ.get("MANAGED_HOSTING", "").strip().lower() in ("1", "true", "yes")


def _read_env_or_file(name: str) -> str:
    file_path = os.environ.get(f"{name}_FILE", "").strip()
    if file_path and os.path.isfile(file_path):
        try:
            with open(file_path, encoding="utf-8") as fh:
                val = fh.read().strip()
                if val:
                    return val
        except OSError:
            pass
    return os.environ.get(name, "").strip()


def _constant_time_equal(a: str, b: str) -> bool:
    """compare_digest() raises on non-ASCII str, so always compare encoded bytes."""
    return hmac.compare_digest(a.encode("utf-8", "surrogatepass"), b.encode("utf-8", "surrogatepass"))


def _platform_support_creds() -> tuple[str, str]:
    user = _read_env_or_file("PLATFORM_SUPPORT_USERNAME")
    pw = _read_env_or_file("PLATFORM_SUPPORT_PASSWORD")
    return user, pw


def _verify_platform_totp(code: str) -> str:
    """Check the support account's second factor: "" when accepted or not configured, else the problem."""
    secret = _read_env_or_file("PLATFORM_SUPPORT_TOTP_SECRET")
    if not secret:
        return ""
    if not (code or "").strip():
        return "TOTP verification code required"
    step = verify_totp_step(secret, code)
    if step is None:
        return "Invalid TOTP verification code"
    # Each code works once, on any tenant.
    with raw_connection() as rconn:
        fresh = rconn.execute(
            "INSERT INTO public.revoked_platform_tokens (token_hash, expires_at) "
            "VALUES (%s, now() + interval '10 minutes') ON CONFLICT (token_hash) DO NOTHING RETURNING token_hash",
            (_token_hash(f"platform-totp:{step}"),),
        ).fetchone()
    return "" if fresh else "Invalid TOTP verification code"


def _check_platform_password(password: str) -> bool:
    _, support_pw = _platform_support_creds()
    # Spend the same time as a normal sign-in, so timing does not reveal the support username.
    verify_password(password, _DUMMY_HASH)
    return bool(support_pw) and _constant_time_equal(password, support_pw)


def _raise_platform_totp(problem: str) -> None:
    required = problem.endswith("required")
    raise HTTPException(status_code=401, detail=problem, headers={"X-TOTP-Required": "true"} if required else None)


def _device_signature(account: str, nonce: str) -> str:
    from .tenancy import get_current_tenant_slug

    slug = (get_current_tenant_slug() or "default").strip().lower()
    msg = f"device:{slug}:{account.strip().lower()}:{nonce}"
    return hmac.new(_platform_signing_key(), msg.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()


def _is_known_device(request: Request, account: str) -> bool:
    """Whether this browser has signed in to `account` before (see LoginAttemptTracker.is_locked)."""
    nonce, _, sig = (request.cookies.get(DEVICE_COOKIE) or "").partition(".")
    return bool(nonce and sig) and _constant_time_equal(sig, _device_signature(account, nonce))


def _remember_device(response: Response, account: str) -> None:
    nonce = secrets.token_hex(16)
    response.set_cookie(
        DEVICE_COOKIE, f"{nonce}.{_device_signature(account, nonce)}",
        max_age=int(DEVICE_COOKIE_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/api",
    )


_PROCESS_FALLBACK_SIGNING_SECRET = secrets.token_hex(32)
_FALLBACK_SIGNING_WARNED = False
_logger = logging.getLogger(__name__)


def _platform_signing_key() -> bytes:
    global _FALLBACK_SIGNING_WARNED
    _, pw = _platform_support_creds()
    secret = _read_env_or_file("SESSION_SECRET") or _read_env_or_file("PLATFORM_ADMIN_TOKEN") or ""
    if is_managed_hosting() and os.environ.get("CIVICDESK_TEST_PG", "").strip() != "1" and len(secret) < 16:
        raise RuntimeError("SESSION_SECRET must be set to at least 16 characters when MANAGED_HOSTING=true")
    if not secret:
        if not _FALLBACK_SIGNING_WARNED:
            _FALLBACK_SIGNING_WARNED = True
            replicas_raw = os.environ.get("API_REPLICAS", "1").strip()
            try:
                replicas = int(replicas_raw)
            except ValueError:
                replicas = 1
            multi_tenant = os.environ.get("MULTI_TENANT", "").strip().lower() in ("1", "true", "yes")
            if replicas > 1 or multi_tenant:
                _logger.warning(
                    "Neither SESSION_SECRET nor PLATFORM_ADMIN_TOKEN is set while API_REPLICAS=%s "
                    "or MULTI_TENANT=%s; using an ephemeral per-process signing key that will break "
                    "across replicas and restarts.",
                    replicas_raw,
                    multi_tenant,
                )
            else:
                _logger.warning(
                    "Neither SESSION_SECRET nor PLATFORM_ADMIN_TOKEN is set; using an ephemeral "
                    "per-process signing key. Set SESSION_SECRET for persistent signed tokens."
                )
        secret = _PROCESS_FALLBACK_SIGNING_SECRET
    return hashlib.sha256(f"dockethall-platform-support:{secret}:{pw}".encode()).digest()


def _issue_platform_token(tenant_slug: str | None = None, auth_time: int | None = None) -> str:
    """Sign a platform-support token. `auth_time` is when the password was last confirmed."""
    import time as _time
    from .tenancy import get_current_tenant_slug
    slug = (tenant_slug or get_current_tenant_slug() or "default").strip().lower()
    now = int(_time.time())
    started = now if auth_time is None else int(auth_time)
    exp = min(now + int(SESSION_TTL.total_seconds()), started + int(SESSION_MAX_LIFETIME.total_seconds()))
    nonce = secrets.token_urlsafe(16)
    payload = f"ps.{slug}.{exp}.{started}.{nonce}"
    sig = hmac.new(_platform_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def _platform_token_auth_time(token: str) -> int:
    """When the password behind this (already verified) platform token was last confirmed."""
    return int(token.split(".")[3])


def _revoke_platform_token(token: str) -> None:
    with raw_connection() as rconn:
        rconn.execute(
            "INSERT INTO public.revoked_platform_tokens (token_hash, expires_at) "
            "VALUES (%s, now() + %s) ON CONFLICT (token_hash) DO NOTHING",
            (_token_hash(token), SESSION_TTL),
        )


def _verify_platform_token(token: str, expected_tenant_slug: str | None = None) -> bool:
    import time as _time
    from .tenancy import get_current_tenant_slug
    user, pw = _platform_support_creds()
    if not user or not pw:
        return False
    parts = token.split(".")
    if len(parts) != 6 or parts[0] != "ps":
        return False
    current_slug = (expected_tenant_slug or get_current_tenant_slug() or "default").strip().lower()
    if not _constant_time_equal(parts[1], current_slug):
        return False
    try:
        exp = int(parts[2])
        int(parts[3])
    except ValueError:
        return False
    if exp <= int(_time.time()):
        return False
    payload = ".".join(parts[:5])
    expected = hmac.new(_platform_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not _constant_time_equal(parts[5], expected):
        return False
    try:
        with raw_connection() as conn:
            revoked = conn.execute(
                "SELECT 1 FROM public.revoked_platform_tokens WHERE token_hash = %s",
                (_token_hash(token),),
            ).fetchone()
            if revoked:
                return False
    except Exception:
        return False
    return True


def require_not_demo_mode(action: str = "This action") -> None:
    """Raise 403 when DEMO_MODE is active for destructive or external actions."""
    if is_demo_mode():
        raise HTTPException(status_code=403, detail=f"{action} is disabled in the public demo.")

ROLE_PRESET_PERMISSIONS: dict[str, list[str]] = {
    "admin": ["*"],
    "admin_staff": [
        "agendas.manage", "permits.manage", "permits.submit", "codification.manage",
        "records.manage", "records.view",
        "complaints.manage", "complaints.submit", "complaints.log",
        "calendar.manage", "notices.manage", "directory.manage",
        "pages.manage", "forms.manage", "blog.manage", "gallery.manage", "licensing.manage",
        "utilities.manage", "citations.manage",
        "settings.manage",
    ],
    "council_member": ["agendas.submit", "agendas.view", "complaints.submit", "complaints.log"],
    "non_admin_staff": ["agendas.view", "complaints.submit", "complaints.log"],
    "applicant": ["permits.submit", "complaints.submit", "complaints.log"],
    "read_only": ["complaints.log"],
}


def effective_permissions(role: str, explicit: list[str] | None = None) -> list[str]:
    """Return sorted unique permissions combining role presets and explicit user grants."""
    perms = set(ROLE_PRESET_PERMISSIONS.get(role, []))
    if explicit:
        perms.update(str(p).strip() for p in explicit if str(p).strip())
    if "agendas.submit" in perms:
        perms.add("agendas.view")  # whoever proposes for a meeting can read it
    return sorted(perms)


def has_permission(user: dict, perm: str) -> bool:
    perms = user.get("permissions") or []
    return "*" in perms or perm in perms

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id             BIGSERIAL PRIMARY KEY,
    username       TEXT NOT NULL UNIQUE,
    email          TEXT NOT NULL DEFAULT '',
    first_name     TEXT NOT NULL DEFAULT '',
    last_name      TEXT NOT NULL DEFAULT '',
    title          TEXT NOT NULL DEFAULT '',
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'read_only',
    permissions         JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    is_default_password BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at       TIMESTAMPTZ
);
ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'read_only';
ALTER TABLE users ADD COLUMN IF NOT EXISTS permissions JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_default_password BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS sso_subject TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_secret TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_enabled BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_last_step BIGINT NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX IF NOT EXISTS users_lower_email_uniq ON users (LOWER(email)) WHERE email <> '';
CREATE UNIQUE INDEX IF NOT EXISTS users_lower_username_uniq ON users (LOWER(username));
CREATE TABLE IF NOT EXISTS sessions (
    token_hash         TEXT PRIMARY KEY,          -- sha256 of the cookie value; raw token never stored
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at         TIMESTAMPTZ NOT NULL,
    reauthenticated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS reauthenticated_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE INDEX IF NOT EXISTS sessions_user_id_idx ON sessions(user_id);
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    token_hash  TEXT PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email       TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ
);
ALTER TABLE password_reset_tokens ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS password_reset_tokens_uid_idx ON password_reset_tokens(user_id);
CREATE TABLE IF NOT EXISTS email_verification_tokens (
    token_hash  TEXT PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email       TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS email_verification_tokens_uid_idx ON email_verification_tokens(user_id);
CREATE TABLE IF NOT EXISTS oidc_states (
    state       TEXT PRIMARY KEY,
    nonce       TEXT NOT NULL,
    verifier    TEXT NOT NULL,
    next_url    TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

PLATFORM_REVOCATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS public.revoked_platform_tokens (
    token_hash  TEXT PRIMARY KEY,
    expires_at  TIMESTAMPTZ NOT NULL
);
"""


# ------------------------------------------------------------------ passwords
_PRIVILEGED_ROLES = {"admin", "admin_staff", "non_admin_staff", "council_member"}
_COMMON_BREACHED_PASSWORDS = {
    "password",
    "password123",
    "12345678",
    "123456789",
    "123456789012",
    "admin123",
    "admin1234",
    "qwerty123",
    "welcome123",
    "changeme",
    "changeme123",
    "dockethall",
    "letmein123",
}


def validate_password_strength(password: str, username: str = "", *, role: str = "applicant") -> None:
    min_len = 12 if role in _PRIVILEGED_ROLES else 8
    if len(password) < min_len:
        raise HTTPException(status_code=400, detail=f"Password must be at least {min_len} characters")
    if username and password.strip().lower() == username.strip().lower():
        raise HTTPException(status_code=400, detail="Password must not match username")
    if password.strip().lower() in _COMMON_BREACHED_PASSWORDS:
        raise HTTPException(status_code=400, detail="Password is too common; choose a stronger password")


def hash_password(password: str) -> str:
    if len(password) > 1024:
        raise HTTPException(status_code=400, detail="Password exceeds maximum length of 1024 characters")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    def b64(b):
        return base64.b64encode(b).decode()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${b64(salt)}${b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    if not password or len(password) > 1024:
        return False
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt_b64), int(iters)
        )
        return hmac.compare_digest(dk, base64.b64decode(hash_b64))
    except Exception:
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(8))  # equalises timing for unknown users


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------ bootstrap
def bootstrap() -> None:
    """Create auth tables and seed the default admin user if it doesn't exist."""
    with pool.connection() as conn:
        from .locks import AdvisoryLock
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUTH_SCHEMA,))  # safe with >1 replica
        conn.execute(SCHEMA)
        existing_admin = conn.execute(
            "SELECT role, password_hash FROM users WHERE username = 'admin'"
        ).fetchone()
        if not existing_admin:
            initial_pw = _read_env_or_file("ADMIN_INITIAL_PASSWORD")
            if not initial_pw:
                if is_managed_hosting() and not is_demo_mode() and os.environ.get("CIVICDESK_TEST_PG", "").strip() != "1":
                    initial_pw = secrets.token_urlsafe(24)
                    import logging
                    logging.getLogger(__name__).warning(
                        "ADMIN_INITIAL_PASSWORD unset in managed hosting; generated random non-default admin password."
                    )
                elif (
                    is_demo_mode()
                    or os.environ.get("CIVICDESK_TEST_PG", "").strip() == "1"
                    or os.environ.get("ALLOW_DEFAULT_ADMIN_PASSWORD", "").strip().lower() in ("1", "true", "yes")
                ):
                    initial_pw = "admin"
                else:
                    raise RuntimeError(
                        "ADMIN_INITIAL_PASSWORD or ADMIN_INITIAL_PASSWORD_FILE must be configured before first startup "
                        "(or set ALLOW_DEFAULT_ADMIN_PASSWORD=true for local development)"
                    )
            conn.execute(
                "INSERT INTO users (username, password_hash, role, is_default_password, email_verified) "
                "VALUES (%s, %s, 'admin', %s, TRUE)",
                ("admin", hash_password(initial_pw), initial_pw == "admin"),
            )
            if initial_pw == "admin":
                import logging
                logging.getLogger(__name__).warning(
                    "Default 'admin' password seeded; set ADMIN_INITIAL_PASSWORD or change it immediately."
                )
        else:
            is_def = verify_password("admin", existing_admin[1])
            conn.execute(
                "UPDATE users SET is_default_password = %s WHERE username = 'admin'",
                (is_def,),
            )
        conn.execute("UPDATE users SET role = 'admin_staff' WHERE role = 'staff_member'")
        conn.execute("DELETE FROM sessions WHERE expires_at < now()")
    with raw_connection() as rconn:
        from .locks import AdvisoryLock
        rconn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUTH_BOOTSTRAP,))
        rconn.execute(PLATFORM_REVOCATION_SCHEMA)
        rconn.execute("DELETE FROM public.revoked_platform_tokens WHERE expires_at < now()")


# ------------------------------------------------------------------ routes
router = APIRouter(prefix="/api")


def _totp_code(secret_b32: str, counter: int) -> str:
    import struct

    padded = secret_b32.strip().upper()
    padded += "=" * ((8 - len(padded) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code_int % 1_000_000:06d}"


def verify_totp_step(secret_b32: str, code: str, *, min_step: int = 0, window: int = 1) -> int | None:
    secret_b32 = decrypt_secret(secret_b32)
    clean = (code or "").strip().replace(" ", "")
    if not secret_b32 or len(clean) != 6 or not clean.isdigit():
        return None
    step = int(datetime.now(UTC).timestamp()) // 30
    for delta in range(-window, window + 1):
        cand_step = step + delta
        if cand_step > min_step and hmac.compare_digest(_totp_code(secret_b32, cand_step), clean):
            return cand_step
    return None


def verify_totp_code(secret_b32: str, code: str, *, window: int = 1) -> bool:
    return verify_totp_step(secret_b32, code, window=window) is not None


def build_otpauth_uri(secret_b32: str, username: str, issuer: str = "DocketHall") -> str:
    from urllib.parse import quote

    label = quote(f"{issuer}:{username}", safe=":")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30"


def _qr_svg(text: str) -> str:
    """Render `text` as an SVG QR code, or "" when it cannot be drawn (the key can still be typed)."""
    try:
        from reportlab.graphics import renderSVG
        from reportlab.graphics.barcode import qr
        from reportlab.graphics.shapes import Drawing

        widget = qr.QrCodeWidget(text)
        x0, y0, x1, y1 = widget.getBounds()
        size = 180.0
        drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
        drawing.add(widget)
        svg = renderSVG.drawToString(drawing)
        return svg.decode("utf-8") if isinstance(svg, bytes) else svg
    except Exception:
        _logger.warning("Could not render the authenticator QR code", exc_info=True)
        return ""


class LoginIn(BaseModel):
    username: str = Field(..., max_length=254)
    password: str = Field(..., max_length=1024)
    totp_code: str = Field(default="", max_length=16)


class TotpVerifyIn(BaseModel):
    code: str = Field(..., max_length=16)
    password: str = Field(..., max_length=1024)


class RegisterIn(BaseModel):
    email: str = Field(default="", max_length=254)
    username: str = Field(default="", max_length=254)
    password: str = Field(..., max_length=1024)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(..., max_length=1024)
    new_password: str = Field(..., max_length=1024)


def current_user(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    if token.startswith("ps.") and _verify_platform_token(token):
        support_user, _ = _platform_support_creds()
        try:
            exp_iso = datetime.fromtimestamp(int(token.split(".")[2]), tz=UTC).isoformat()
        except Exception:
            exp_iso = None
        return {
            "id": 0,
            "username": support_user,
            "role": "admin",
            "email": support_user if "@" in support_user else "",
            "first_name": "",
            "last_name": "",
            "is_default_password": False,
            "is_platform_support": True,
            "permissions": ["*"],
            "session_expires_at": exp_iso,
        }
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT u.id, u.username, u.role, u.permissions, u.email, u.is_default_password, u.email_verified, s.expires_at, "
            "COALESCE(u.first_name, ''), COALESCE(u.last_name, '') "
            "FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.expires_at > now() AND u.is_active",
            (_token_hash(token),),
        ).fetchone()
    if not row:
        return None
    explicit = list(row[3]) if row[3] else []
    exp_at = row[7]
    return {
        "id": row[0],
        "username": row[1],
        "role": row[2],
        "email": row[4] or "",
        "first_name": row[8] or "",
        "last_name": row[9] or "",
        "is_default_password": bool(row[5]),
        "email_verified": bool(row[6]),
        "is_platform_support": False,
        "permissions": effective_permissions(row[2], explicit),
        "session_expires_at": exp_at.isoformat() if hasattr(exp_at, "isoformat") else None,
    }


def require_authenticated(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_admin(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def can_manage_infra(user: dict | None) -> bool:
    """Whether this user passes require_infra_admin(). The UI hides controls the API would refuse."""
    if not user or user.get("role") != "admin":
        return False
    if user.get("is_platform_support"):
        return True
    from .tenancy import get_current_tenant_slug, is_multi_tenant
    return not is_managed_hosting() and not (
        is_multi_tenant() and (get_current_tenant_slug() or "default") != "default"
    )


def require_infra_admin(request: Request) -> dict:
    """Allow local admins in self-hosted mode; require platform support when MANAGED_HOSTING=true or non-default tenant."""
    user = require_admin(request)
    if is_managed_hosting() and not user.get("is_platform_support"):
        raise HTTPException(status_code=403, detail="This setting is managed by your hosting provider.")
    from .tenancy import get_current_tenant_slug, is_multi_tenant
    if is_multi_tenant() and (get_current_tenant_slug() or "default") != "default" and not user.get("is_platform_support"):
        raise HTTPException(status_code=403, detail="This setting is managed by the platform administrator.")
    return user


REAUTH_TTL_SECONDS = 600


def db_user_id(user: dict | None) -> int | None:
    """Return the persisted users.id FK value, or None for anonymous/ephemeral support (id=0)."""
    if not user:
        return None
    uid = user.get("id")
    return uid if isinstance(uid, int) and uid > 0 else None


def _verify_recent_reauth_for_user(
    request: Request,
    user: dict,
    max_age_seconds: int = REAUTH_TTL_SECONDS,
    conn=None,
) -> dict:
    """Verify that the given authenticated session was recently password/TOTP-confirmed."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if token.startswith("ps."):
        # The confirmation time is signed into the token, so extending the session does not refresh it.
        if not _verify_platform_token(token):
            raise HTTPException(status_code=401, detail="Not authenticated")
        try:
            if int(datetime.now(UTC).timestamp()) - _platform_token_auth_time(token) > max_age_seconds:
                raise HTTPException(
                    status_code=403,
                    detail="Recent password confirmation required. Please re-authenticate and retry.",
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=403, detail="Recent password confirmation required.") from exc
        return user
    if conn is not None:
        row = conn.execute(
            "SELECT reauthenticated_at FROM sessions WHERE token_hash = %s AND expires_at > now()",
            (_token_hash(token),),
        ).fetchone()
    else:
        with pool.connection() as own_conn:
            row = own_conn.execute(
                "SELECT reauthenticated_at FROM sessions WHERE token_hash = %s AND expires_at > now()",
                (_token_hash(token),),
            ).fetchone()
    if not row or not row[0]:
        raise HTTPException(
            status_code=403,
            detail="Recent password confirmation required. Please re-authenticate and retry.",
        )
    age = (datetime.now(UTC) - row[0]).total_seconds()
    if age > max_age_seconds:
        raise HTTPException(
            status_code=403,
            detail="Recent password confirmation required. Please re-authenticate and retry.",
        )
    return user


def require_recent_reauth(request: Request, max_age_seconds: int = REAUTH_TTL_SECONDS) -> dict:
    """Require that the current infra-admin session was recently password-confirmed."""
    user = require_infra_admin(request)
    return _verify_recent_reauth_for_user(request, user, max_age_seconds=max_age_seconds)


def require_admin_recent_reauth(request: Request, max_age_seconds: int = REAUTH_TTL_SECONDS) -> dict:
    """Require that the current admin session was recently password-confirmed."""
    user = require_admin(request)
    return _verify_recent_reauth_for_user(request, user, max_age_seconds=max_age_seconds)


def require_permission(*perms: str):
    """FastAPI dependency requiring at least one of the specified permissions."""
    def _dep(request: Request) -> dict:
        user = current_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        if not any(has_permission(user, p) for p in perms):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return _dep


def is_reserved_platform_username(username: str) -> bool:
    """Return True when username matches the configured platform-support account."""
    support_user, _ = _platform_support_creds()
    return bool(support_user and username.strip().lower() == support_user.lower())


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):  # noqa: C901, PLR0912, PLR0915
    from .rate_limit import get_client_ip, is_rate_limiting_enabled, login_tracker

    client_ip = get_client_ip(request)
    rl_on = is_rate_limiting_enabled()
    # Count failures against the account, whether it was named by username or by email.
    account = body.username.strip()
    if not is_reserved_platform_username(account):
        with pool.connection() as conn:
            named = conn.execute(
                "SELECT username FROM users WHERE is_active "
                "AND (LOWER(username) = LOWER(%s) OR (email <> '' AND LOWER(email) = LOWER(%s))) "
                "ORDER BY CASE WHEN LOWER(username) = LOWER(%s) THEN 0 ELSE 1 END LIMIT 1",
                (account, account, account),
            ).fetchone()
        if named:
            account = named[0]
    if rl_on:
        locked_for = login_tracker.is_locked(account, client_ip, known_device=_is_known_device(request, account))
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed login attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )

    with pool.connection() as conn, conn.transaction():
        support_user, support_pw = _platform_support_creds()
        if (
            support_user
            and support_pw
            and _constant_time_equal(body.username.strip().lower(), support_user.lower())
        ):
            if _check_platform_password(body.password):
                totp_problem = _verify_platform_totp(body.totp_code)
                if totp_problem:
                    if rl_on:
                        login_tracker.record_failure(account, client_ip)
                    _raise_platform_totp(totp_problem)
                if rl_on:
                    login_tracker.clear(account, client_ip)
                ps_token = _issue_platform_token()
                from .audit import record_audit
                record_audit(support_user, "auth.login", "user", "platform_support", "Platform support logged in", conn=conn)
                response.set_cookie(
                    SESSION_COOKIE, ps_token,
                    max_age=int(SESSION_TTL.total_seconds()),
                    httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
                )
                _remember_device(response, support_user)
                return {"username": support_user, "is_platform_support": True}
            if rl_on:
                login_tracker.record_failure(account, client_ip)
            raise HTTPException(status_code=401, detail="Invalid username or password")

        ident = body.username.strip()
        row = conn.execute(
            "SELECT id, username, password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) "
            "FROM users WHERE is_active "
            "  AND (LOWER(username) = LOWER(%s) OR (email <> '' AND LOWER(email) = LOWER(%s))) "
            "ORDER BY CASE WHEN LOWER(username) = LOWER(%s) THEN 0 ELSE 1 END "
            "LIMIT 1 FOR UPDATE",
            (ident, ident, ident),
        ).fetchone()
        ok = verify_password(body.password, row[2] if row else _DUMMY_HASH)
        if not (row and ok):
            if rl_on:
                login_tracker.record_failure(account, client_ip)
            raise HTTPException(status_code=401, detail="Invalid username or password")

        matched_step: int | None = None
        if row[3] and row[4]:
            if not (body.totp_code or "").strip():
                if rl_on:
                    login_tracker.record_failure(account, client_ip)
                raise HTTPException(
                    status_code=401,
                    detail="TOTP verification code required",
                    headers={"X-TOTP-Required": "true"},
                )
            matched_step = verify_totp_step(row[4], body.totp_code, min_step=int(row[5] or 0))
            if matched_step is None:
                if rl_on:
                    login_tracker.record_failure(account, client_ip)
                raise HTTPException(status_code=401, detail="Invalid TOTP verification code")

        if rl_on:
            login_tracker.clear(account, client_ip)
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) "
            "VALUES (%s, %s, now() + %s)",
            (_token_hash(token), row[0], SESSION_TTL),
        )
        if matched_step is not None:
            conn.execute(
                "UPDATE users SET last_login_at = now(), totp_last_step = %s WHERE id = %s",
                (matched_step, row[0]),
            )
        else:
            conn.execute("UPDATE users SET last_login_at = now() WHERE id = %s", (row[0],))
        canonical_username = row[1]
        from .audit import record_audit
        record_audit(canonical_username, "auth.login", "user", str(row[0]), "User logged in", conn=conn)

    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    _remember_device(response, canonical_username)
    return {"username": canonical_username}


class DemoLoginIn(BaseModel):
    role: str = Field(default="clerk", max_length=32)


_DEMO_ACCOUNTS: dict[str, tuple[str, str, str, list[str]]] = {
    "admin": ("demo_admin", "admin", "admin@millbrook.example", []),
    "clerk": ("demo_clerk", "admin_staff", "clerk@millbrook.example", []),
    "inspector": (
        "demo_inspector",
        "read_only",
        "inspector@millbrook.example",
        ["permits.manage", "complaints.manage", "complaints.log", "licensing.manage"],
    ),
    "council": (
        "demo_council",
        "council_member",
        "council@millbrook.example",
        ["agendas.submit", "complaints.submit", "complaints.log"],
    ),
    "resident": ("demo_resident", "applicant", "resident@millbrook.example", []),
}


@router.post("/demo-login")
def demo_login(body: DemoLoginIn, response: Response):
    """One-click role login enabled only when DEMO_MODE=true."""
    if not is_demo_mode():
        raise HTTPException(status_code=404, detail="Not found")
    key = (body.role or "clerk").strip().lower()
    if key not in _DEMO_ACCOUNTS:
        raise HTTPException(status_code=400, detail="Invalid demo role")
    uname, db_role, email, explicit_perms = _DEMO_ACCOUNTS[key]
    token = secrets.token_urlsafe(32)
    from psycopg.types.json import Jsonb
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = %s", (uname,)).fetchone()
        if row:
            uid = row[0]
            conn.execute(
                "UPDATE users SET is_active = TRUE, role = %s, permissions = %s, last_login_at = now() WHERE id = %s",
                (db_role, Jsonb(explicit_perms), uid),
            )
        else:
            pw_hash = hash_password(secrets.token_urlsafe(24))
            uid = conn.execute(
                "INSERT INTO users (username, password_hash, role, permissions, email, is_active, is_default_password, last_login_at) "
                "VALUES (%s, %s, %s, %s, %s, TRUE, FALSE, now()) RETURNING id",
                (uname, pw_hash, db_role, Jsonb(explicit_perms), email),
            ).fetchone()[0]
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + %s)",
            (_token_hash(token), uid, SESSION_TTL),
        )
        from .audit import record_audit
        record_audit(uname, "auth.login", "user", str(uid), f"Demo login ({key})", conn=conn)
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"username": uname, "role": db_role}


# FastAPI injects only a plain `Request` annotation, so the None default is ignored by mypy.
@router.post("/register", status_code=201)
def register(body: RegisterIn, response: Response, request: Request = None):  # noqa: C901, PLR0912, PLR0915  # type: ignore[assignment]
    """Self-service registration for citizen/contractor permit applicants."""
    require_not_demo_mode("Self-service registration")
    from psycopg.errors import UniqueViolation

    from .blog_utils import validate_optional_email
    from .integrations import get_app_base_url, send_direct_email

    raw_email = (body.email or "").strip()
    raw_username = (body.username or "").strip()
    if raw_email:
        try:
            clean_email = validate_optional_email(raw_email)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid email address format") from exc
        if raw_username:
            if not re.match(r"^[a-zA-Z0-9._-]{2,64}$", raw_username) and raw_username.lower() != clean_email.lower():
                raise HTTPException(
                    status_code=400,
                    detail="Username must be 2-64 characters (letters, digits, ., _, -).",
                )
            username = raw_username
        else:
            username = clean_email
    elif raw_username:
        if "@" in raw_username:
            try:
                clean_email = validate_optional_email(raw_username)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid email address format") from exc
            username = clean_email
        else:
            if not re.match(r"^[a-zA-Z0-9._-]{2,64}$", raw_username):
                raise HTTPException(
                    status_code=400,
                    detail="Username must be 2-64 characters (letters, digits, ., _, -).",
                )
            username = raw_username
            clean_email = ""
    else:
        raise HTTPException(status_code=400, detail="Email address is required")

    validate_password_strength(body.password, username, role="applicant")
    support_user, _ = _platform_support_creds()
    if support_user and username.lower() == support_user.lower():
        raise HTTPException(status_code=409, detail="Username is reserved")

    base_url = get_app_base_url(request, require_configured=True) if clean_email else ""
    pending_verify_email: tuple[list[str], str, str] | None = None

    def _reject_taken(detail: str) -> None:
        """Answer "already registered" only a few times per client, so it cannot be used to test a list."""
        from .rate_limit import get_client_ip, is_rate_limiting_enabled, rate_limiter
        from .tenancy import get_current_tenant_slug

        if request is not None and is_rate_limiting_enabled():
            rule = f"{(get_current_tenant_slug() or 'default').lower()}:register_conflict"
            allowed, _, retry_after = rate_limiter.check(rule, get_client_ip(request), 5, 3600)
            if not allowed:
                raise HTTPException(
                    status_code=429,
                    detail="Too many registration attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
        raise HTTPException(status_code=409, detail=detail)

    try:
        with pool.connection() as conn, conn.transaction():
            dup_user = conn.execute(
                "SELECT 1 FROM users WHERE LOWER(username) = LOWER(%s) LIMIT 1",
                (username,),
            ).fetchone()
            if dup_user:
                _reject_taken("Username is already taken")
            if clean_email:
                dup = conn.execute(
                    "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> ''",
                    (clean_email,),
                ).fetchone()
                if dup:
                    _reject_taken("Email address is already registered")
            row = conn.execute(
                "INSERT INTO users (username, email, password_hash, role, email_verified) "
                "VALUES (%s, %s, %s, 'applicant', FALSE) RETURNING id",
                (username, clean_email, hash_password(body.password)),
            ).fetchone()
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) "
                "VALUES (%s, %s, now() + %s)",
                (_token_hash(token), row[0], SESSION_TTL),
            )
            if clean_email and base_url:
                pending_verify_email = issue_email_verification_token(conn, row[0], username, clean_email, base_url)
            from .audit import record_audit

            record_audit(username, "auth.register", "user", str(row[0]), "Self-registered applicant account", conn=conn)
            if pending_verify_email:
                send_direct_email(*pending_verify_email, conn=conn)
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username is already taken") from exc


    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"username": username, "role": "applicant"}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        if token.startswith("ps."):
            _revoke_platform_token(token)
        else:
            with pool.connection() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_token_hash(token),))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


class ReauthIn(BaseModel):
    password: str = Field(..., max_length=1024)
    totp_code: str = Field("", max_length=16)


@router.post("/reauth")
def reauthenticate_session(body: ReauthIn, request: Request, response: Response, user: dict = Depends(require_authenticated)):  # noqa: C901, PLR0912, PLR0915
    """Confirm the current user's password to refresh recent-reauth timestamp on the session."""
    from .rate_limit import get_client_ip, is_rate_limiting_enabled, login_tracker

    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    client_ip = get_client_ip(request)
    rl_on = is_rate_limiting_enabled()
    if rl_on:
        locked_for = login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    if user.get("is_platform_support"):
        support_user, support_pw = _platform_support_creds()
        if not (support_user and support_pw and _check_platform_password(body.password)):
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        totp_problem = _verify_platform_totp(body.totp_code)
        if totp_problem:
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            _raise_platform_totp(totp_problem)
        if rl_on:
            login_tracker.clear(user["username"], client_ip)
        _revoke_platform_token(token)
        new_ps = _issue_platform_token()
        response.set_cookie(
            SESSION_COOKIE, new_ps,
            max_age=int(SESSION_TTL.total_seconds()),
            httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
        )
        from .audit import record_audit
        record_audit(user["username"], "auth.reauth", "sessions", "platform_support", "Confirmed password for sensitive operation")
        return {"reauthenticated": True, "expires_in_seconds": REAUTH_TTL_SECONDS}
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) FROM users WHERE id = %s AND is_active FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(body.password, row[0]):
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        matched_step: int | None = None
        if row[1] and row[2]:
            if not (body.totp_code or "").strip():
                if rl_on:
                    login_tracker.record_failure(user["username"], client_ip)
                raise HTTPException(
                    status_code=401,
                    detail="TOTP verification code required",
                    headers={"X-TOTP-Required": "true"},
                )
            matched_step = verify_totp_step(row[2], body.totp_code, min_step=int(row[3] or 0))
            if matched_step is None:
                if rl_on:
                    login_tracker.record_failure(user["username"], client_ip)
                raise HTTPException(status_code=401, detail="Invalid TOTP verification code")
        if rl_on:
            login_tracker.clear(user["username"], client_ip)
        if matched_step is not None:
            conn.execute(
                "UPDATE users SET totp_last_step = %s WHERE id = %s",
                (matched_step, user["id"]),
            )
        conn.execute(
            "UPDATE sessions SET reauthenticated_at = now() WHERE token_hash = %s",
            (_token_hash(token),),
        )
    from .audit import record_audit
    record_audit(user["username"], "auth.reauth", "sessions", str(user["id"]), "Confirmed password for sensitive operation")
    return {"reauthenticated": True, "expires_in_seconds": REAUTH_TTL_SECONDS}


@router.post("/auth/totp/setup")
def setup_totp(user: dict = Depends(require_admin)):
    """Generate a new TOTP secret for an admin/infra_admin account (pending verification)."""
    require_not_demo_mode("Configuring TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")
    secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT COALESCE(totp_enabled, FALSE) FROM users WHERE id = %s FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if row and row[0]:
            raise HTTPException(
                status_code=409,
                detail="TOTP 2FA is already enabled. Disable it first before reconfiguring.",
            )
        conn.execute(
            "UPDATE users SET totp_secret = %s, totp_enabled = FALSE WHERE id = %s",
            (encrypt_secret(secret), user["id"]),
        )
        from .audit import record_audit
        record_audit(user["username"], "auth.totp_setup", "users", str(user["id"]), "Initiated TOTP 2FA setup", conn=conn)
    uri = build_otpauth_uri(secret, user["username"])
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": _qr_svg(uri)}


@router.post("/auth/totp/enable")
def enable_totp(body: TotpVerifyIn, request: Request, user: dict = Depends(require_admin)):  # noqa: C901
    """Verify password + initial TOTP code and enable 2FA on the admin account."""
    require_not_demo_mode("Enabling TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")
    from .rate_limit import get_client_ip, is_rate_limiting_enabled, login_tracker

    client_ip = get_client_ip(request)
    rl_on = is_rate_limiting_enabled()
    if rl_on:
        locked_for = login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash, totp_secret FROM users WHERE id = %s FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(body.password, row[0]):
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        if not row[1]:
            raise HTTPException(status_code=400, detail="Run TOTP setup before enabling 2FA")
        matched_step = verify_totp_step(row[1], body.code)
        if matched_step is None:
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=400, detail="Invalid TOTP verification code")
        if rl_on:
            login_tracker.clear(user["username"], client_ip)
        conn.execute(
            "UPDATE users SET totp_enabled = TRUE, totp_last_step = %s WHERE id = %s",
            (matched_step, user["id"]),
        )
        cur_tok = request.cookies.get(SESSION_COOKIE) or ""
        if cur_tok:
            conn.execute(
                "DELETE FROM sessions WHERE user_id = %s AND token_hash <> %s",
                (user["id"], _token_hash(cur_tok)),
            )
        from .audit import record_audit
        record_audit(user["username"], "auth.totp_enabled", "users", str(user["id"]), "Enabled TOTP 2FA", conn=conn)
    return {"totp_enabled": True}


@router.post("/auth/totp/disable")
def disable_totp(body: TotpVerifyIn, request: Request, user: dict = Depends(require_admin)):
    """Verify password + TOTP code and disable 2FA on the admin account."""
    require_not_demo_mode("Disabling TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")
    from .rate_limit import get_client_ip, is_rate_limiting_enabled, login_tracker

    client_ip = get_client_ip(request)
    rl_on = is_rate_limiting_enabled()
    if rl_on:
        locked_for = login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) FROM users WHERE id = %s FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(body.password, row[0]):
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        if row[1] and row[2]:
            matched_step = verify_totp_step(row[2], body.code, min_step=int(row[3] or 0))
            if matched_step is None:
                if rl_on:
                    login_tracker.record_failure(user["username"], client_ip)
                raise HTTPException(status_code=400, detail="Invalid TOTP verification code")
        if rl_on:
            login_tracker.clear(user["username"], client_ip)
        conn.execute(
            "UPDATE users SET totp_enabled = FALSE, totp_secret = '', totp_last_step = 0 WHERE id = %s",
            (user["id"],),
        )
        from .audit import record_audit
        record_audit(user["username"], "auth.totp_disabled", "users", str(user["id"]), "Disabled TOTP 2FA", conn=conn)
    return {"totp_enabled": False}


@router.get("/me")
def me(request: Request):
    """Also used by nginx auth_request to guard internal pages (2xx = allowed)."""
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {**user, "managed_hosting": is_managed_hosting(), "can_manage_infra": can_manage_infra(user)}


@router.post("/session/extend")
def extend_session(request: Request, response: Response, user: dict = Depends(require_authenticated)):
    """Extend the authenticated user's session TTL (WCAG 2.2.1 Timing Adjustable)."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user.get("is_platform_support"):
        # The confirmation time also bounds the session: confirming the password again starts a new one.
        new_ps = _issue_platform_token(auth_time=_platform_token_auth_time(token))
        _revoke_platform_token(token)
        response.set_cookie(
            SESSION_COOKIE, new_ps,
            max_age=int(SESSION_TTL.total_seconds()),
            httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
        )
        exp_iso = datetime.fromtimestamp(int(new_ps.split(".")[2]), tz=UTC).isoformat()
        return {"ok": True, "session_expires_at": exp_iso}
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE sessions SET expires_at = GREATEST(expires_at, LEAST(now() + %s, created_at + %s)) "
            "WHERE token_hash = %s AND expires_at > now() RETURNING expires_at",
            (SESSION_TTL, SESSION_MAX_LIFETIME, _token_hash(token)),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Session expired")
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"ok": True, "session_expires_at": row[0].isoformat()}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, response: Response):
    """Allow any logged-in user to change only their own password."""
    require_not_demo_mode("Changing passwords")
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    from .rate_limit import get_client_ip, is_rate_limiting_enabled, login_tracker

    client_ip = get_client_ip(request)
    rl_on = is_rate_limiting_enabled()
    if rl_on:
        locked_for = login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed password attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    validate_password_strength(body.new_password, user["username"], role=user.get("role", "applicant"))
    if body.new_password == body.current_password:
        raise HTTPException(
            status_code=400, detail="New password must differ from current password"
        )

    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = %s AND is_active",
            (user["id"],),
        ).fetchone()
        if not (row and verify_password(body.current_password, row[0])):
            if rl_on:
                login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        if rl_on:
            login_tracker.clear(user["username"], client_ip)
        conn.execute(
            "UPDATE users SET password_hash = %s, is_default_password = %s WHERE id = %s",
            (hash_password(body.new_password), body.new_password == "admin", user["id"]),
        )
        # Rotate session token: revoke all existing sessions and issue a fresh cookie.
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user["id"],))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user["id"],))
        new_token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + %s)",
            (_token_hash(new_token), user["id"], SESSION_TTL),
        )
        from .audit import record_audit

        record_audit(user["username"], "auth.password_changed", "user", str(user["id"]), "User changed password", conn=conn)

    response.set_cookie(
        SESSION_COOKIE, new_token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"ok": True}


class PasswordResetRequestIn(BaseModel):
    identifier: str = Field(..., max_length=254)


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(..., max_length=256)
    new_password: str = Field(..., max_length=1024)


PASSWORD_RESET_TTL = timedelta(minutes=30)
EMAIL_VERIFICATION_TTL = timedelta(hours=24)


class EmailVerificationConfirmIn(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


def issue_email_verification_token(
    conn,
    user_id: int,
    username: str,
    email: str,
    base_url: str,
) -> tuple[list[str], str, str]:
    """Create a 24-hour one-time email verification token bound to `(user_id, email)` and return `(to, subject, body)`."""
    clean_email = email.strip()
    raw_token = secrets.token_urlsafe(32)
    conn.execute(
        "DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL",
        (user_id,),
    )
    conn.execute(
        "INSERT INTO email_verification_tokens (token_hash, user_id, email, expires_at) "
        "VALUES (%s, %s, %s, now() + %s)",
        (_token_hash(raw_token), user_id, clean_email, EMAIL_VERIFICATION_TTL),
    )
    verify_url = f"{base_url.rstrip('/')}/?verify_email={raw_token}"
    return (
        [clean_email],
        "[DocketHall] Verify Your Email Address",
        (
            f"Hello {username},\n\n"
            "Please confirm this email address for your DocketHall account.\n"
            f"Open this link within 24 hours, sign in as {username}, and choose Confirm:\n{verify_url}\n\n"
            "If you did not create this account, do not confirm it. You can safely ignore this email."
        ),
    )


@router.post("/email-verification/confirm")
def confirm_email_verification(body: EmailVerificationConfirmIn, user: dict = Depends(require_authenticated)):
    """Redeem a one-time email verification token for the signed-in user's own account.

    Opening the link is not enough: whoever controls the mailbox must also hold the account, or a
    stranger could register someone else's address and have its owner verify it for them.
    """
    require_not_demo_mode("Email verification")
    raw_token = (body.token or "").strip()
    if not raw_token:
        raise HTTPException(status_code=400, detail="Verification token is required")

    thash = _token_hash(raw_token)
    with pool.connection() as conn, conn.transaction():
        trow = conn.execute(
            "SELECT t.user_id, t.email, u.username, u.email "
            "FROM email_verification_tokens t "
            "JOIN users u ON u.id = t.user_id "
            "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
            "FOR UPDATE OF t",
            (thash,),
        ).fetchone()
        if not trow:
            raise HTTPException(status_code=400, detail="Invalid or expired email verification link")
        uid, tok_email, uname, cur_email = trow[0], (trow[1] or "").strip(), trow[2], (trow[3] or "").strip()
        if uid != user["id"]:
            raise HTTPException(
                status_code=403,
                detail="This link belongs to a different account. Sign in to that account, then open the link again.",
            )
        if not cur_email or not tok_email or cur_email.lower() != tok_email.lower():
            raise HTTPException(status_code=400, detail="Email address has changed since this verification link was sent")
        claimed = conn.execute(
            "UPDATE email_verification_tokens SET used_at = now() "
            "WHERE token_hash = %s AND used_at IS NULL AND expires_at > now() "
            "RETURNING user_id",
            (thash,),
        ).fetchone()
        if not claimed:
            raise HTTPException(status_code=400, detail="Invalid or expired email verification link")
        conn.execute(
            "UPDATE users SET email_verified = TRUE WHERE id = %s AND LOWER(email) = LOWER(%s)",
            (uid, tok_email),
        )
        conn.execute(
            "DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL",
            (uid,),
        )
        from .permits.helpers import link_counter_applications

        link_counter_applications(conn, user_id=uid)
        from .audit import record_audit

        record_audit(uname, "user.email_verified", "users", str(uid), f"Verified email address ({cur_email})", conn=conn)
    return {"ok": True, "username": uname, "email": cur_email, "email_verified": True}


@router.post("/password-reset/request")
def request_password_reset(body: PasswordResetRequestIn, request: Request):
    require_not_demo_mode("Password reset")
    """Email a one-time password reset link to an active user with a configured email."""
    ident = (body.identifier or "").strip()
    generic = {
        "ok": True,
        "message": "If an active account with an email address matches, a password reset link has been sent.",
    }
    if not ident:
        return generic

    pending_emails: list[tuple[list[str], str, str]] = []
    with pool.connection() as conn, conn.transaction():
        rows = conn.execute(
            "SELECT id, username, email FROM users "
            "WHERE is_active = TRUE AND email <> '' "
            "  AND (lower(username) = lower(%s) OR lower(email) = lower(%s)) "
            "ORDER BY id ASC LIMIT 5",
            (ident, ident),
        ).fetchall()
        if not rows:
            return generic

        from .integrations import get_app_base_url, send_direct_email
        from .rate_limit import rate_limiter
        from .tenancy import get_current_tenant_slug

        base_url = get_app_base_url(request, require_configured=True)
        if not base_url:
            return generic
        tenant_slug = (get_current_tenant_slug() or "default").lower().strip()
        for uid, uname, uemail in rows:
            allowed_acct, _, _ = rate_limiter.check("password_reset_account", f"{tenant_slug}:{uid}", 3, 3600)
            if not allowed_acct:
                continue
            raw_token = secrets.token_urlsafe(32)
            conn.execute(
                "DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL",
                (uid,),
            )
            conn.execute(
                "INSERT INTO password_reset_tokens (token_hash, user_id, email, expires_at) "
                "VALUES (%s, %s, %s, now() + %s)",
                (_token_hash(raw_token), uid, uemail, PASSWORD_RESET_TTL),
            )
            reset_url = f"{base_url}/?reset={raw_token}"
            pending_emails.append((
                [uemail],
                "[DocketHall] Password Reset Request",
                (
                    f"Hello {uname},\n\n"
                    "A password reset was requested for your DocketHall account.\n"
                    f"Open this link within 30 minutes to set a new password:\n{reset_url}\n\n"
                    "If you did not request this, you can safely ignore this email."
                ),
            ))
        if pending_emails:
            for to_list, subj, msg_body in pending_emails:
                send_direct_email(to_list, subj, msg_body, conn=conn)

    return generic


@router.post("/password-reset/confirm")
def confirm_password_reset(body: PasswordResetConfirmIn):
    """Validate a reset token, update the user's password, and revoke active sessions."""
    require_not_demo_mode("Password reset")
    raw_token = (body.token or "").strip()
    if not raw_token:
        raise HTTPException(status_code=400, detail="Reset token is required")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")

    thash = _token_hash(raw_token)
    with pool.connection() as conn, conn.transaction():
        trow = conn.execute(
            "SELECT t.user_id, u.username, u.role, COALESCE(t.email, ''), COALESCE(u.email, '') "
            "FROM password_reset_tokens t "
            "JOIN users u ON u.id = t.user_id "
            "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
            "FOR UPDATE OF t",
            (thash,),
        ).fetchone()
        if not trow:
            raise HTTPException(status_code=400, detail="Invalid or expired password reset link")
        uid, uname, role = trow[0], trow[1], trow[2] or "applicant"
        tok_email, cur_email = (trow[3] or "").strip(), (trow[4] or "").strip()
        if tok_email and tok_email.lower() != cur_email.lower():
            raise HTTPException(
                status_code=400,
                detail="The email address on this account has changed since this link was sent. Request a new one.",
            )
        if body.new_password.strip().lower() == uname.lower():
            raise HTTPException(status_code=400, detail="New password cannot be the same as your username")
        validate_password_strength(body.new_password, uname, role=role)
        claimed = conn.execute(
            "UPDATE password_reset_tokens SET used_at = now() "
            "WHERE token_hash = %s AND used_at IS NULL AND expires_at > now() "
            "RETURNING user_id",
            (thash,),
        ).fetchone()
        if not claimed:
            raise HTTPException(status_code=400, detail="Invalid or expired password reset link")
        verified_via_reset = bool(cur_email)
        conn.execute(
            "UPDATE users SET password_hash = %s, is_default_password = %s, "
            "email_verified = CASE WHEN %s THEN TRUE ELSE email_verified END "
            "WHERE id = %s",
            (hash_password(body.new_password), body.new_password == "admin", verified_via_reset, uid),
        )
        if verified_via_reset:
            conn.execute("DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL", (uid,))
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (uid,))

    from .audit import record_audit

    record_audit(uname, "user.password_reset", "user", str(uid), "Completed self-service password reset")
    return {"ok": True, "username": uname}
