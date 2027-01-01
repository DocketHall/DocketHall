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

"""The tables that all cities on a server share: the list of cities, and what is counted or refused for the whole server.

They are in the ``public`` schema, beside the tables of the first city, but belong to no city: no backup has them. Each
change is a numbered migration, recorded in ``server_migrations``. A city's own tables are in ``migrations.py``.
"""
import logging

from ..db import raw_connection
from .migration import Migration
from ..db.rows import returned_row

logger = logging.getLogger(__name__)

# Never change one that has been released: add another. Servers from before these were numbered have the first already.
MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="cities_limits_and_revoked_tokens",
        up="""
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
        INSERT INTO public.platform_tenants (slug, schema_name, display_name, status)
        VALUES ('default', 'public', 'Default City', 'active') ON CONFLICT (slug) DO NOTHING;

        -- Emptied after a crash, which only starts the counts again.
        CREATE UNLOGGED TABLE IF NOT EXISTS public.rate_limit_hits (
            rule_key   TEXT NOT NULL,
            client_ip  TEXT NOT NULL,
            hit_at     DOUBLE PRECISION NOT NULL,
            expires_at DOUBLE PRECISION
        );
        ALTER TABLE public.rate_limit_hits ADD COLUMN IF NOT EXISTS expires_at DOUBLE PRECISION;
        CREATE INDEX IF NOT EXISTS rate_limit_hits_lookup_idx
            ON public.rate_limit_hits (rule_key, client_ip, hit_at);

        CREATE UNLOGGED TABLE IF NOT EXISTS public.login_lockout_state (
            scope_key    TEXT PRIMARY KEY,
            fail_times   JSONB NOT NULL DEFAULT '[]'::jsonb,
            locked_until DOUBLE PRECISION NOT NULL DEFAULT 0,
            updated_at   DOUBLE PRECISION NOT NULL DEFAULT 0,
            expires_at   DOUBLE PRECISION
        );
        ALTER TABLE public.login_lockout_state ADD COLUMN IF NOT EXISTS expires_at DOUBLE PRECISION;

        CREATE TABLE IF NOT EXISTS public.revoked_platform_tokens (
            token_hash  TEXT PRIMARY KEY,
            expires_at  TIMESTAMPTZ NOT NULL
        );
        """,
    ),
)


def bring_up_to_date() -> list[str]:
    """Apply what this server does not have yet. Only one process may do so at a time (``startup.py``)."""
    applied = []
    with raw_connection() as conn, conn.transaction():
        conn.execute(
            "CREATE TABLE IF NOT EXISTS public.server_migrations "
            "(version TEXT PRIMARY KEY, name TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        for change in MIGRATIONS:
            if returned_row(conn.execute(
                "SELECT EXISTS (SELECT 1 FROM public.server_migrations WHERE version = %s) AS found", (change.version,)
            ))["found"]:
                continue
            change.apply(conn)
            conn.execute("INSERT INTO public.server_migrations (version, name) VALUES (%s, %s)", (change.version, change.name))
            applied.append(change.version)
            logger.info("Applied server migration %s (%s)", change.version, change.name)
    return applied
