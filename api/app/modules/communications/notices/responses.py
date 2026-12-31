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

from fastapi import HTTPException, Request, Response

from . import queries
from .models import NoticeResponseIn
from ....values.civic_time import city_timezone
from ....answers.csv_utils import MOST_ROWS, Downloaded, csv_download, csv_moment, rows_that_fit
from ....db import pool
from ....values.field_errors import require_contact
from ....messages.mail import send_notification_email
from .categories import require_notice_category
from ....limits.public_limits import client_key, may_email_staff
from ....limits.rate_limit import get_client_ip
from ....messages.receipts import send_receipt
from ....answers.paging import cut_page
from ....registry.notification_items import ActionItem, Bell
from ....db.rows import Row
from ....text.words import counted

_MAX_RESPONSES_PER_NOTICE = 500
# People at a library or a job center share one address, so this is far more than one person needs.
_MAX_RESPONSES_PER_CLIENT = 40
# Once a posting is full, a connection that sent fewer than this may still respond, so a flood does not close it to others.
_MAX_RESPONSES_PER_CLIENT_WHEN_FULL = 5


def _require_open(posting: Row | None) -> Row:
    if not posting or not posting["is_public_now"]:
        raise HTTPException(status_code=404, detail="Posting not found")
    require_notice_category(posting["category"])
    if posting["deadline_passed"]:
        raise HTTPException(status_code=400, detail="The response deadline for this posting has passed")
    if posting["category"] not in ("job", "bid"):
        raise HTTPException(status_code=400, detail="Responses are only enabled for job and bid postings")
    return posting


def submit(notice_id: int, body: NoticeResponseIn, *, request: Request) -> dict:
    name, email, phone = body.applicant_name, body.applicant_email, body.applicant_phone
    require_contact(email, phone, "applicant_email", "applicant_phone")
    with pool.connection() as conn, conn.transaction():
        posting = _require_open(queries.lock_posting(conn, notice_id))
        is_job = posting["category"] == "job"
        answer = {
            "notice_id": notice_id,
            "response_type": "job_application" if is_job else "bid_planholder",
            "applicant_name": name,
            "applicant_email": email,
            "applicant_phone": phone,
            "organization": body.organization.strip(),
            "cover_note": body.cover_note.strip(),
        }
        # Sent twice by mistake. The number they already have is the answer, and nobody is emailed again. A response
        # that differs in anything is kept, because saying that this person applied would tell it to whoever asks.
        if earlier := queries.same_response(conn, answer):
            return _receipt(earlier)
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
        row = queries.insert_response(conn, {**answer, "client_key": client})
        if may_email_staff(conn, request, "notices_responses"):
            send_notification_email(
                "notices_responses",
                f"New {'Job Application' if is_job else 'Bid Plan-Holder'}: {posting['title']}",
                f"Submitted by {name} ({email or phone}).",
                link_path=f"/app{_responses_link(notice_id)}",
                conn=conn,
                actor="",
            )
        what = "job application" if is_job else "plan-holder registration"
        held = send_receipt(
            conn,
            email,
            f"We received your {what} #{row['id']}",
            f"Hello,\n\nThe city received your {what} for: {posting['title']}. Its number is {row['id']}.\n\n"
            "You do not need to send it again. If you have questions, contact City Hall and give that number.",
            f"/#notices/{notice_id}",
            purpose="notice_response",
        )
    return _receipt(row) | ({"receipt_held_back": True} if held else {})


def _receipt(row: Row) -> dict:
    return {
        "id": row["id"],
        "notice_id": row["notice_id"],
        "response_type": row["response_type"],
        "applicant_name": row["applicant_name"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


def _responses_link(notice_id: int) -> str:
    """Where staff read who answered a bid or a job posting. Emails put "/app" before it; Action Items do not."""
    return f"#notices-manage?edit=responses-{notice_id}"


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
    zone = city_timezone()
    lines: list[list] = [["Number", "Name", "Email", "Phone", "Organization", "Note", "Submitted"]]
    for r in rows:
        lines.append([
            r["id"], r["applicant_name"], r["applicant_email"], r["applicant_phone"], r["organization"], r["cover_note"],
            csv_moment(r["created_at"], zone),
        ])
    return csv_download(f"notice-{notice_id}-responses.csv", lines, cut_short=cut, log=Downloaded(
        username, "notice.responses_export", "city_notices", str(notice_id), f"Exported {counted(len(rows), 'response')} as CSV",
    ))


def notice_response_items(bell: Bell) -> list[ActionItem]:
    """Recent job applications and plan holders, for the notification bell."""
    return [
        {
            "key": f"notice-resp-{r['id']}",
            "category": "notices",
            "badge": "Job Application" if r["response_type"] == "job_application" else "Bid Plan-Holder",
            "severity": "standard",
            "title": r["title"],
            "detail": f"Submitted by {r['applicant_name']}.",
            "route": _responses_link(r["notice_id"]),
            "created_at": r["created_at"].isoformat() if r["created_at"] else "",
        }
        for r in queries.recent_responses(bell)
    ]
