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

"""The answers people sent, for staff: reading, marking and exporting them."""
import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Response

from ....dates import date_and_time
from . import queries
from ....civic_time import city_timezone
from ....csv_utils import MOST_ROWS, Downloaded, csv_download, rows_that_fit
from ....db import pool
from ....paging import cut_page
from ....pdf.ua import esc, kv_table_html, render_pdf_ua
from ....notification_items import ActionItem, Bell
from ....rows import Row
from .models import SubmissionPatch
from .questions import answer_text, questions_on


def _answers_in(row: Row) -> dict[str, Any]:
    return dict(row["responses"]) if isinstance(row["responses"], dict) else {}


def _in_form_order(answers: dict[str, Any], questions: list[dict]) -> dict[str, Any]:
    """The database keeps answers in an order of its own. Answers to questions since removed come last."""
    asked = [q["key"] for q in questions if q["key"] in answers]
    return {key: answers[key] for key in [*asked, *(k for k in answers if k not in asked)]}


def page_of(form_id: int, response: Response, limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        rows = cut_page(response, queries.submissions_page(conn, form_id, limit + 1, offset), limit, offset)
        form = queries.title_and_fields(conn, form_id)
    questions = questions_on(form) if form else []  # harmless: a form that is gone has no answers to put in order
    return [
        {
            "id": r["id"],
            "form_id": r["form_id"],
            "submitter_name": r["submitter_name"],
            "submitter_email": r["submitter_email"],
            "submitter_phone": r["submitter_phone"],
            "responses": _in_form_order(_answers_in(r), questions),
            "status": r["status"],
            "staff_notes": r["staff_notes"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "forward_status": r["forward_status"],
        }
        for r in rows
    ]


def update(sub_id: int, body: SubmissionPatch) -> dict:
    notes = body.staff_notes.strip() if body.staff_notes is not None else None
    with pool.connection() as conn:
        row = queries.update_submission(conn, sub_id, body.status, notes)
        if not row:
            raise HTTPException(status_code=404, detail="Submission not found")
    return {"id": row["id"], "status": row["status"], "staff_notes": row["staff_notes"]}


def as_csv(form_id: int, username: str) -> Response:
    """The answers to a form as a spreadsheet."""
    with pool.connection() as conn:
        form = queries.title_and_fields(conn, form_id)
        if not form:
            raise HTTPException(status_code=404, detail="Form not found")
        rows, cut = rows_that_fit(queries.submissions_to_export(conn, form_id, MOST_ROWS + 1))
    questions = [q for q in questions_on(form) if isinstance(q, dict) and q.get("key")]
    lines: list[list] = [["ID", "Submitted", "Name", "Email", "Phone", "Status", *[q.get("label", q["key"]) for q in questions]]]
    for r in rows:
        answers = _answers_in(r)
        lines.append([
            r["id"], r["created_at"].isoformat() if r["created_at"] else "", r["submitter_name"], r["submitter_email"],
            r["submitter_phone"], r["status"], *[answer_text(answers.get(q["key"], "")) for q in questions],
        ])
    return csv_download(f"form-{form_id}-submissions.csv", lines, cut_short=cut, log=Downloaded(
        username, "form.submissions_export", "city_forms", str(form_id), f"Exported {len(rows)} submission(s) CSV for '{form['title']}'",
    ))


def _printed(answer: Any) -> str:
    if not isinstance(answer, dict):
        # Only a missing answer says so: 0 is an answer.
        return "No answer" if answer is None or answer == "" else str(answer)
    if "answer" in answer:
        said = str(answer.get("answer") or "").upper() or "No answer"
        return f"{said} — {answer.get('explanation') or ''}".strip(" —")
    return json.dumps(answer)


def _in_words(when: datetime, zone: ZoneInfo) -> str:
    """The moment by the clocks in the city."""
    return date_and_time(when.astimezone(zone))


def as_pdf(sub_id: int) -> tuple[bytes, str]:
    """One answer to print, and the title of its form."""
    with pool.connection() as conn:
        row = queries.submission_with_form(conn, sub_id)
        zone = city_timezone(conn)
    if not row:
        raise HTTPException(status_code=404, detail="Submission not found")
    answers = _answers_in(row)
    labels = {q["key"]: q.get("label") or q["key"] for q in questions_on(row) if isinstance(q, dict) and q.get("key")}
    meta_rows = [
        ("Submitter", row["submitter_name"] or "Anonymous"),
        ("Email", row["submitter_email"] or "Not given"),
        *([("Phone", row["submitter_phone"])] if row["submitter_phone"] else []),
        ("Submitted", _in_words(row["created_at"], zone) if row["created_at"] else "Not recorded"),
    ]
    # Questions in the order of the form, then answers to those it no longer has.
    ordered_keys = [k for k in labels if k in answers] + [k for k in answers if k not in labels]
    response_rows = [(str(labels.get(k, k.replace("_", " ").title())), _printed(answers[k])) for k in ordered_keys]
    body = (
        f"<h1>{esc(row['title'])}</h1>"
        f'<p class="meta">Submission #{sub_id} · Status: <strong>{esc(row['status'].replace('_', ' '))}</strong></p>'
        f"{kv_table_html(meta_rows, caption='Submission Details')}"
        "<h2>Submitted Responses</h2>"
        f"{kv_table_html(response_rows) if response_rows else '<p>No responses recorded.</p>'}"
    )
    pdf = render_pdf_ua(f"{row['title']} — Submission #{sub_id}", body)
    return pdf, row["title"]


def form_submission_items(bell: Bell) -> list[ActionItem]:
    """Unreviewed form submissions, for the notification bell."""
    return [
        {
            "key": f"form-sub-{r['id']}",
            "category": "forms",
            "badge": "Form Submission",
            "severity": "standard",
            "title": r["title"],
            "detail": f"Submitted by {(r['submitter_name'] or '').strip() or (r['submitter_email'] or '').strip() or 'resident'} — ready for review.",
            "route": f"#forms-manage/{r['form_id']}/submissions",
            "created_at": r["created_at"].isoformat() if r["created_at"] else "",
        }
        for r in queries.new_submissions(bell)
    ]
