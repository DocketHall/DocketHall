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

# Older entries saved a description where the category belongs. Their category is the start of the action,
# and the description is shown as the summary, so the category list is not one line for each of them.
# Generated utility bills were once saved as "municipal_bill"; they belong with the other bills.
_ENTRIES = sql.SQL(
    "(SELECT id, actor_username, action, target_id, created_at, "
    "CASE WHEN target_type = 'municipal_bill' THEN 'municipal_bills' "
    "WHEN target_type ~ '^[a-z0-9_.-]{0,64}$' THEN target_type ELSE split_part(action, '.', 1) END AS target_type, "
    "CASE WHEN target_type ~ '^[a-z0-9_.-]{0,64}$' OR summary <> '' THEN summary ELSE target_type END AS summary "
    "FROM core_audit_log) AS entries"
)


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
                "FROM {} WHERE {} ORDER BY id DESC LIMIT %s"
            ).format(_ENTRIES, where_sql),
            params,
        ).fetchall()
        types = [
            r[0]
            for r in conn.execute(
                sql.SQL("SELECT DISTINCT target_type FROM {} WHERE target_type <> '' ORDER BY target_type").format(_ENTRIES)
            ).fetchall()
        ]
    has_more = len(rows) > limit
    rows = rows[:limit]
    return {
        "target_types": types,
        "has_more": has_more,
        "items": [
            {
                "id": r["id"],
                "actor_username": r["actor_username"],
                "action": r["action"],
                "target_type": r["target_type"],
                "target_id": r["target_id"],
                "summary": r["summary"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ],
    }
