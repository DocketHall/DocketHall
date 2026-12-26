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

from ...civic_time import CITY_TODAY_SQL, city_today
from ...module_parts import AccountPage
from ...notification_items import Bell, snippet, table_exists
from ...registry import is_feature_enabled
from ...rows import Conn, Cursor, returned_row
from ...search_words import each_word

logger = logging.getLogger(__name__)


def search(conn: Conn, like: str) -> list[dict]:
    """Public records that have not expired."""
    results: list[dict] = []
    today = city_today(conn)
    added = 0
    for r in conn.execute(
        "SELECT title, category, doc_number, expiration_date, auto_unpublish_on_expire "
        "FROM repository_documents WHERE is_public = TRUE "
        "AND concat_ws(' ', title, tags, doc_number) ILIKE ALL(%s) "
        "ORDER BY id DESC LIMIT 12",
        (each_word(like),),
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
            "detail": f"Submitted by {req_name or 'someone who gave no name'} — awaiting review.",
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


def request_totals(requests: list[dict]) -> dict[str, int]:
    return {"records_requests": len(requests)}
