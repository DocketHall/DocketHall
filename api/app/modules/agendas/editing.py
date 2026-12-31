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

"""What staff change on an agenda itself: its details, category, publishing time, recording and minutes.

Once an agenda is final the public has seen it, so a change to its details is marked and logged, and only an
administrator can reopen it. Only an administrator changes minutes that are approved.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import NamedTuple

from fastapi import HTTPException

from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...auth.sessions import is_full_admin
from ...values.civic_time import city_now, city_today, clock_in_words
from ...values.dates import in_words, parse_optional_timestamp
from ...db import pool
from ...values.field_errors import field_error
from ...pdf_accessibility import companions as pdf_companions
from ...db.rows import Conn, Row, require_row
from ...saving.writes import NOW
from . import queries
from .captions import ask_to_drop_captions
from .finality import final_category_names, is_final, is_public, means_final, named_finalized, require_minutes_unlocked
from .helpers import (
    load_preferences, log_agenda_event, media_row, media_text_problem, require_document_accessibility,
    require_image_descriptions, validate_media,
)
from .models import AgendaPatch
from .publishing import ask_to_publish, finalize_agenda, require_meeting_date, withdraw_agenda
from .services import ask_about_meeting_day, loaded_agenda, rental_warning, require_clock_time, require_configured_body


@dataclass(frozen=True)
class _CategoryChange:
    """`status` is None when the category was not sent, and "" for no category."""
    status: str | None
    was_final: bool
    is_final: bool
    was_public: bool

    @property
    def finalizes(self) -> bool:
        """Also for an agenda that was closed to changes but not public: under this name residents can read it."""
        return self.is_final and (not self.was_final or (named_finalized(self.status) and not self.was_public))

    @property
    def reopens(self) -> bool:
        return self.was_final and self.status is not None and not self.is_final

    @property
    def stays_final(self) -> bool:
        return self.was_final and not self.reopens and not self.finalizes


class _Recording(NamedTuple):
    url: str
    kind: str
    transcript: str
    confirmed: bool

    @property
    def problem(self) -> str:
        """Why it is not ready for the public, or ""."""
        return media_text_problem(*self)


class _Details(NamedTuple):
    """What is printed at the top of the agenda and the minutes."""
    title: str
    body: str
    meeting_date: date | None
    meeting_time: str


_DETAIL_LABELS = ("title", "governing body", "meeting date", "meeting time")  # In the order of _Details.


def _stripped(text: str | None) -> str | None:
    return None if text is None else text.strip()


def _sent(**columns) -> dict:
    """The columns whose value was in the request."""
    return {column: value for column, value in columns.items() if value is not None}


def _check_category(conn: Conn, prev: Row, body: AgendaPatch) -> _CategoryChange:
    """Refuse a governing body or category that the city has not set up, and say what the change of category means."""
    # The settings are read only when one of the two was sent.
    prefs = load_preferences(conn) if (body.body is not None or body.status is not None) else {"categories": []}
    governing_body, status = _stripped(body.body), _stripped(body.status)
    # An agenda may keep a body that has since been removed from the preferences.
    if governing_body is not None and governing_body != prev["body"]:
        require_configured_body(prefs, governing_body)
    if status and status not in [c["name"] for c in prefs["categories"]]:
        raise HTTPException(status_code=400, detail="Category must be one of the configured agenda categories")
    return _CategoryChange(
        status, was_final=is_final(conn, prev), is_final=means_final(status, final_category_names(conn)),
        was_public=is_public(prev),
    )


def _require_approved_minutes_unchanged(prev: Row, body: AgendaPatch, user: dict) -> None:
    if body.minutes_status is not None and body.minutes_status != "approved":
        require_minutes_unlocked(prev, user, "revert")
    if body.minutes_notes is not None or body.minutes_attendance is not None:
        require_minutes_unlocked(prev, user)


def _require_meeting_held(conn: Conn, day: date | None) -> None:
    """Minutes say what a meeting did, so there is nothing to approve before its day."""
    if day and day > city_today(conn):
        raise field_error(
            f"This meeting is on {in_words(day)}. Its minutes can be approved once it has taken place.", "minutes_status"
        )


def _recording_changes(body: AgendaPatch, before: _Recording, url: str | None, kind: str | None) -> dict:
    changes = _sent(
        media_url=url, media_type=kind, media_transcript=_stripped(body.media_transcript),
        media_captions_confirmed=body.media_captions_confirmed,
    )
    if url is not None and url != before.url:
        changes.setdefault("media_captions_confirmed", False)  # A confirmation covers one recording only.
        if before.url:
            # Caption timings belong to the old recording.
            changes.update(media_captions_vtt="", media_captions_name="")
    return changes


def _minutes_changes(body: AgendaPatch) -> dict:
    return _sent(
        minutes_attendance=_stripped(body.minutes_attendance), minutes_notes=_stripped(body.minutes_notes),
        minutes_status=body.minutes_status,
    )


def _publish_time(text: str) -> datetime | None:
    """Blank text cancels the schedule."""
    return parse_optional_timestamp(text, "scheduled_publish_at must be an ISO-8601 date/time")


def _schedule_changes(conn: Conn, prev: Row, body: AgendaPatch, user: dict) -> tuple[dict, list[tuple[int, str]]]:
    if body.scheduled_publish_at is None:
        return {}, []
    when = _publish_time(body.scheduled_publish_at)
    overrides: list[tuple[int, str]] = []
    if when is not None:
        if when < city_now(conn) and when != prev["scheduled_publish_at"]:
            raise field_error("That time has passed. Choose a later one, or publish the agenda now.", "scheduled_publish_at")
        require_image_descriptions(conn, prev["id"])
        overrides = require_document_accessibility(conn, prev["id"], user)
    return {"scheduled_publish_at": when}, overrides


def _new_details(before: _Details, body: AgendaPatch) -> _Details:
    """The details as they will be."""
    governing_body, meeting_time = _stripped(body.body), _stripped(body.meeting_time)
    return _Details(
        title=body.title or before.title,
        body=before.body if governing_body is None else governing_body,
        meeting_date=body.meeting_date or before.meeting_date,
        meeting_time=before.meeting_time if meeting_time is None else meeting_time,
    )


def _check_details(conn: Conn, before: _Details, after: _Details) -> None:
    """Only what changes is checked: an agenda from before these rules can still be corrected."""
    if after.meeting_time != before.meeting_time:
        require_clock_time(after.meeting_time)
    if after.meeting_date and after.meeting_date != before.meeting_date:
        ask_about_meeting_day(conn, after.meeting_date)


def _in_words(details: _Details) -> tuple[str, str, str, str]:
    return details.title, details.body, in_words(details.meeting_date), clock_in_words(details.meeting_time)


def _amendments(before: _Details, after: _Details) -> str:
    """Each changed detail with its old and new value, for the log."""
    return "; ".join(
        f"{label}: {old or '(none)'} → {new or '(none)'}"
        for label, old, new in zip(_DETAIL_LABELS, _in_words(before), _in_words(after), strict=True)
        if new != old
    )


def _category_columns(change: _CategoryChange, amended: str) -> dict:
    """The status is left out when `finalize_agenda` is going to set it."""
    if change.reopens:
        return {"status": change.status, "finalized_at": None, "amended_at": None, "cancelled_at": None}
    columns: dict = {"amended_at": NOW} if amended else {}
    if change.status is not None and not change.finalizes:
        columns["status"] = change.status
    return columns


def _require_public_recording_ready(conn: Conn, agenda_id: int, before: _Recording, *, scheduling: bool) -> None:
    """For an agenda that is public or about to be: a new recording needs its text alternative now, and a
    ready one cannot be made unready. Recordings published before this rule stay editable."""
    now = _Recording(*media_row(conn, agenda_id))
    changed = (now.url, now.kind) != (before.url, before.kind)
    if now.problem and (changed or scheduling or not before.problem):
        raise HTTPException(status_code=400, detail=now.problem)


def _ask_what_cannot_be_undone(prev: Row, changes: dict) -> None:
    """Approved minutes are locked for the staff who approve them, and a new recording drops the captions of the old one."""
    if changes.get("minutes_status") == "approved" and prev["minutes_status"] != "approved":
        ask_first(
            "approve_minutes", f"Approve the minutes of “{prev['title']}”?", button="Approve Minutes",
            because="They become the final minutes that residents read. After that only an administrator can change them.",
        )
    if "media_captions_vtt" in changes:
        ask_to_drop_captions(prev["media_captions_name"])


def _agree_to_schedule(conn: Conn, prev: Row, saved: Row, username: str) -> None:
    """Ask before a new time to publish is saved. The scheduler cannot ask."""
    goes_out = saved["scheduled_publish_at"]
    if goes_out and goes_out != prev["scheduled_publish_at"]:
        short_notice = ask_to_publish(conn, saved, goes_out=goes_out)
        log_agenda_event(conn, saved["id"], "publishing scheduled", username, short_notice)


def _record_amendment(conn: Conn, agenda_id: int, amended: str, username: str) -> None:
    log_agenda_event(conn, agenda_id, "details_amended", username, amended)
    record_audit(
        username, "agenda.details_amended", "agendas", agenda_id,
        f"Amended finalized agenda #{agenda_id}: {amended}", conn=conn,
    )


def _move(conn: Conn, agenda_id: int, prev_status: str, change: _CategoryChange, user: dict) -> dict:
    """Publish the agenda or log its new category, and return it as it now is."""
    if change.finalizes:
        return finalize_agenda(conn, agenda_id, user, status=change.status)[0]
    if change.status is not None and change.status != prev_status:
        action = f"moved to {change.status}" if change.status else f"removed from {prev_status}"
        log_agenda_event(conn, agenda_id, action, user["username"])
    return loaded_agenda(conn, agenda_id)


def edit_agenda(agenda_id: int, body: AgendaPatch, user: dict) -> dict:
    """Save what was sent and leave the rest. Publishing and its messages are saved in the same transaction."""
    with pool.connection() as conn, conn.transaction():
        prev = queries.lock_agenda(conn, agenda_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Agenda not found")
        category = _check_category(conn, prev, body)
        if category.reopens and not is_full_admin(user):
            raise HTTPException(status_code=403, detail="Only an administrator can take a published agenda off the website")
        _require_approved_minutes_unchanged(prev, body, user)
        url, kind = validate_media(body.media_url, body.media_type)
        recording = _Recording(*media_row(conn, agenda_id))
        schedule, pdf_overrides = _schedule_changes(conn, prev, body, user)
        before = _Details(prev["title"], prev["body"], prev["meeting_date"], prev["meeting_time"])
        details = _new_details(before, body)
        if schedule.get("scheduled_publish_at"):
            require_meeting_date(details.meeting_date)
        if details != before:  # They are printed at the top of the approved minutes.
            require_minutes_unlocked(prev, user)
        _check_details(conn, before, details)
        if body.minutes_status == "approved" and prev["minutes_status"] != "approved":
            _require_meeting_held(conn, details.meeting_date)
        amended = _amendments(before, details) if category.stays_final else ""
        changes = {
            **details._asdict(), **_recording_changes(body, recording, url, kind), **_minutes_changes(body),
            **schedule, **_category_columns(category, amended),
        }
        saved = require_row(queries.update_agenda(conn, agenda_id, changes, "id, title, meeting_date, meeting_time, scheduled_publish_at"))
        pdf_companions.record_publish_overrides(conn, user, "agenda_document", pdf_overrides)
        if category.stays_final or saved["scheduled_publish_at"] is not None:
            _require_public_recording_ready(conn, agenda_id, recording, scheduling=bool(schedule))
        _agree_to_schedule(conn, prev, saved, user["username"])
        _ask_what_cannot_be_undone(prev, changes)
        if amended:
            _record_amendment(conn, agenda_id, amended, user["username"])
        agenda = _move(conn, agenda_id, prev["status"], category, user)
        if category.reopens:
            withdraw_agenda(
                conn, prev, title=f'Withdraw the agenda "{prev["title"]}"?', button="Withdraw",
                because=["Residents can no longer read it on the city's website until it is published again."],
            )
        rescheduled = (details.meeting_date, details.meeting_time) != (before.meeting_date, before.meeting_time)
        warning = rental_warning(conn, details.meeting_date, details.meeting_time) if rescheduled else ""
        _record_status(conn, agenda_id, agenda["title"], prev["minutes_status"], body.minutes_status, user, reopened=category.reopens)
        return {**agenda, "rental_warning": warning}


def _record_status(
    conn: Conn, agenda_id: int, title: str, before: str, minutes: str | None, user: dict, *, reopened: bool
) -> None:
    """Record what became of the agenda and its minutes. Publishing and amendments are recorded where they are made."""
    if reopened:
        record_audit(user["username"], "agenda.unfinalized", "agendas", agenda_id, f"Un-finalized agenda '{title}'", conn=conn)
    if minutes == "approved" != before:
        record_audit(user["username"], "agenda.minutes_approved", "agendas", agenda_id, f"Approved minutes for '{title}'", conn=conn)
    elif before == "approved" and minutes not in (None, before):
        summary = f"Reverted approved minutes for '{title}' to '{minutes}'"
        record_audit(user["username"], "agenda.minutes_reverted", "agendas", agenda_id, summary, conn=conn)
