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

"""Reading the audit log. Kept apart from audit.py so that writing an entry does not pull in sign-in."""
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from .auth.sessions import require_admin
from .db import pool

router = APIRouter(prefix="/api/audit", tags=["audit"])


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
