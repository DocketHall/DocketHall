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


"""How quickly records requests are answered, for the public performance page."""
from ...civic_time import CITY_TIMEZONE_SQL
from ...module_parts import PerformanceReport
from ...registry import is_feature_enabled
from ...rows import Conn, returned_row
from ..performance_groups import OTHER_GROUP, group_key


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
