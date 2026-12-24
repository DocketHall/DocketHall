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

"""Platform-wide administration and compliance audit log."""
import logging
import re

from .db import pool
from .locks import AdvisoryLock
from . import migrations
from .rows import Conn

logger = logging.getLogger(__name__)

_TARGET_TYPE_RE = re.compile(r"^[a-z0-9_.-]{1,64}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS core_audit_log (
    id              BIGSERIAL PRIMARY KEY,
    actor_username  TEXT NOT NULL DEFAULT '',
    action          TEXT NOT NULL,
    target_type     TEXT NOT NULL DEFAULT '',
    target_id       TEXT NOT NULL DEFAULT '',
    summary         TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS core_audit_created_idx ON core_audit_log(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS core_audit_target_idx ON core_audit_log(target_type, id DESC);
"""

TABLES = """
CREATE TABLE core_audit_log (
    id             BIGSERIAL PRIMARY KEY,
    actor_username TEXT NOT NULL DEFAULT '',
    action         TEXT NOT NULL,
    target_type    TEXT NOT NULL DEFAULT '',
    target_id      TEXT NOT NULL DEFAULT '',
    summary        TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX core_audit_created_idx ON core_audit_log (created_at DESC, id DESC);
CREATE INDEX core_audit_target_idx ON core_audit_log (target_type, id DESC);
CREATE INDEX idx_core_audit_log_created_at ON core_audit_log (created_at DESC);
"""


def bootstrap() -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUDIT_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)


def record_audit(
    actor_username: str,
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    summary: str = "",
    *,
    conn: Conn | None = None,
) -> None:
    """Best-effort audit log insert; never breaks the caller mutation."""
    try:
        clean_actor = (actor_username or "").strip()
        clean_action = (action or "").strip()
        clean_target_type = (target_type or "").strip()
        clean_target_id = str(target_id).strip() if target_id is not None else ""
        clean_summary = (summary or "").strip()

        # Normalize legacy 3-argument callers that pass a free-form summary as target_type.
        if (
            not clean_summary
            and not clean_target_id
            and clean_target_type
            and not _TARGET_TYPE_RE.match(clean_target_type)
        ):
            clean_summary = clean_target_type
            derived = clean_action.split(".", 1)[0].strip().lower()
            clean_target_type = derived if _TARGET_TYPE_RE.match(derived) else ""

        params = (
            clean_actor,
            clean_action,
            clean_target_type,
            clean_target_id,
            clean_summary,
        )
        sql_stmt = (
            "INSERT INTO core_audit_log (actor_username, action, target_type, target_id, summary) "
            "VALUES (%s, %s, %s, %s, %s)"
        )
        if conn is not None:
            conn.execute(sql_stmt, params)
        else:
            with pool.connection() as c:
                c.execute(sql_stmt, params)
    except Exception:
        logger.warning("audit insert failed", exc_info=True)


def delete_old_entries(conn: Conn, years: int) -> int:
    """Delete entries older than the city's retention period. Returns how many."""
    return conn.execute(
        "DELETE FROM core_audit_log WHERE created_at < now() - make_interval(years => %s)", (years,)
    ).rowcount or 0
