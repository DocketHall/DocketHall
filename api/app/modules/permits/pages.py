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


"""What permits add to the shared pages: search, transparency figures, deadlines, the bell and My Account."""
from collections.abc import Callable
from datetime import date, datetime

from ...values.dates import day_text
from ...auth.roles import has_permission
from ...auth.sessions import in_person
from ...values.civic_time import CITY_TIMEZONE_SQL, CITY_TODAY_SQL, city_timezone, city_today
from ...registry.module_parts import AccountPage, DeadlineRule, OpenCase, PerformanceReport
from ...values.money import format_cents
from ...registry.notification_items import ActionItem, Bell, table_exists
from ...registry import is_feature_enabled
from ...db.rows import Conn, returned_row
from .inspections.visit_rules import STATES_TO_COME, visit_state
from ...text.search_words import each_word
from .fees.totals import fee_totals_by_permit
from .catalog.decision_deadline import HAS_DEADLINE_SQL, decide_by, type_days
from .access import SUBMITTED_AT
from .notifications import (
    DECISION_RULE,
    as_built_items,
    decision_items,
    pending_contractor_items,
    permit_feedback_items,
    resident_permit_items,
    routed_step_items,
    submitted_permit_items,
    unassigned_inspection_items,
    unassigned_review_items,
)
from .schema import FINISHED_PERMIT_STATUSES, UNDECIDED_PERMIT_STATUSES
from .fees.totals import ListedFee
from .fees.value_fees import catalog_price
from .applications.whose_permit import OWN_ADDRESS_SQL, link_counter_applications
from .links import staff_permit_link


def search(conn: Conn, words: str) -> list[dict]:
    """Permit types and uses open for application."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT u.id, t.name AS type_name, u.name AS use_name, u.fee_amount_cents, u.fee_is_yearly, u.fee_note, u.fee_formula, u.upfront_fee_cents, u.requires_plans, "
        "t.pricing_mode, t.base_fee_cents, t.state_surcharge_cents FROM permit_uses u "
        "JOIN permit_types t ON t.id = u.permit_type_id "
        "WHERE t.is_active = TRUE AND u.is_active = TRUE AND concat_ws(' ', t.name, u.name) ILIKE ALL(%s) "
        "ORDER BY t.sort_order ASC, u.sort_order ASC LIMIT 6",
        (each_word(words),),
    ).fetchall():
        price = catalog_price(conn, r, r, None)
        # What applying costs, or else what the city says about the fee.
        fee = format_cents(price.total_cents) if price.base_cents else r["fee_formula"] or ListedFee.of(r).in_words(r["fee_note"])
        results.append({
            "module_id": "permits",
            "module_label": "Permit",
            "title": f"{r['type_name']} — {r['use_name']}",
            "subtitle": f"Fee: {fee}" if fee else "Apply online",
            "tab": "permits",
            "slug": str(r["id"]),
        })
    return results


def public_figures(conn: Conn) -> list[dict]:
    """Counts for the public transparency page. They name nobody."""
    p_sub = returned_row(conn.execute(
        f"SELECT COUNT(*) FROM permits WHERE EXTRACT(YEAR FROM created_at AT TIME ZONE {CITY_TIMEZONE_SQL}) = EXTRACT(YEAR FROM {CITY_TODAY_SQL})"
    ))[0]
    p_iss = returned_row(conn.execute(
        "SELECT COUNT(*) FROM permits WHERE status IN ('issued','closed') "
        f"AND EXTRACT(YEAR FROM COALESCE(issued_at, created_at) AT TIME ZONE {CITY_TIMEZONE_SQL}) = EXTRACT(YEAR FROM {CITY_TODAY_SQL})"
    ))[0]
    return [
        {"label": "Permits Issued (YTD)", "value": int(p_iss), "tab": "permits"},
        {"label": "Permit Applications (YTD)", "value": int(p_sub), "tab": "permits"},
    ]


def payment_page(conn: Conn) -> str:
    """Where permit fees are paid online, from the permit settings."""
    if not table_exists(conn.cursor(), "permit_portal_settings"):
        return ""
    row = conn.execute("SELECT payment_url FROM permit_portal_settings WHERE id = 1").fetchone()
    return str(row[0] or "").strip() if row else ""


def email_verified(conn: Conn, user_id: int) -> None:
    """Give them the permits staff entered for them at the counter."""
    link_counter_applications(conn, user_id=user_id)


def _turnaround(conn: Conn) -> tuple[list[dict], float | None]:
    """Applications and days to decide, by type of permit."""
    rows = conn.execute(
        "SELECT COALESCE(NULLIF(TRIM(permit_type_name), ''), 'General Permit') AS ptype, "
        "       COUNT(*) AS total, "
        "       COUNT(*) FILTER (WHERE status IN ('approved', 'issued', 'closed')) AS issued, "
        "       ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(issued_at, closed_at, updated_at) - created_at)) / 86400.0) "
        "             FILTER (WHERE status IN ('approved', 'issued', 'closed'))::numeric, 1) AS avg_days "
        "FROM permits "
        "GROUP BY 1 ORDER BY 2 DESC, 1 ASC"
    ).fetchall()
    out = []
    for r in rows:
        out.append({
            "permit_type": r["ptype"],
            "total_applications": int(r["total"]),
            "issued_count": int(r["issued"]),
            "avg_turnaround_days": float(r["avg_days"]) if r["avg_days"] is not None else None,
        })
    ov = conn.execute(
        "SELECT ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(issued_at, closed_at, updated_at) - created_at)) / 86400.0)::numeric, 1) "
        "FROM permits WHERE status IN ('approved', 'issued', 'closed')"
    ).fetchone()
    return out, float(ov[0]) if ov and ov[0] is not None else None


PERFORMANCE = PerformanceReport(
    key="permits_by_type",
    summary_key="permits_avg_turnaround_days",
    no_summary=None,
    measure=_turnaround,
    csv_label="Permit Turnaround",
    csv_row=lambda r: [r["permit_type"], r["total_applications"], r["issued_count"], "", r["avg_turnaround_days"]],
)


def _open_reviews(conn: Conn, last_day: Callable[[datetime], date]) -> list[OpenCase]:
    """Applications waiting for a decision. The days count from the last change."""
    rows = conn.execute(
        "SELECT id, permit_number, property_address, permit_type_name, status, "
        "COALESCE(updated_at, created_at) AS touched_at "
        "FROM permits "
        "WHERE status = ANY(%s) "
        "ORDER BY COALESCE(updated_at, created_at) ASC LIMIT 500",
        (list(UNDECIDED_PERMIT_STATUSES),),
    ).fetchall()
    return [
        OpenCase(
            id=r["id"],
            reference=r["permit_number"],
            title=r["property_address"] or "Permit Application",
            detail=r["permit_type_name"] or "Permit Review",
            status=r["status"],
            due=last_day(r["touched_at"]),
            status_kind="permit_status",
        )
        for r in rows
    ]


DEADLINE = DeadlineRule(
    key="permit_review",
    label="Permit Review Stalled Threshold",
    target_days=14,
    warning_days=3,
    permission="permits.manage",
    link_to=staff_permit_link,
    open_cases=_open_reviews,
)


def _open_decisions(conn: Conn, _last_day: Callable[[datetime], date]) -> list[OpenCase]:
    """Applications with a deadline to decide, soonest first. Each has its own, from its type or its own number of days."""
    zone, today = city_timezone(conn), city_today(conn)
    rows = conn.execute(
        "SELECT permits.id, permits.permit_number, permits.property_address, permits.permit_type_name, permits.status, "
        f"permits.assigned_to, permits.planning_data, t.decision_days, t.decision_days_extended, {SUBMITTED_AT} "
        "FROM permits LEFT JOIN permit_types t ON t.id = permits.permit_type_id "
        f"WHERE permits.status = ANY(%s) AND {HAS_DEADLINE_SQL}",
        (list(UNDECIDED_PERMIT_STATUSES),),
    ).fetchall()
    cases = [
        OpenCase(
            id=r["id"], reference=r["permit_number"], title=r["property_address"] or "Permit Application",
            detail=r["permit_type_name"] or "Permit Decision", status=r["status"], status_kind="permit_status",
            assigned_to=r["assigned_to"], due=due,
        )
        for r in rows if (due := decide_by(r, type_days(r), today, zone))
    ]
    return sorted(cases, key=lambda case: (case.due, case.id))[:500]


DECISION_DEADLINE = DeadlineRule(
    key=DECISION_RULE,
    label="Permit Decision Deadline",
    target_days=60,
    warning_days=14,
    permission="permits.manage",
    link_to=staff_permit_link,
    open_cases=_open_decisions,
    days_set_in="Set the days on each permit category, under Permit Preferences.",
)


def action_items(bell: Bell) -> list[ActionItem]:
    """A person's own permits, steps routed to them, and the clerk queue."""
    if not table_exists(bell.cur, "permits"):
        return []
    can_manage = has_permission(bell.user, "permits.manage")
    has_messages = table_exists(bell.cur, "permit_messages")
    items: list[ActionItem] = []
    # A token learns of its owner's own permits only when it may track them.
    own = in_person(bell.user) or has_permission(bell.user, "permits.submit")
    if own and (bell.is_resident or not can_manage):
        items += resident_permit_items(bell, has_messages)
    if bell.is_resident:
        return items
    if can_manage and table_exists(bell.cur, "permit_workflow_steps"):
        items += routed_step_items(bell)
    if bell.shows("permits_submitted", "permits.manage"):
        items += decision_items(bell)
        items += submitted_permit_items(bell)
        # Not again those listed above for the person's department.
        listed = {item["route"] for item in items}
        items += [item for item in unassigned_review_items(bell) if item["route"] not in listed]
        items += pending_contractor_items(bell)
    if bell.shows("permits_updated", "permits.manage"):
        items += as_built_items(bell)
        if is_feature_enabled("permits", "inspections"):
            items += unassigned_inspection_items(bell)
        if has_messages:
            items += permit_feedback_items(bell)
    return items


# Not the permits that staff entered for somebody else.
_OWN_PERMITS = (
    "FROM permits p JOIN users u ON u.id = p.applicant_user_id {} "
    f"WHERE p.applicant_user_id = %s AND (NOT %s OR {OWN_ADDRESS_SQL}) "
)


def account_permits(page: AccountPage) -> list[dict]:
    """The person's own permit applications."""
    p_rows = page.conn.execute(
        "SELECT p.id, p.permit_number, p.permit_type_name, p.permit_use_name, p.property_address, "
        "p.status, p.fee_amount_cents, p.payment_status, p.created_at, p.updated_at "
        + _OWN_PERMITS.format("") +
        "ORDER BY p.created_at DESC, p.id DESC LIMIT %s OFFSET %s",
        (page.user["id"], has_permission(page.user, "permits.manage"), page.limit, page.offset),
    ).fetchall()
    totals = fee_totals_by_permit(page.conn, p_rows)
    return [
        {
            "id": r["id"],
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "permit_use_name": r["permit_use_name"],
            "property_address": r["property_address"],
            "status": r["status"],
            "fee_amount": format_cents(r["fee_amount_cents"]),
            "payment_status": r["payment_status"] or "unpaid",
            "fee_summary": {key: totals[r["id"]][key] for key in ("fees_assessed_cents", "balance_due_cents")},
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in p_rows
    ]


def account_inspections(page: AccountPage) -> list[dict]:
    """Inspections on the person's own permits."""
    i_rows = page.conn.execute(
        "SELECT i.id, i.permit_id, p.permit_number, p.property_address, i.inspection_type, "
        "i.scheduled_date, i.requested_window, i.result, i.inspector, i.awaiting_confirmation "
        + _OWN_PERMITS.format("JOIN permit_inspections i ON i.permit_id = p.id") +
        "ORDER BY i.scheduled_date DESC NULLS LAST, i.id DESC LIMIT %s OFFSET %s",
        (page.user["id"], has_permission(page.user, "permits.manage"), page.limit, page.offset),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "permit_id": r["permit_id"],
            "permit_number": r["permit_number"],
            "property_address": r["property_address"] or "",
            "inspection_type": r["inspection_type"],
            "scheduled_date": day_text(r["scheduled_date"]),
            "scheduled_time": r["requested_window"] or "",
            "status": visit_state(r),
            "inspector_name": r["inspector"] or "",
        }
        for r in i_rows
    ]


def permit_totals(permits: list[dict]) -> dict[str, int]:
    return {
        "open_permits": sum(1 for p in permits if p["status"] not in FINISHED_PERMIT_STATUSES),
        "total_permits": len(permits),
    }


def inspection_totals(inspections: list[dict]) -> dict[str, int]:
    today = city_today().isoformat()
    return {
        "upcoming_inspections": sum(
            1 for i in inspections
            if i["status"] in STATES_TO_COME and (not i["scheduled_date"] or i["scheduled_date"] >= today)
        ),
    }
