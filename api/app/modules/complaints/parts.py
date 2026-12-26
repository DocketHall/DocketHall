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


"""What complaints add to the shared pages: transparency figures, deadlines, the bell and My Account."""
from collections.abc import Callable
from datetime import date, datetime
import re

from ...auth.roles import has_permission
from ...civic_time import CITY_TIMEZONE_SQL, CITY_TODAY_SQL
from . import queries
from .city_code import published_sections
from .notifications import complaint_items, work_order_items
from .schema import REQUEST_CATEGORIES, load_complaint_settings
from ...dates import saved_date
from ...module_parts import AccountItem, AccountPage, DeadlineRule, OpenCase, PerformanceReport
from ...notification_items import Bell, table_exists
from ...registry import is_feature_enabled
from ...rows import Conn, returned_row
from ...performance_groups import OTHER_GROUP, group_key

_SECTION_NUMBER_RE = re.compile(r"[0-9A-Za-z]{1,12}(?:[.\-:][0-9A-Za-z]{1,12}){1,6}")


def public_figures(conn: Conn) -> list[dict]:
    """Counts for the public transparency page. They name nobody."""
    ce = returned_row(conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status IN ('resolved','dismissed') "
        f"AND EXTRACT(YEAR FROM COALESCE(resolved_at, updated_at) AT TIME ZONE {CITY_TIMEZONE_SQL}) = EXTRACT(YEAR FROM {CITY_TODAY_SQL})"
    ))[0]
    return [{"label": "Code Cases Resolved (YTD)", "value": int(ce), "tab": "complaints"}]


def _code_section_groups(conn: Conn) -> tuple[list[str], list[str]]:
    """Map each code section typed on a complaint to a listed complaint type or a published section."""
    known = {group_key(p): p for p in load_complaint_settings(conn)["ordinance_presets"]}
    sections: dict[str, str] = {}
    for number, title in published_sections(conn):
        sections.setdefault(group_key(number), f"§ {number.strip()} — {title.strip()}")
    typed = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT TRIM(ordinance_section) FROM complaints WHERE TRIM(ordinance_section) <> ''"
        ).fetchall()
    ]
    labels = []
    for text in typed:
        label = known.get(group_key(text)) or sections.get(group_key(text))
        if not label:
            # Show the published title, never the rest of what was typed.
            label = next(
                (sections[group_key(n)] for n in _SECTION_NUMBER_RE.findall(text) if group_key(n) in sections),
                OTHER_GROUP,
            )
        labels.append(label)
    return typed, labels


def _request_groups(conn: Conn) -> tuple[list[str], list[str]]:
    """Map each category typed on a 311 request to one the public form offers."""
    known = {group_key(name): name for name in REQUEST_CATEGORIES}
    typed = [r[0] for r in conn.execute("SELECT DISTINCT TRIM(category) FROM public_works_orders").fetchall()]
    return typed, [known.get(group_key(text), OTHER_GROUP) for text in typed]


def _resolution_times(conn: Conn) -> tuple[list[dict], float | None]:
    """Code cases and 311 requests, and days to resolve, by kind. A cancelled 311 request is left out."""
    rows = conn.execute(
        "WITH cases AS ("
        "  SELECT CASE WHEN TRIM(ordinance_section) = '' THEN 'General 311 / Code' "
        "              ELSE COALESCE(grp.label, 'Other') END AS cat, "
        "         status IN ('resolved', 'dismissed') AS done, "
        "         COALESCE(resolved_at, updated_at) - created_at AS took "
        "  FROM complaints "
        "  LEFT JOIN unnest(%s::text[], %s::text[]) AS grp(typed, label) ON grp.typed = TRIM(ordinance_section) "
        "  UNION ALL "
        "  SELECT grp.label, status = 'completed', COALESCE(completed_at, updated_at) - created_at "
        "  FROM public_works_orders "
        "  JOIN unnest(%s::text[], %s::text[]) AS grp(typed, label) ON grp.typed = TRIM(category) "
        "  WHERE status <> 'cancelled' AND %s "
        ") "
        "SELECT cat, GROUPING(cat) = 1 AS overall, "
        "       COUNT(*) AS total, "
        "       COUNT(*) FILTER (WHERE done) AS resolved, "
        "       ROUND(AVG(EXTRACT(EPOCH FROM took) / 86400.0) FILTER (WHERE done)::numeric, 1) AS avg_days "
        "FROM cases GROUP BY GROUPING SETS ((cat), ()) ORDER BY 3 DESC, 1 ASC",
        (*_code_section_groups(conn), *_request_groups(conn), is_feature_enabled("complaints", "work_orders")),
    ).fetchall()
    out = []
    average = None
    for r in rows:
        days = float(r["avg_days"]) if r["avg_days"] is not None else None
        if r["overall"]:
            average = days
            continue
        out.append({
            "category": r["cat"],
            "total_cases": int(r["total"]),
            "resolved_cases": int(r["resolved"]),
            "avg_resolution_days": days,
        })
    return out, average


PERFORMANCE = PerformanceReport(
    key="complaints_by_category",
    summary_key="complaints_avg_resolution_days",
    no_summary=None,
    measure=_resolution_times,
    csv_label="311 & Code Enforcement",
    csv_row=lambda r: [r["category"], r["total_cases"], r["resolved_cases"], "", r["avg_resolution_days"]],
)


def _open_cases(conn: Conn, last_day: Callable[[datetime], date]) -> list[OpenCase]:
    """Cases not closed yet, each due on the first of its dates."""
    rows = conn.execute(
        "SELECT id, complaint_number, subject_property_address, ordinance_section, "
        "status, assigned_to, nov_compliance_deadline, reinspection_date, created_at "
        "FROM complaints "
        "WHERE status NOT IN ('resolved', 'dismissed') "
        "ORDER BY created_at ASC LIMIT 500"
    ).fetchall()
    cases = []
    for r in rows:
        own = (saved_date(r["nov_compliance_deadline"]), saved_date(r["reinspection_date"]))
        cases.append(OpenCase(
            id=r["id"],
            reference=r["complaint_number"],
            title=r["subject_property_address"] or "311 / Code Case",
            detail=r["ordinance_section"] or "Code / 311",
            status=r["status"],
            due=min([last_day(r["created_at"]), *(day for day in own if day)]),
            assigned_to=r["assigned_to"],
        ))
    return cases


DEADLINE = DeadlineRule(
    key="complaint_resolution",
    label="311 / Complaint Target Resolution",
    target_days=14,
    warning_days=3,
    permission="complaints.manage",
    link_hash="#complaints-manage",
    open_cases=_open_cases,
)


def action_items(bell: Bell) -> list[dict]:
    """Complaints and public works orders."""
    if bell.is_resident:
        return []
    items: list[dict] = []
    if table_exists(bell.cur, "complaints") and bell.shows("complaints_submitted", "complaints.manage"):
        items += complaint_items(bell.cur, has_permission(bell.user, "complaints.view_private"))
    if (
        table_exists(bell.cur, "public_works_orders")
        and is_feature_enabled("complaints", "work_orders")
        and bell.shows("complaints_work_order", "complaints.manage")
    ):
        items += work_order_items(bell.cur)
    return items


def account_complaints(page: AccountPage) -> list[dict]:
    """Complaints filed while signed in, or signed out with the email address the person has since verified."""
    c_rows = page.conn.execute(
        "SELECT id, complaint_number, ordinance_section, subject_property_address, status, created_at, updated_at "
        "FROM complaints WHERE complainant_user_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
        (page.user["id"], page.limit, page.offset),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "complaint_number": r["complaint_number"],
            "category": r["ordinance_section"] or "",
            "property_address": r["subject_property_address"] or "",
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in c_rows
    ]


def complaint_totals(complaints: list[dict]) -> dict[str, int]:
    return {
        "open_complaints": sum(1 for c in complaints if c["status"] not in ("closed", "resolved", "dismissed")),
        "total_complaints": len(complaints),
    }


def email_verified(conn: Conn, user_id: int) -> None:
    """Give them the complaints they filed before they had an account."""
    queries.claim_by_email(conn, user_id=user_id)


def account_orders(page: AccountPage) -> list[AccountItem]:
    """311 requests sent with the person's verified email address."""
    if not page.email:
        return []
    rows = page.conn.execute(
        "SELECT work_order_number, category, location, status FROM public_works_orders "
        "WHERE LOWER(TRIM(reporter_email)) = LOWER(%s) ORDER BY id DESC LIMIT %s",
        (page.email, page.limit),
    ).fetchall()
    return [
        AccountItem(
            f"311 request {r['work_order_number']}",
            " · ".join(part for part in (r["category"], r["location"]) if part),
            r["status"],
        )
        for r in rows
    ]
