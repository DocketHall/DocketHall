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

"""The SQL behind the list of cities on this server, and their schemas."""
from __future__ import annotations

from psycopg import sql

from ..db.rows import Conn, Row


def custom_domain(conn: Conn, slug: str) -> Row | None:
    return conn.execute("SELECT custom_domain FROM public.platform_tenants WHERE slug = %s AND status = 'active'", (slug,)).fetchone()


def active_cities(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT slug, schema_name FROM public.platform_tenants "
        "WHERE status = 'active' ORDER BY (slug <> 'default'), slug"
    ).fetchall()


def active_city(conn: Conn, slug: str) -> Row | None:
    return conn.execute(
        "SELECT slug, schema_name FROM public.platform_tenants "
        "WHERE slug = %s AND status = 'active'",
        (slug,),
    ).fetchone()


def active_city_with_domain(conn: Conn, domain: str) -> Row | None:
    return conn.execute(
        "SELECT slug, schema_name FROM public.platform_tenants "
        "WHERE lower(custom_domain) = %s AND status = 'active'",
        (domain,),
    ).fetchone()


def every_city(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT slug, schema_name, display_name, custom_domain, status, created_at "
        "FROM public.platform_tenants ORDER BY (slug <> 'default'), slug"
    ).fetchall()


def is_slug_taken(conn: Conn, slug: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM public.platform_tenants WHERE slug = %s", (slug,)
    ).fetchone() is not None


def is_domain_taken(conn: Conn, domain: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM public.platform_tenants WHERE lower(custom_domain) = %s",
        (domain,),
    ).fetchone() is not None


def add_unfinished_city(conn: Conn, *, slug: str, schema: str, display_name: str, domain: str) -> None:
    conn.execute(
        "INSERT INTO public.platform_tenants (slug, schema_name, display_name, custom_domain, status) "
        "VALUES (%s, %s, %s, %s, 'provisioning')",
        (slug, schema, display_name, domain),
    )


def create_schema(conn: Conn, schema: str) -> None:
    conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))


def delete_unfinished_city(conn: Conn, slug: str) -> None:
    conn.execute(
        "DELETE FROM public.platform_tenants WHERE slug = %s AND status = 'provisioning'",
        (slug,),
    )


def drop_schema(conn: Conn, schema: str) -> None:
    conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))


def mark_active(conn: Conn, slug: str) -> None:
    conn.execute(
        "UPDATE public.platform_tenants SET status = 'active' WHERE slug = %s",
        (slug,),
    )


def city_details(conn: Conn, slug: str) -> Row | None:
    return conn.execute(
        "SELECT display_name, custom_domain, status FROM public.platform_tenants WHERE slug = %s",
        (slug,),
    ).fetchone()


def update_city(conn: Conn, slug: str, *, display_name: str, domain: str, status: str) -> None:
    conn.execute(
        "UPDATE public.platform_tenants SET display_name = %s, custom_domain = %s, status = %s WHERE slug = %s",
        (display_name, domain, status, slug),
    )
