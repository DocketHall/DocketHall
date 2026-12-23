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


"""What records add to the shared pages: search, transparency figures, the bell and My Account."""
from datetime import date
import logging

from ..civic_time import CITY_TIMEZONE_SQL, CITY_TODAY_SQL, city_today
from ..module_parts import AccountPage, PerformanceReport
from ..notification_items import Bell, snippet, table_exists
from ..registry import is_feature_enabled
from ..rows import Conn, Cursor, returned_row
from .performance_groups import OTHER_GROUP, group_key

logger = logging.getLogger(__name__)


def search(conn: Conn, like: str) -> list[dict]:
    """Public records that have not expired."""
    results: list[dict] = []
    today = city_today(conn)
    added = 0
    for r in conn.execute(
        "SELECT title, category, doc_number, expiration_date, auto_unpublish_on_expire "
        "FROM repository_documents WHERE is_public = TRUE "
        "AND (title ILIKE %s OR tags ILIKE %s OR doc_number ILIKE %s) "
        "ORDER BY id DESC LIMIT 12",
        (like, like, like),
    ).fetchall():
        if r["auto_unpublish_on_expire"] and r["expiration_date"]:
            try:
                if date.fromisoformat(r["expiration_date"]) < today:
                    continue
            except ValueError:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
                continue
        results.append({
            "module_id": "records",
            "module_label": "Public Record",
            "title": r["title"],
            "subtitle": " · ".join(x for x in (r["category"], r["doc_number"]) if x),
            "tab": "records",
        })
        added += 1
        if added >= 6:
            break
    return results


def public_figures(conn: Conn) -> list[dict]:
    """Counts for the public transparency page. They name nobody."""
    rc = returned_row(conn.execute(
        "SELECT COUNT(*) FROM repository_documents "
        f"WHERE is_public = TRUE AND NOT (auto_unpublish_on_expire = TRUE AND expiration_date <> '' AND expiration_date < {CITY_TODAY_SQL}::text)"
    ))[0]
    return [{"label": "Published Public Records", "value": int(rc), "tab": "records"}]


def _directory_departments(conn: Conn) -> list[str]:
    """The departments in the public staff directory. This is all that records read from it."""
    if not returned_row(conn.execute("SELECT to_regclass('city_directory_entries')"))[0]:
        return []
    rows = conn.execute(
        "SELECT DISTINCT department FROM city_directory_entries WHERE is_public = TRUE AND TRIM(department) <> ''"
    ).fetchall()
    return [r[0].strip() for r in rows]


def _known_departments(conn: Conn) -> dict[str, str]:
    """Department names the city itself publishes, keyed for case-insensitive matching."""
    known: dict[str, str] = {}
    for name in ["City Clerk", *_directory_departments(conn)]:
        known.setdefault(group_key(name), name)
    return known


def _department_groups(conn: Conn) -> tuple[list[str], list[str]]:
    """Map each department typed on a records request to a name that is safe to publish."""
    known = _known_departments(conn)
    typed = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT TRIM(department) FROM public_records_requests WHERE TRIM(department) <> ''"
        ).fetchall()
    ]
    return typed, [known.get(group_key(t), OTHER_GROUP) for t in typed]


_NO_REQUESTS = {
    "total_requests": 0,
    "fulfilled_count": 0,
    "on_time_count": 0,
    "compliance_rate_pct": None,
    "avg_fulfillment_days": None,
}


def _request_times(conn: Conn) -> tuple[list[dict], dict]:
    """Records requests answered, and answered on time, by department."""
    if not is_feature_enabled("records", "foia_requests"):
        return [], _NO_REQUESTS
    rows = conn.execute(
        "SELECT CASE WHEN TRIM(department) = '' THEN 'City Clerk' ELSE COALESCE(grp.label, 'Other') END AS dept, "
        "       COUNT(*) AS total, "
        "       COUNT(*) FILTER (WHERE status IN ('fulfilled', 'closed', 'ready')) AS fulfilled, "
        "       COUNT(*) FILTER (WHERE status IN ('fulfilled', 'closed', 'ready') "
        "             AND (due_date = '' OR (due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' "
        "                  AND (COALESCE(fulfilled_at, updated_at) AT TIME ZONE " + CITY_TIMEZONE_SQL + ")::date <= (CASE WHEN due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN due_date::date END)))) AS on_time, "
        "       ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(fulfilled_at, updated_at) - created_at)) / 86400.0) "
        "             FILTER (WHERE status IN ('fulfilled', 'closed', 'ready'))::numeric, 1) AS avg_days "
        "FROM public_records_requests "
        "LEFT JOIN unnest(%s::text[], %s::text[]) AS grp(typed, label) ON grp.typed = TRIM(department) "
        "GROUP BY 1 ORDER BY 2 DESC, 1 ASC",
        _department_groups(conn),
    ).fetchall()
    out = []
    tot_req = 0
    tot_ful = 0
    tot_on = 0
    for r in rows:
        t_c, f_c, o_c = int(r["total"]), int(r["fulfilled"]), int(r["on_time"])
        tot_req += t_c
        tot_ful += f_c
        tot_on += o_c
        out.append({
            "department": r["dept"],
            "total_requests": t_c,
            "fulfilled_count": f_c,
            "on_time_count": o_c,
            "compliance_rate_pct": round((o_c / f_c) * 100, 1) if f_c > 0 else None,
            "avg_fulfillment_days": float(r["avg_days"]) if r["avg_days"] is not None else None,
        })
    ov_f = conn.execute(
        "SELECT ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(fulfilled_at, updated_at) - created_at)) / 86400.0)::numeric, 1) "
        "FROM public_records_requests WHERE status IN ('fulfilled', 'closed', 'ready')"
    ).fetchone()
    return out, {
        "total_requests": tot_req,
        "fulfilled_count": tot_ful,
        "on_time_count": tot_on,
        "compliance_rate_pct": round((tot_on / tot_ful) * 100, 1) if tot_ful > 0 else None,
        "avg_fulfillment_days": float(ov_f[0]) if ov_f and ov_f[0] is not None else None,
    }


def _csv_row(r: dict) -> list:
    rate = r["compliance_rate_pct"]
    return [
        r["department"], r["total_requests"], r["fulfilled_count"], "" if rate is None else f"{rate}%", r["avg_fulfillment_days"],
    ]


PERFORMANCE = PerformanceReport(
    key="foia_by_department",
    summary_key="foia",
    no_summary=_NO_REQUESTS,
    measure=_request_times,
    csv_label="FOIA Compliance",
    csv_row=_csv_row,
)


def _new_request_items(cur: Cursor) -> list[dict]:
    """New records requests, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, request_number, subject, requester_name, created_at
        FROM public_records_requests
        WHERE status = 'submitted'
        ORDER BY id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        req_id, req_num, subj = r["id"], r["request_number"], r["subject"]
        req_name, created_at = r["requester_name"], r["created_at"]
        items.append({
            "key": f"foia-{req_id}",
            "category": "records",
            "badge": "FOIA Request",
            "severity": "urgent",
            "title": f"{req_num} · {snippet(subj, 60)}",
            "detail": f"Submitted by {req_name} — awaiting review.",
            "route": "#records-repo/foia",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def action_items(bell: Bell) -> list[dict]:
    """Records requests."""
    if (
        not bell.is_resident
        and table_exists(bell.cur, "public_records_requests")
        and is_feature_enabled("records", "foia_requests")
        and bell.shows("records_foia", "records.manage")
    ):
        return _new_request_items(bell.cur)
    return []


def account_requests(page: AccountPage) -> list[dict]:
    """Records requests made with this address."""
    if not page.email or not is_feature_enabled("records", "foia_requests"):
        return []
    rr_rows = page.conn.execute(
        "SELECT id, request_number, subject, department, status, due_date, "
        "fee_estimate, fulfillment_filename, created_at, updated_at "
        "FROM public_records_requests WHERE LOWER(requester_email) = LOWER(%s) "
        "ORDER BY id DESC LIMIT %s OFFSET %s",
        (page.email, page.limit, page.offset),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "request_number": r["request_number"],
            "subject": r["subject"],
            "department": r["department"],
            "status": r["status"],
            "due_date": r["due_date"] or "",
            "fee_estimate": r["fee_estimate"] or "",
            "fulfillment_filename": r["fulfillment_filename"] or "",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in rr_rows
    ]


def account_counts(lists: dict[str, list[dict]]) -> dict[str, int]:
    return {"records_requests": len(lists["records_requests"])}
