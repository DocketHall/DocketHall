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

"""The routes with which the platform adds, lists, renames and suspends the cities on this server."""
import re

from fastapi import APIRouter, Depends, Header
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .. import tenancy
from ..answers import Answer
from ..audit import record_audit
from ..db import inside_schema, pool, raw_connection
from ..db.rows import Conn
from ..env import constant_time_equal, read_env_or_file
from ..refusals import Busy, Conflict, NotAllowed, NotFound, Refusal
from ..text.stand_ins import PLATFORM_ADMIN
from . import queries, schema_for_slug, tenant_context, validate_tenant_slug

_CUSTOM_DOMAIN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)


class HostedCitiesOut(Answer):
    slug: str
    schema_name: str
    display_name: str
    custom_domain: str
    status: str
    created_at: str


class NewHostedCityOut(Answer):
    slug: str
    schema_name: str
    display_name: str
    custom_domain: str
    status: str
    admin_username: str
    initial_admin_password: str


class HostedCityOut(Answer):
    slug: str
    display_name: str
    custom_domain: str
    status: str


def _validate_custom_domain(raw: str) -> str:
    if raw is None:
        return ""
    if any(ord(c) < 32 or ord(c) == 127 for c in raw):
        raise Refusal("Custom domain contains invalid control characters")
    domain = raw.strip().lower()
    if not domain:
        return ""
    if len(domain) > 253 or not _CUSTOM_DOMAIN_RE.fullmatch(domain):
        raise Refusal("Custom domain must be a valid hostname (e.g. city.example.gov) without scheme, port, or path")
    return domain


def _require_platform_token(x_platform_token: str = Header(default="")) -> None:
    expected = read_env_or_file("PLATFORM_ADMIN_TOKEN")
    if not expected:
        raise Busy("PLATFORM_ADMIN_TOKEN is not configured")
    if not x_platform_token or not constant_time_equal(x_platform_token, expected):
        raise NotAllowed("Invalid platform admin token")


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


def _record_in_city(conn: Conn, slug: str, action: str, summary: str) -> None:
    """Record a change to a city in its own audit log. These routes run as the first city, whose staff would read it."""
    with inside_schema(conn, schema_for_slug(slug)):
        record_audit(PLATFORM_ADMIN, action, "tenant", slug, summary, conn=conn)


@router.get("", response_model=list[HostedCitiesOut], response_model_exclude_unset=True)
def list_tenants():
    with raw_connection() as conn:
        rows = queries.every_city(conn)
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


@router.post("", status_code=201, response_model=NewHostedCityOut, response_model_exclude_unset=True)
def create_tenant(body: TenantCreateIn):
    slug = validate_tenant_slug(body.slug)
    schema = schema_for_slug(slug)
    domain = _validate_custom_domain(body.custom_domain)
    display_name = (body.display_name or "").strip() or slug.replace("_", " ").title()

    with raw_connection() as conn:
        try:
            with conn.transaction():
                if queries.is_slug_taken(conn, slug):
                    raise Conflict(f"Tenant '{slug}' already exists")
                if domain and queries.is_domain_taken(conn, domain):
                    raise Conflict(f"Domain '{domain}' is already assigned")
                queries.add_unfinished_city(conn, slug=slug, schema=schema, display_name=display_name, domain=domain)
                queries.create_schema(conn, schema)
        except UniqueViolation:
            raise Conflict(f"Tenant '{slug}' or domain '{domain}' already exists") from None

    first_password = ""
    try:
        if tenancy._bootstrap_schema_cb is not None:
            tenancy._bootstrap_schema_cb(slug, schema)
        with tenant_context(slug, schema), pool.connection() as conn:
            if display_name and tenancy._name_city_cb is not None:
                tenancy._name_city_cb(conn, display_name)
            if tenancy._first_password_cb is not None:
                first_password = tenancy._first_password_cb(conn)
    except Exception:
        with raw_connection() as conn:
            queries.delete_unfinished_city(conn, slug)
            queries.drop_schema(conn, schema)
        raise

    with raw_connection() as conn:
        queries.mark_active(conn, slug)
        _record_in_city(conn, slug, "tenant.create", f"Created tenant {slug} (domain={domain or 'none'})")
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


@router.patch("/{slug}", response_model=HostedCityOut, response_model_exclude_unset=True)
def update_tenant(slug: str, body: TenantUpdateIn):
    clean_slug = (slug or "").strip().lower().replace("-", "_")
    if body.status is not None and body.status not in ("active", "suspended"):
        raise Refusal("status must be 'active' or 'suspended'")
    with raw_connection() as conn:
        row = queries.city_details(conn, clean_slug)
        if not row:
            raise NotFound("Tenant not found")
        new_name = row["display_name"] if body.display_name is None else body.display_name.strip()
        new_dom = row["custom_domain"] if body.custom_domain is None else _validate_custom_domain(body.custom_domain)
        new_status = row["status"] if body.status is None else body.status
        if clean_slug == "default" and new_status != "active":
            raise Refusal("Default tenant cannot be suspended")
        try:
            queries.update_city(conn, clean_slug, display_name=new_name, domain=new_dom, status=new_status)
        except UniqueViolation:
            raise Conflict(f"Custom domain '{new_dom}' is already assigned to another tenant") from None
        _record_in_city(conn, clean_slug, "tenant.update", f"Updated tenant {clean_slug} (status={new_status}, domain={new_dom or 'none'})")
    return {
        "slug": clean_slug,
        "display_name": new_name,
        "custom_domain": new_dom,
        "status": new_status,
    }
