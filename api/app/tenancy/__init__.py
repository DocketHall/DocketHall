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

"""Schema-per-tenant resolution and context management. The routes that add and change cities are in ``hosted_cities.py``."""
import logging
import re
from collections.abc import Callable


from ..refusals import Refusal
from ..db.rows import Conn
from ..db import pool, raw_connection
from ..env import is_managed_hosting, settings as env_settings
from ..db.request_memory import once
# Those from tenant_state are used here and by other modules through this one.
from ..db.tenant_state import (
    get_current_tenant_schema as get_current_tenant_schema,
    get_current_tenant_slug,
    has_city as has_city,
    is_set_aside,
    tenant_context as tenant_context,
    tenant_slug_or_server as tenant_slug_or_server,
)

from . import queries

logger = logging.getLogger(__name__)

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
_RESERVED_SLUGS = {"default", "public", "pg_catalog", "information_schema", "platform", "admin"}

_bootstrap_schema_cb: Callable[[str, str], None] | None = None
_name_city_cb: Callable[[Conn, str], None] | None = None
_first_password_cb: Callable[[Conn], str] | None = None


def is_multi_tenant() -> bool:
    return env_settings.multi_tenant


def _custom_domain(slug: str) -> str:
    # `reading`, because links are also made in the middle of a change, which holds a connection.
    with pool.reading() as conn:
        row = queries.custom_domain(conn, slug)
    return ((row["custom_domain"] if row else "") or "").strip().lower()


def resolve_tenant_base_url() -> str:
    """Resolve the public base URL for the active tenant, falling back to APP_BASE_URL in single-tenant mode."""
    app_base = env_settings.app_base_url.strip().rstrip("/")
    if not is_multi_tenant():
        return app_base
    slug = get_current_tenant_slug()
    if slug == "default":
        return app_base
    scheme = "http" if app_base.lower().startswith("http://") else "https"
    try:
        if domain := once("custom_domain", lambda: _custom_domain(slug)):
            return f"{scheme}://{domain}"
    except Exception:
        logger.warning("Could not read the city's custom domain", exc_info=True)
    base_domain = env_settings.tenant_base_domain.strip().lower().lstrip(".")
    if base_domain:
        return f"{scheme}://{slug.replace('_', '-')}.{base_domain}"
    return ""


def validate_tenant_slug(slug: str) -> str:
    clean = (slug or "").strip().lower().replace("-", "_")
    if clean in _RESERVED_SLUGS or not _SLUG_RE.match(clean):
        raise Refusal("Tenant slug must be 2-40 lowercase letters, digits, or underscores, starting with a letter.")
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


def active_tenants(conn: Conn) -> list[tuple[str, str]]:
    return [(r["slug"], r["schema_name"]) for r in queries.active_cities(conn)]


def list_active_tenants() -> list[tuple[str, str]]:
    with raw_connection() as conn:
        return active_tenants(conn)


def all_cities() -> list[tuple[str, str]]:
    """The cities that work outside a request is done for."""
    cities = list_active_tenants() if is_multi_tenant() else [("default", "public")]
    return [city for city in cities if not is_set_aside(city[0])]


def resolve_active_tenant_by_slug(slug: str) -> tuple[str, str] | None:
    """Resolve an active tenant (slug, schema_name) by slug, or None if unknown/inactive."""
    clean = (slug or "").strip().lower().replace("-", "_")
    if clean == "default":
        return ("default", "public")
    if clean in _RESERVED_SLUGS or not _SLUG_RE.match(clean):
        return None
    with raw_connection() as conn:
        return _active_tenant(conn, clean)


def _normalize_host(raw_host: str) -> str:
    host = (raw_host or "").split(",")[0].strip().lower()
    if ":" in host:
        host = host.split(":", 1)[0]
    return host


def _active_tenant(conn: Conn, slug: str) -> tuple[str, str] | None:
    row = queries.active_city(conn, slug)
    return (row["slug"], row["schema_name"]) if row else None


def _tenant_for_host(conn: Conn, host: str) -> tuple[str, str] | None:
    """The city a host name belongs to: by its own domain, its subdomain, or for this computer the default city."""
    row = queries.active_city_with_domain(conn, host)
    if row:
        return (row["slug"], row["schema_name"])

    base_domain = env_settings.tenant_base_domain.strip().lower().lstrip(".")
    if base_domain and host.endswith(f".{base_domain}"):
        sub = host[: -(len(base_domain) + 1)].replace("-", "_")
        return _active_tenant(conn, sub) if _SLUG_RE.match(sub) else None

    if host in ("localhost", "127.0.0.1") and not is_managed_hosting():
        return _active_tenant(conn, "default")
    return None


def resolve_tenant_for_request(raw_host: str, header_slug: str = "") -> tuple[str, str] | None:
    if not is_multi_tenant():
        return ("default", "public")

    if header_slug and env_settings.allow_tenant_header:
        clean_hdr = header_slug.strip().lower().replace("-", "_")
        if clean_hdr == "default":
            return ("default", "public")
        if _SLUG_RE.match(clean_hdr):
            with raw_connection() as conn:
                return _active_tenant(conn, clean_hdr)

    host = _normalize_host(raw_host)
    if not host:
        return None

    with raw_connection() as conn:
        return _tenant_for_host(conn, host)
