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

"""Postgres connection pool with schema-per-tenant search_path isolation."""
from contextlib import contextmanager
import logging
import os
import time

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool

logger = logging.getLogger(__name__)


def _read_secret(path_env: str, fallback_env: str) -> str:
    path = os.environ.get(path_env)
    if path and os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    return os.environ.get(fallback_env, "")


def conninfo() -> str:
    stmt_timeout_ms = int(os.environ.get("DB_STATEMENT_TIMEOUT_MS", "30000"))
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("POSTGRES_HOST", "db"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ.get("POSTGRES_DB", "civicdesk"),
        user=os.environ.get("POSTGRES_USER", "civicdesk"),
        password=_read_secret("POSTGRES_PASSWORD_FILE", "POSTGRES_PASSWORD"),
        options=f"-c statement_timeout={stmt_timeout_ms}",
    )


_raw_pool = ConnectionPool(
    conninfo(),
    min_size=int(os.environ.get("DB_POOL_MIN_SIZE", "1")),
    max_size=int(os.environ.get("DB_POOL_MAX_SIZE", "10")),
    timeout=float(os.environ.get("DB_POOL_TIMEOUT", "10.0")),
    open=False,
)


@contextmanager
def raw_connection():
    """Checkout a connection pinned to the public schema (used for tenant lookup)."""
    with _raw_pool.connection() as conn:
        conn.execute("SET search_path TO public")
        if not conn.autocommit:
            conn.commit()
        yield conn


class _TenantAwarePool:
    """Drop-in wrapper around ConnectionPool that applies the active tenant schema."""

    @contextmanager
    def connection(self):
        from .tenancy import get_current_tenant_schema

        schema = get_current_tenant_schema()
        with _raw_pool.connection() as conn:
            conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            if not conn.autocommit:
                conn.commit()
            exc_occurred = False
            try:
                yield conn
            except BaseException:
                exc_occurred = True
                raise
            finally:
                try:
                    if not conn.autocommit:
                        tx_status = conn.info.transaction_status
                        if exc_occurred or tx_status == psycopg.pq.TransactionStatus.INERROR:
                            conn.rollback()
                        elif tx_status == psycopg.pq.TransactionStatus.INTRANS:
                            conn.commit()
                except Exception:
                    logger.warning("Failed cleaning up transaction state; closing connection", exc_info=True)
                    try:
                        conn.close()
                    except Exception:
                        pass
                if schema != "public":
                    try:
                        conn.execute("SET search_path TO public")
                        if not conn.autocommit:
                            conn.commit()
                    except Exception:
                        logger.warning("Failed resetting tenant search_path; closing connection", exc_info=True)
                        try:
                            conn.close()
                        except Exception:
                            pass

    def open(self, *args, **kwargs):
        return _raw_pool.open(*args, **kwargs)

    def close(self, *args, **kwargs):
        return _raw_pool.close(*args, **kwargs)


pool = _TenantAwarePool()


def open_pool(timeout_s: int = 60) -> None:
    """Open the pool, waiting for Postgres to come up (Swarm has no depends_on)."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            _raw_pool.open(wait=True, timeout=5)
            return
        except Exception:
            if time.monotonic() > deadline:
                raise
            time.sleep(2)
