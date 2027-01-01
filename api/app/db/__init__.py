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
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import hmac
import logging
import os
import random
import threading
import time

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool

from .rows import Conn, Row, named_rows

from ..env import settings as env_settings
from .tenant_state import get_current_tenant_schema

logger = logging.getLogger(__name__)


def read_secret(path_env: str, fallback_env: str) -> str:
    path = os.environ.get(path_env)
    if path and os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    return os.environ.get(fallback_env, "")


# The login the application works as. It owns the application's tables but is not a superuser.
APP_ROLE = "dockethall_app"
_use_app_role = False


def _app_role_password() -> str:
    """Derived from the configured password, so there is no second secret to create or rotate."""
    configured = read_secret("POSTGRES_PASSWORD_FILE", "POSTGRES_PASSWORD")
    return hmac.new(configured.encode("utf-8"), b"dockethall-app-role-v1", hashlib.sha256).hexdigest()


def _pool_conninfo() -> str:
    if not _use_app_role:
        return conninfo()
    return psycopg.conninfo.make_conninfo(conninfo(), user=APP_ROLE, password=_app_role_password())


# Everything the application creates, in the public schema and each tenant's schema.
_OWNERSHIP_SQL = """
SELECT format('ALTER SCHEMA %%I OWNER TO %%I', n.nspname, %(role)s::text)
  FROM pg_namespace n
 WHERE (n.nspname = 'public' OR n.nspname LIKE 'tenant\\_%%') AND pg_get_userbyid(n.nspowner) <> %(role)s::text
UNION ALL
SELECT format('ALTER %%s %%I.%%I OWNER TO %%I',
              CASE c.relkind WHEN 'S' THEN 'SEQUENCE' WHEN 'v' THEN 'VIEW'
                             WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'TABLE' END,
              n.nspname, c.relname, %(role)s::text)
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE (n.nspname = 'public' OR n.nspname LIKE 'tenant\\_%%')
   AND c.relkind IN ('r', 'p', 'v', 'm', 'S') AND pg_get_userbyid(c.relowner) <> %(role)s::text
   -- A serial column's sequence follows its table.
   AND NOT EXISTS (SELECT 1 FROM pg_depend d
                    WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype IN ('a', 'i', 'e')
                      AND (c.relkind = 'S' OR d.deptype = 'e'))
UNION ALL
SELECT format('ALTER ROUTINE %%s OWNER TO %%I', p.oid::regprocedure, %(role)s::text)
  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE (n.nspname = 'public' OR n.nspname LIKE 'tenant\\_%%') AND pg_get_userbyid(p.proowner) <> %(role)s::text
   AND NOT EXISTS (SELECT 1 FROM pg_depend d
                    WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
"""


def _prepare_app_role(tries: int = 20) -> None:
    """Prepare the restricted login. It is shared by every database on the server, so another site may be changing it too."""
    while True:
        tries -= 1
        try:
            return _prepare_app_role_once()
        except (psycopg.errors.InternalError_, psycopg.errors.DuplicateObject, psycopg.errors.UniqueViolation):
            if tries <= 0:
                raise
            # Each one that finishes makes those that waited for it fail, so do not all try again at the same moment.
            time.sleep(random.uniform(0.05, 0.5))  # noqa: S311 - a wait, not a secret


def _prepare_app_role_once() -> None:
    """Create or refresh the restricted login, then switch the pool to it.

    The official Postgres image makes POSTGRES_USER a superuser. Running at every start also covers
    a database restored from a dump, whose objects belong to that superuser. When the configured
    login is not a superuser (a managed database), it is used as it is.
    """
    global _use_app_role
    _use_app_role = False
    if not env_settings.postgres_use_app_role:
        return
    with psycopg.connect(conninfo()) as conn:
        # The application's login may create functions in the public schema. This login must not run one by name.
        conn.execute("SET LOCAL search_path = pg_catalog, pg_temp")
        current = conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user").fetchone()
        if not (current and current[0]):
            return
        conn.execute("SET LOCAL statement_timeout = 0")
        conn.execute("SELECT pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtext('dockethall_app_role')::bigint)")
        role = sql.Identifier(APP_ROLE)
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,)).fetchone():
            conn.execute(sql.SQL("CREATE ROLE {}").format(role))
        conn.execute(
            sql.SQL(
                "ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
            ).format(role, sql.Literal(_app_role_password()))
        )
        # CREATE lets it add a schema for each new tenant.
        conn.execute(
            sql.SQL("GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO {}").format(
                sql.Identifier(conn.info.dbname), role
            )
        )
        for (statement,) in conn.execute(_OWNERSHIP_SQL, {"role": APP_ROLE}).fetchall():
            conn.execute(statement)
    _use_app_role = True


def conninfo() -> str:
    stmt_timeout_ms = env_settings.db_statement_timeout_ms
    return psycopg.conninfo.make_conninfo(
        host=env_settings.postgres_host,
        port=env_settings.postgres_port,
        dbname=env_settings.postgres_db,
        user=env_settings.postgres_user,
        password=read_secret("POSTGRES_PASSWORD_FILE", "POSTGRES_PASSWORD"),
        options=f"-c statement_timeout={stmt_timeout_ms}",
    )


class FailedTransactionError(RuntimeError):
    """A database error was caught and the work went on, so the database could save none of it."""

    def __init__(self) -> None:
        super().__init__("Nothing was saved: an earlier database error was caught without a savepoint")


class _Connection(psycopg.Connection[Row]):
    """The pool's connection. A ``transaction()`` block that could not save raises, rather than ending quietly."""

    # The city whose tables this connection finds, as set by ``_use_schema``. None before its first use.
    schema: str | None = None

    @contextmanager
    def transaction(self, savepoint_name: str | None = None, force_rollback: bool = False) -> Iterator[psycopg.Transaction]:
        with super().transaction(savepoint_name, force_rollback) as tx:
            yield tx
            if not force_rollback and self.info.transaction_status == psycopg.pq.TransactionStatus.INERROR:
                raise FailedTransactionError


_raw_pool: ConnectionPool[_Connection] = ConnectionPool(
    _pool_conninfo,
    connection_class=_Connection,
    min_size=env_settings.db_pool_min_size,
    max_size=env_settings.db_pool_max_size,
    timeout=env_settings.db_pool_timeout,
    open=False,
    # Replaces connections that a restart of the database has closed, so that nobody gets an error for them.
    check=ConnectionPool.check_connection,
    kwargs={"row_factory": named_rows},
)


@contextmanager
def raw_connection() -> Iterator[Conn]:
    """A connection for the tables that all cities on the server share. For a city's own, see ``pool``."""
    with _raw_pool.connection() as conn:
        _use_schema(conn, "public")
        yield conn


@contextmanager
def inside_schema(conn: Conn, schema: str) -> Iterator[None]:
    """For a transaction of ``raw_connection`` that also writes to one city's tables."""
    conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
    yield
    conn.execute("SET LOCAL search_path TO public")


def _use_schema(conn: _Connection, schema: str) -> None:
    """Make the connection find the tables of this city. It stays so until the connection is used for another one."""
    if conn.schema == schema:
        return
    conn.schema = None  # until it is certain
    conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
    if not conn.autocommit:
        conn.commit()
    conn.schema = schema


@contextmanager
def advisory_lock(lock_id: int) -> Iterator[bool]:
    """Try for a Postgres lock that only one process can hold, and say whether this one got it.

    It has its own connection, so holding it takes none from the pool, and closing that releases it.
    """
    with psycopg.connect(_pool_conninfo(), autocommit=True) as conn:
        row = conn.execute("SELECT pg_try_advisory_lock(%s)", (lock_id,)).fetchone()
        yield bool(row and row[0])


@contextmanager
def separate_connection() -> Iterator[Conn]:
    """A connection outside the pool, to the active city, for a note that must stay even if the caller's work is undone.

    It connects each time, so it is only for what rarely happens.
    """
    schema = get_current_tenant_schema()
    with Conn.connect(_pool_conninfo(), autocommit=True, connect_timeout=5, row_factory=named_rows) as conn:
        conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        yield conn


@dataclass
class _Held:
    """A connection in use. A background job copies this record from the request that starts it, but has its own thread."""

    conn: Conn
    schema: str
    thread: int
    in_use: bool = True


_held: ContextVar[_Held | None] = ContextVar("held_connection", default=None)


def _end_transaction(conn: Conn, *, failed: bool) -> None:
    """Save or undo what a piece of work left open."""
    lost = False
    try:
        if not conn.autocommit:
            tx_status = conn.info.transaction_status
            if failed or tx_status == psycopg.pq.TransactionStatus.INERROR:
                conn.rollback()
                lost = not failed
            elif tx_status == psycopg.pq.TransactionStatus.INTRANS:
                conn.commit()
    except Exception:
        logger.warning("Failed cleaning up transaction state; closing connection", exc_info=True)
        with suppress(Exception):
            conn.close()
        if not failed:
            raise  # a commit that failed must not look like a save
    if lost:
        raise FailedTransactionError  # nor may work that the database had already given up


class _TenantAwarePool:
    """Drop-in wrapper around ConnectionPool that applies the active tenant schema."""

    @contextmanager
    def reading(self) -> Iterator[Conn]:
        """For a short read that may run inside a ``with pool.connection()``: that connection, or else one of its own.

        Never wait for a second connection while holding one. When every connection is held by a request that
        does, none can finish, and all of them fail when the wait runs out.
        """
        held = _held.get()
        if (
            held and held.in_use and held.thread == threading.get_ident() and held.schema == get_current_tenant_schema()
            and not held.conn.closed and held.conn.info.transaction_status != psycopg.pq.TransactionStatus.INERROR
        ):
            yield held.conn
        else:
            with self.connection() as conn:
                yield conn

    @contextmanager
    def connection(self) -> Iterator[Conn]:
        """A connection for one piece of work. Do not call this while holding another: pass that one on, or see ``reading``."""
        with self._checked_out() as conn:
            before = _held.get()
            held = _Held(conn, get_current_tenant_schema(), threading.get_ident())
            _held.set(held)
            try:
                yield conn
            finally:
                held.in_use = False
                _held.set(before)

    @contextmanager
    def _checked_out(self) -> Iterator[Conn]:
        schema = get_current_tenant_schema()
        with _raw_pool.connection() as conn:
            _use_schema(conn, schema)
            exc_occurred = False
            try:
                yield conn
            except BaseException:
                exc_occurred = True
                raise
            finally:
                _end_transaction(conn, failed=exc_occurred)

    def get_stats(self) -> dict[str, int]:
        return _raw_pool.get_stats()

    def open(self, *args, **kwargs):
        return _raw_pool.open(*args, **kwargs)

    def close(self, *args, **kwargs):
        return _raw_pool.close(*args, **kwargs)


pool = _TenantAwarePool()


def wait_for_database(timeout_s: int = 60) -> None:
    """Wait for Postgres to come up (Swarm has no depends_on)."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            psycopg.connect(conninfo()).close()
            return
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(2)


@contextmanager
def read_only_connection() -> Iterator[Conn]:
    """A connection that refuses writes, for reading stored data before the pool opens.

    It uses the application's own login, as the pool does: reading a view runs the functions in it, and those must
    not run with full rights over the database server.
    """
    _prepare_app_role()
    connection: Conn = Conn.connect(_pool_conninfo(), row_factory=named_rows)
    with connection as conn:
        conn.read_only = True
        conn.execute("SET LOCAL statement_timeout = 0")  # a large city's tables may take a while to read
        yield conn


class RestrictedLoginError(RuntimeError):
    """The app's own database login cannot be prepared."""


def open_pool(timeout_s: int = 60) -> None:
    """Open the pool, waiting for Postgres to come up."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            try:
                _prepare_app_role()
            except psycopg.OperationalError:
                raise  # not up yet
            except psycopg.Error as exc:
                # Going on with the configured login would quietly run the site with full rights over the database server.
                raise RestrictedLoginError(
                    f"The restricted database login {APP_ROLE} could not be prepared: {exc.diag.message_primary or exc}. DocketHall did not start. "
                    "Fix the cause in the database. To run with the configured administrator login instead, set "
                    "POSTGRES_USE_APP_ROLE=false and start again."
                ) from exc
            _raw_pool.open(wait=True, timeout=5)
            return
        except RestrictedLoginError:
            raise
        except Exception:
            if time.monotonic() > deadline:
                raise
            time.sleep(2)
