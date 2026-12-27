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

"""Job applications and plan holders: what people send in answer to a job or bid posting."""
import threading
import time

from fastapi import HTTPException, Request, Response

from . import queries
from .models import NoticeResponseIn
from ....csv_utils import MOST_ROWS, Downloaded, csv_download, rows_that_fit
from ....db import pool
from ....field_errors import field_error
from ....mail import send_notification_email
from .categories import require_notice_category
from ....public_limits import client_key
from ....rate_limit import get_client_ip
from ....paging import cut_page
from ....rows import Cursor, Row
from ....tenancy import get_current_tenant_slug

_MAX_RESPONSES_PER_NOTICE = 500
# People at a library or a job center share one address, so this is far more than one person needs.
_MAX_RESPONSES_PER_CLIENT = 40
# Once a posting is full, a connection that sent fewer than this may still respond, so a flood does not close it to others.
_MAX_RESPONSES_PER_CLIENT_WHEN_FULL = 5
_NOTIFY_COOLDOWN_SECONDS = 300.0
_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_NOTIFY_LOCK = threading.Lock()


def _should_notify(notice_id: int) -> bool:
    now = time.monotonic()
    key = (get_current_tenant_slug() or "default", notice_id)
    with _NOTIFY_LOCK:
        last = _NOTIFY_LAST.get(key)
        if last is not None and now - last < _NOTIFY_COOLDOWN_SECONDS:
            return False
        _NOTIFY_LAST[key] = now
        return True


def _require_open(posting: Row | None) -> Row:
    if not posting or not posting["is_published"] or not posting["is_due"] or not posting["unexpired"]:
        raise HTTPException(status_code=404, detail="Posting not found")
    require_notice_category(posting["category"])
    if posting["deadline_passed"]:
        raise HTTPException(status_code=400, detail="The response deadline for this posting has passed")
    if posting["category"] not in ("job", "bid"):
        raise HTTPException(status_code=400, detail="Responses are only enabled for job and bid postings")
    return posting


def submit(notice_id: int, body: NoticeResponseIn, *, request: Request) -> dict:
    name, email, phone = body.applicant_name.strip(), body.applicant_email.strip(), body.applicant_phone.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Your name is required")
    if not email and not phone:
        raise field_error(
            "Enter an email address or a phone number, so the city can reach you", "applicant_email", "applicant_phone"
        )
    with pool.connection() as conn, conn.transaction():
        posting = _require_open(queries.lock_posting(conn, notice_id))
        client = client_key(get_client_ip(request), f"notice-response:{notice_id}")
        from_client = queries.count_responses(conn, notice_id, client)
        is_full = queries.count_responses(conn, notice_id) >= _MAX_RESPONSES_PER_NOTICE
        if is_full and from_client >= _MAX_RESPONSES_PER_CLIENT_WHEN_FULL:
            raise HTTPException(status_code=409, detail="Response limit reached for this posting")
        if from_client >= _MAX_RESPONSES_PER_CLIENT:
            raise HTTPException(
                status_code=429,
                detail="Too many responses to this posting have come from this connection. Please contact the city to respond.",
            )
        is_job = posting["category"] == "job"
        row = queries.insert_response(conn, {
            "notice_id": notice_id,
            "response_type": "job_application" if is_job else "bid_planholder",
            "applicant_name": name,
            "applicant_email": email,
            "applicant_phone": phone,
            "organization": body.organization.strip(),
            "cover_note": body.cover_note.strip(),
            "client_key": client,
        })
        if _should_notify(notice_id):
            send_notification_email(
                "notices_responses",
                f"[DocketHall] New {'Job Application' if is_job else 'Bid Plan-Holder'}: {posting['title']}",
                f"Submitted by {name} ({email or phone}).",
                link_path=f"/app#notices-manage/{notice_id}",
                conn=conn,
            )
    return {
        "id": row["id"],
        "notice_id": row["notice_id"],
        "response_type": row["response_type"],
        "applicant_name": row["applicant_name"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


def page_of(notice_id: int, response: Response, limit: int, offset: int) -> dict:
    with pool.connection() as conn:
        rows = cut_page(response, queries.responses_page(conn, notice_id, limit + 1, offset), limit, offset)
    return {
        "items": [
            {
                "id": r["id"],
                "notice_id": r["notice_id"],
                "response_type": r["response_type"],
                "applicant_name": r["applicant_name"],
                "applicant_email": r["applicant_email"],
                "applicant_phone": r["applicant_phone"],
                "organization": r["organization"],
                "cover_note": r["cover_note"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ]
    }


def as_csv(notice_id: int, username: str) -> Response:
    """The responses to a posting as a spreadsheet."""
    with pool.connection() as conn:
        rows, cut = rows_that_fit(queries.responses_page(conn, notice_id, MOST_ROWS + 1, 0))
    lines: list[list] = [["Name", "Email", "Phone", "Organization", "Note", "Submitted"]]
    for r in rows:
        lines.append([
            r["applicant_name"], r["applicant_email"], r["applicant_phone"], r["organization"], r["cover_note"],
            r["created_at"].isoformat() if r["created_at"] else "",
        ])
    return csv_download(f"notice-{notice_id}-responses.csv", lines, cut_short=cut, log=Downloaded(
        username, "notice.responses_export", "city_notices", str(notice_id), f"Exported {len(rows)} response(s) as CSV",
    ))


def notice_response_items(cur: Cursor) -> list[dict]:
    """Recent job applications and plan holders, for the notification bell."""
    return [
        {
            "key": f"notice-resp-{r['id']}",
            "category": "notices",
            "badge": "Job Application" if r["response_type"] == "job_application" else "Bid Plan-Holder",
            "severity": "action",
            "title": r["title"],
            "detail": f"Submitted by {r['applicant_name']}.",
            "route": f"#notices-manage/{r['notice_id']}",
            "created_at": r["created_at"].isoformat() if r["created_at"] else "",
        }
        for r in queries.recent_responses(cur)
    ]
