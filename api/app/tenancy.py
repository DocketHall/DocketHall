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

"""Schema-per-tenant resolution, context management, and tenant provisioning."""
import logging
import re
from collections.abc import Callable

from fastapi import APIRouter, Depends, Header, HTTPException
from psycopg import sql
from pydantic import BaseModel, Field

from .rows import Conn
from .audit import record_audit
from .db import pool, raw_connection
from .env import constant_time_equal, is_managed_hosting, read_env_or_file, settings as env_settings
# The three from tenant_state are used here and by other modules through this one.
from .tenant_state import (
    get_current_tenant_schema,  # noqa: F401
    get_current_tenant_slug,
    tenant_context,
)
from .locks import AdvisoryLock
from psycopg.errors import UniqueViolation

logger = logging.getLogger(__name__)

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
_CUSTOM_DOMAIN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
_RESERVED_SLUGS = {"default", "public", "pg_catalog", "information_schema", "platform", "admin"}

_bootstrap_schema_cb: Callable[[str, str], None] | None = None
_name_city_cb: Callable[[Conn, str], None] | None = None
_first_password_cb: Callable[[Conn], str] | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS public.platform_tenants (
    slug          TEXT PRIMARY KEY,
    schema_name   TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL DEFAULT '',
    custom_domain TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'active',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS platform_tenants_domain_idx
    ON public.platform_tenants(lower(custom_domain))
    WHERE custom_domain <> '';
"""


def is_multi_tenant() -> bool:
    return env_settings.multi_tenant


def resolve_tenant_base_url() -> str:
    """Resolve the public base URL for the active tenant, falling back to APP_BASE_URL in single-tenant mode."""
    app_base = env_settings.app_base_url.strip().rstrip("/")
    if not is_multi_tenant():
        return app_base
    slug = (get_current_tenant_slug() or "default").strip().lower()
    if slug == "default":
        return app_base
    scheme = "http" if app_base.lower().startswith("http://") else "https"
    try:
        with raw_connection() as conn:
            row = conn.execute(
                "SELECT custom_domain FROM public.platform_tenants WHERE slug = %s AND status = 'active'",
                (slug,),
            ).fetchone()
        if row and (row[0] or "").strip():
            return f"{scheme}://{row[0].strip().lower()}"
    except Exception:
        logger.warning("Could not read the city's custom domain", exc_info=True)
    base_domain = env_settings.tenant_base_domain.strip().lower().lstrip(".")
    if base_domain:
        return f"{scheme}://{slug.replace('_', '-')}.{base_domain}"
    return ""


def validate_tenant_slug(slug: str) -> str:
    clean = (slug or "").strip().lower().replace("-", "_")
    if clean in _RESERVED_SLUGS or not _SLUG_RE.match(clean):
        raise HTTPException(
            status_code=400,
            detail="Tenant slug must be 2-40 lowercase letters, digits, or underscores, starting with a letter.",
        )
    return clean


def schema_for_slug(slug: str) -> str:
    if slug == "default":
        return "public"
    return f"tenant_{slug}"


def tenant_object_key(key: str) -> str:
    """Prefix S3 object keys with tenants/<slug>/ in multi-tenant schemas."""
    raw = key or ""
    if "\\" in raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError("Invalid object key path")
    clean = raw.lstrip("/")
    if not clean:
        return ""
    if ".." in clean.split("/"):
        raise ValueError("Invalid object key path")
    slug = get_current_tenant_slug()
    if slug == "default":
        if clean.startswith("tenants/"):
            raise ValueError("Cross-tenant object key is not permitted on default tenant")
        return clean
    prefix = f"tenants/{slug}/"
    return clean if clean.startswith(prefix) else f"{prefix}{clean}"


def strip_tenant_prefix(key: str) -> str:
    """Strip any leading tenants/<slug>/ prefixes so backups can be restored across tenants."""
    raw = key or ""
    if "\\" in raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError("Invalid object key path")
    clean = raw.lstrip("/")
    while clean.startswith("tenants/"):
        parts = clean.split("/", 2)
        if len(parts) < 3:
            return ""
        clean = parts[2].lstrip("/")
    if ".." in clean.split("/"):
        raise ValueError("Invalid object key path")
    return clean


def register_schema_bootstrapper(fn: Callable[[str, str], None]) -> None:
    global _bootstrap_schema_cb
    _bootstrap_schema_cb = fn


def register_city_namer(fn: Callable[[Conn, str], None]) -> None:
    """What saves a new city's title in its own settings."""
    global _name_city_cb
    _name_city_cb = fn


def register_first_password_issuer(fn: Callable[[Conn], str]) -> None:
    """What gives a new city's administrator a password and returns it."""
    global _first_password_cb
    _first_password_cb = fn


def bootstrap() -> None:
    with raw_connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.TENANCY_SCHEMA,))
        conn.execute(SCHEMA)
        conn.execute(
            "INSERT INTO public.platform_tenants (slug, schema_name, display_name, status) "
            "VALUES ('default', 'public', 'Default City', 'active') "
            "ON CONFLICT (slug) DO NOTHING"
        )


def active_tenants(conn: Conn) -> list[tuple[str, str]]:
    rows = conn.execute(
        "SELECT slug, schema_name FROM public.platform_tenants "
        "WHERE status = 'active' ORDER BY (slug <> 'default'), slug"
    ).fetchall()
    return [(r["slug"], r["schema_name"]) for r in rows]


def list_active_tenants() -> list[tuple[str, str]]:
    with raw_connection() as conn:
        return active_tenants(conn)


def all_cities() -> list[tuple[str, str]]:
    """The cities that work outside a request is done for."""
    return list_active_tenants() if is_multi_tenant() else [("default", "public")]


def resolve_active_tenant_by_slug(slug: str) -> tuple[str, str] | None:
    """Resolve an active tenant (slug, schema_name) by slug, or None if unknown/inactive."""
    clean = (slug or "").strip().lower().replace("-", "_")
    if clean == "default":
        return ("default", "public")
    if clean in _RESERVED_SLUGS or not _SLUG_RE.match(clean):
        return None
    with raw_connection() as conn:
        row = conn.execute(
            "SELECT slug, schema_name FROM public.platform_tenants "
            "WHERE slug = %s AND status = 'active'",
            (clean,),
        ).fetchone()
    return (row["slug"], row["schema_name"]) if row else None


def _normalize_host(raw_host: str) -> str:
    host = (raw_host or "").split(",")[0].strip().lower()
    if ":" in host:
        host = host.split(":", 1)[0]
    return host


def _validate_custom_domain(raw: str) -> str:
    if raw is None:
        return ""
    if any(ord(c) < 32 or ord(c) == 127 for c in raw):
        raise HTTPException(status_code=400, detail="Custom domain contains invalid control characters")
    domain = raw.strip().lower()
    if not domain:
        return ""
    if len(domain) > 253 or not _CUSTOM_DOMAIN_RE.fullmatch(domain):
        raise HTTPException(
            status_code=400,
            detail="Custom domain must be a valid hostname (e.g. city.example.gov) without scheme, port, or path",
        )
    return domain


def resolve_tenant_for_request(raw_host: str, header_slug: str = "") -> tuple[str, str] | None:  # noqa: C901, PLR0912
    if not is_multi_tenant():
        return ("default", "public")

    if header_slug and env_settings.allow_tenant_header:
        clean_hdr = header_slug.strip().lower().replace("-", "_")
        if clean_hdr == "default":
            return ("default", "public")
        if _SLUG_RE.match(clean_hdr):
            with raw_connection() as conn:
                row = conn.execute(
                    "SELECT slug, schema_name FROM public.platform_tenants "
                    "WHERE slug = %s AND status = 'active'",
                    (clean_hdr,),
                ).fetchone()
            if row:
                return (row["slug"], row["schema_name"])
            return None

    host = _normalize_host(raw_host)
    if not host:
        return None

    with raw_connection() as conn:
        row = conn.execute(
            "SELECT slug, schema_name FROM public.platform_tenants "
            "WHERE lower(custom_domain) = %s AND status = 'active'",
            (host,),
        ).fetchone()
        if row:
            return (row["slug"], row["schema_name"])

        base_domain = env_settings.tenant_base_domain.strip().lower().lstrip(".")
        if base_domain and host.endswith(f".{base_domain}"):
            sub = host[: -(len(base_domain) + 1)].replace("-", "_")
            if _SLUG_RE.match(sub):
                row = conn.execute(
                    "SELECT slug, schema_name FROM public.platform_tenants "
                    "WHERE slug = %s AND status = 'active'",
                    (sub,),
                ).fetchone()
                if row:
                    return (row["slug"], row["schema_name"])
            return None

        if host in ("localhost", "127.0.0.1") and not is_managed_hosting():
            row = conn.execute(
                "SELECT slug, schema_name FROM public.platform_tenants "
                "WHERE slug = 'default' AND status = 'active'"
            ).fetchone()
            if row:
                return (row["slug"], row["schema_name"])

    return None


def _require_platform_token(x_platform_token: str = Header(default="")) -> None:
    expected = read_env_or_file("PLATFORM_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="PLATFORM_ADMIN_TOKEN is not configured")
    if not x_platform_token or not constant_time_equal(x_platform_token, expected):
        raise HTTPException(status_code=403, detail="Invalid platform admin token")


router = APIRouter(
    prefix="/api/platform/tenants",
    tags=["platform"],
    dependencies=[Depends(_require_platform_token)],
)


class TenantCreateIn(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(default="", max_length=160)
    custom_domain: str = Field(default="", max_length=253)


class TenantUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=160)
    custom_domain: str | None = Field(default=None, max_length=253)
    status: str | None = Field(default=None, max_length=32)


@router.get("")
def list_tenants():
    with raw_connection() as conn:
        rows = conn.execute(
            "SELECT slug, schema_name, display_name, custom_domain, status, created_at "
            "FROM public.platform_tenants ORDER BY (slug <> 'default'), slug"
        ).fetchall()
    return [
        {
            "slug": r["slug"],
            "schema_name": r["schema_name"],
            "display_name": r["display_name"],
            "custom_domain": r["custom_domain"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


@router.post("", status_code=201)
def create_tenant(body: TenantCreateIn):
    slug = validate_tenant_slug(body.slug)
    schema = schema_for_slug(slug)
    domain = _validate_custom_domain(body.custom_domain)
    display_name = (body.display_name or "").strip() or slug.replace("_", " ").title()

    with raw_connection() as conn:
        try:
            with conn.transaction():
                existing = conn.execute(
                    "SELECT 1 FROM public.platform_tenants WHERE slug = %s", (slug,)
                ).fetchone()
                if existing:
                    raise HTTPException(status_code=409, detail=f"Tenant '{slug}' already exists")
                if domain:
                    dom_exists = conn.execute(
                        "SELECT 1 FROM public.platform_tenants WHERE lower(custom_domain) = %s",
                        (domain,),
                    ).fetchone()
                    if dom_exists:
                        raise HTTPException(status_code=409, detail=f"Domain '{domain}' is already assigned")
                conn.execute(
                    "INSERT INTO public.platform_tenants (slug, schema_name, display_name, custom_domain, status) "
                    "VALUES (%s, %s, %s, %s, 'provisioning')",
                    (slug, schema, display_name, domain),
                )
                conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
        except UniqueViolation:
            raise HTTPException(
                status_code=409,
                detail=f"Tenant '{slug}' or domain '{domain}' already exists",
            ) from None

    first_password = ""
    try:
        if _bootstrap_schema_cb is not None:
            _bootstrap_schema_cb(slug, schema)
        with tenant_context(slug, schema), pool.connection() as conn:
            if display_name and _name_city_cb is not None:
                _name_city_cb(conn, display_name)
            if _first_password_cb is not None:
                first_password = _first_password_cb(conn)
    except Exception:
        with raw_connection() as conn:
            conn.execute(
                "DELETE FROM public.platform_tenants WHERE slug = %s AND status = 'provisioning'",
                (slug,),
            )
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        raise

    with raw_connection() as conn:
        conn.execute(
            "UPDATE public.platform_tenants SET status = 'active' WHERE slug = %s",
            (slug,),
        )

    record_audit("platform_admin", "tenant.create", "tenant", slug, f"Created tenant {slug} (domain={domain or 'none'})")
    return {
        "slug": slug,
        "schema_name": schema,
        "display_name": display_name,
        "custom_domain": domain,
        "status": "active",
        # Shown this once: only its hash is stored, and it is never logged.
        "admin_username": "admin",
        "initial_admin_password": first_password,
    }


@router.patch("/{slug}")
def update_tenant(slug: str, body: TenantUpdateIn):
    clean_slug = (slug or "").strip().lower().replace("-", "_")
    if body.status is not None and body.status not in ("active", "suspended"):
        raise HTTPException(status_code=400, detail="status must be 'active' or 'suspended'")
    with raw_connection() as conn:
        row = conn.execute(
            "SELECT display_name, custom_domain, status FROM public.platform_tenants WHERE slug = %s",
            (clean_slug,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Tenant not found")
        new_name = row["display_name"] if body.display_name is None else body.display_name.strip()
        new_dom = row["custom_domain"] if body.custom_domain is None else _validate_custom_domain(body.custom_domain)
        new_status = row["status"] if body.status is None else body.status
        if clean_slug == "default" and new_status != "active":
            raise HTTPException(status_code=400, detail="Default tenant cannot be suspended")
        try:
            conn.execute(
                "UPDATE public.platform_tenants SET display_name = %s, custom_domain = %s, status = %s WHERE slug = %s",
                (new_name, new_dom, new_status, clean_slug),
            )
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Custom domain '{new_dom}' is already assigned to another tenant") from None
    record_audit(
        "platform_admin",
        "tenant.update",
        "tenant",
        clean_slug,
        f"Updated tenant {clean_slug} (status={new_status}, domain={new_dom or 'none'})",
    )
    return {
        "slug": clean_slug,
        "display_name": new_name,
        "custom_domain": new_dom,
        "status": new_status,
    }
