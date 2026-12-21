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

from fastapi import APIRouter, Depends, Query
from psycopg import sql

from .auth import require_admin
from .db import pool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/audit", tags=["audit"])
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


def bootstrap() -> None:
    from .locks import AdvisoryLock

    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUDIT_SCHEMA,))
        conn.execute(SCHEMA)


def record_audit(
    actor_username: str,
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    summary: str = "",
    *,
    conn=None,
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


@router.get("")
def list_audit_log(
    q: str = Query("", max_length=120),
    target_type: str = Query("", max_length=64),
    limit: int = Query(200, ge=1, le=500),
    before_id: int = Query(0, ge=0, description="Only events older than this id (for paging)"),
    _: dict = Depends(require_admin),
):
    clauses = [sql.SQL("1=1")]
    params: list = []
    if target_type.strip():
        clauses.append(sql.SQL("target_type = %s"))
        params.append(target_type.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            sql.SQL(
                "(actor_username ILIKE %s OR action ILIKE %s OR target_type ILIKE %s OR target_id ILIKE %s OR summary ILIKE %s)"
            )
        )
        params.extend([like, like, like, like, like])
    if before_id:
        clauses.append(sql.SQL("id < %s"))
        params.append(before_id)
    where_sql = sql.SQL(" AND ").join(clauses)
    params.append(limit + 1)  # one extra row shows whether older events exist

    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT id, actor_username, action, target_type, target_id, summary, created_at "
                "FROM core_audit_log WHERE {} ORDER BY id DESC LIMIT %s"
            ).format(where_sql),
            params,
        ).fetchall()
        types = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT target_type FROM core_audit_log WHERE target_type <> '' ORDER BY target_type"
            ).fetchall()
        ]
    has_more = len(rows) > limit
    rows = rows[:limit]
    return {
        "target_types": types,
        "has_more": has_more,
        "items": [
            {
                "id": r[0],
                "actor_username": r[1],
                "action": r[2],
                "target_type": r[3],
                "target_id": r[4],
                "summary": r[5],
                "created_at": r[6].isoformat() if r[6] else None,
            }
            for r in rows
        ],
    }
