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

"""Publishing an agenda: by staff, by the assistant, or at the time it was scheduled for."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time, timedelta


from ...refusals import NotFound
from ...text.stand_ins import SYSTEM
from ...messages import webhooks
from ...subscriptions import announcements
from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...auth.config import is_demo_mode
from ...values.civic_time import city_now, city_timezone, city_today, clock_in_words, parse_clock
from ...db import pool
from ...values.field_errors import field_error
from ...messages.mail import send_notification_email
from ...pdf_accessibility import companions as pdf_companions
from ...registry import is_module_enabled
from ...db.rows import Conn, Row
from ...site_settings.contact import city_hall
from ...subscriptions import notify_topic_subscribers
from ...saving.writes import NOW
from . import packet_queue, queries
from .finality import is_public, named_finalized
from .helpers import (
    load_preferences, log_agenda_event, require_document_accessibility, require_image_descriptions,
    require_media_accessibility,
)
from .services import loaded_agenda
from ...values.dates import in_words
from ...text.words import counted


TOPIC = "agendas"


def _finalized_category(conn: Conn) -> str:
    """The first category that means an agenda is final."""
    for category in load_preferences(conn)["categories"]:
        if category["warn_on_leave"] or named_finalized(category["name"]):
            return category["name"]
    return "Finalized Agendas"


def require_meeting_date(meeting_date: date | None) -> None:
    """Refuse to publish a meeting that residents could not be told the day of."""
    if not meeting_date:
        raise field_error("Set the meeting date before publishing this agenda.", "meeting_date")


def posting_deadline(conn: Conn, settings: dict, day: date | None, clock: str) -> datetime | None:
    """The last moment to post an agenda with the notice the city gives. None without a date or a notice period.

    A meeting without a time starts at the city's usual one, or else at midnight.
    """
    hours = settings["posting_notice_hours"]
    if hours <= 0 or not day:
        return None
    starts = datetime.combine(day, time(*(parse_clock(clock or settings["meeting_time"]) or (0, 0))), city_timezone(conn))
    return starts - timedelta(hours=hours)


def _short_notice(conn: Conn, agenda: Row | dict, posted: datetime) -> str:
    """What the city promises when posting it then gives less notice, or "".

    It names the start and not the hours left: a question that changes by itself is asked again, and the reason is lost.
    """
    settings = load_preferences(conn)
    hours, day = settings["posting_notice_hours"], agenda["meeting_date"]
    clock = agenda["meeting_time"] or settings["meeting_time"]
    deadline = posting_deadline(conn, settings, day, clock)
    if not deadline or posted <= deadline:
        return ""
    when = ", ".join(part for part in (in_words(day), clock_in_words(clock)) if part)
    return f"The meeting is on {when}. That is less notice than the {counted(hours, 'hour')} the city gives before a meeting."


def ask_to_publish(conn: Conn, agenda: Row | dict, *, goes_out: datetime | None = None) -> str:
    """Ask before an agenda is finalized, now or on a schedule. Short notice of a meeting still to come needs a reason."""
    day = agenda["meeting_date"]
    over = f"The meeting was on {in_words(day)}." if day and day < city_today(conn) else ""
    late = "" if over else _short_notice(conn, agenda, goes_out or city_now(conn))
    return announcements.ask_to_publish(
        conn, TOPIC, agenda["id"], f'the agenda "{agenda["title"]}"', goes_out=goes_out, because=[over or late],
        reason="Why it is posted with less notice" if late else "",
    )


def finalize_agenda(
    conn: Conn, agenda_id: int, user: dict, *, status: str | None = None, by_staff: bool = True, quiet: bool = False, reason: str | None = None,
) -> tuple[dict, bool]:
    """Finalize an agenda and tell its readers, in the caller's transaction. Returns (agenda, newly_finalized).

    Staff are asked first. `by_staff` is False for the schedule, which they agreed to when they set it.
    `status` defaults to the city's finalized category. With `quiet`, the caller has asked about many agendas at once and
    nobody is emailed; `reason` is then what was typed for PDFs that fail the accessibility checks.
    """
    prev = queries.lock_agenda(conn, agenda_id)
    if not prev:
        raise NotFound("Agenda not found")
    if is_public(prev):
        return loaded_agenda(conn, agenda_id), False
    note = ""
    pdf_overrides: list[tuple[int, str]] = []
    if by_staff:
        require_meeting_date(prev["meeting_date"])
        require_image_descriptions(conn, agenda_id)
        require_media_accessibility(conn, agenda_id)
        pdf_overrides = require_document_accessibility(conn, agenda_id, user, reason=reason)
        note = "" if quiet else ask_to_publish(conn, prev)
    next_status = status or _finalized_category(conn)
    queries.update_agenda(conn, agenda_id, {"status": next_status, "finalized_at": NOW, "scheduled_publish_at": None})
    queries.forget_late_items(conn, agenda_id)
    pdf_companions.record_publish_overrides(conn, user, "agenda_document", pdf_overrides)
    log_agenda_event(conn, agenda_id, f"moved to {next_status}", user["username"], note)
    packet_queue.add(conn, agenda_id)
    loaded = loaded_agenda(conn, agenda_id)
    record_audit(
        user["username"], "agenda.finalized", "agendas", agenda_id, f"Finalized agenda '{loaded['title']}'{f'. Short notice: {note}' if note else ''}", conn=conn
    )
    _notify_finalized(loaded, user, conn=conn, emails=not quiet)
    return loaded, True


def when_and_where(conn: Conn, agenda: Row | dict) -> str:
    """The date, time and place, a line for each that is known."""
    settings = load_preferences(conn)
    known = (
        ("Date", in_words(agenda["meeting_date"])),
        ("Time", clock_in_words(agenda["meeting_time"] or settings["meeting_time"])),
        ("Place", settings["meeting_location"].strip()),
    )
    return "\n".join(f"{label}: {value}" for label, value in known if value)


def _tell_staff(conn: Conn, agenda: dict, user: dict) -> None:
    send_notification_email(
        "agendas_finalized",
        f"Agenda Published: {agenda['title']}",
        f"Agenda '{agenda['title']}' ({agenda['body']}, {in_words(agenda['meeting_date'])}) was published by {user['username']}.",
        link_path=f"/app#agendas/{agenda['id']}",
        conn=conn,
        actor=user["username"],
    )


def _notify_finalized(agenda: dict, user: dict, *, conn: Conn, emails: bool) -> None:
    """Queue mail and webhooks about a newly finalized agenda."""
    agenda_id = agenda["id"]
    if emails:
        _tell_staff(conn, agenda, user)
    announcements.announce(
        conn, TOPIC, agenda_id,
        f"New Meeting Agenda Published: {agenda['title']}",
        f"The agenda for {agenda['body']} ({agenda['title']}) has been published.\n\n{when_and_where(conn, agenda)}",
        link_path=f"/#agendas/{agenda_id}", emails=emails,
    )
    webhooks.dispatch_webhook_event("agenda.finalized", {"agenda_id": agenda_id, "status": "finalized"}, conn=conn)


def withdraw_agenda(conn: Conn, agenda: Row, *, title: str, because: Sequence[str], button: str) -> None:
    """Ask before an agenda, as it was, is reopened or deleted. If subscribers were told of it, tell them it is gone.

    Nobody is told about a meeting that is over: staff reopen its agenda to correct the record.
    """
    day = agenda["meeting_date"]
    emails = agenda["finalized_at"] is not None and not (day and day < city_today(conn))
    ask_first(
        "withdraw-agenda", title, button=button, danger=True,
        because=[*because, announcements.who_is_emailed(conn, TOPIC) if emails else ""],
    )
    if not emails:
        return
    notify_topic_subscribers(
        TOPIC,
        f"Meeting Agenda Withdrawn: {agenda['title']}",
        f"The city has withdrawn the agenda it published for {agenda['body']} ({agenda['title']}). "
        "A corrected agenda is not emailed again: look for it on the city's website. This does not say that the meeting is cancelled: "
        f"contact {city_hall(conn)} to ask.\n\n{when_and_where(conn, agenda)}",
        link_path="/#agendas",
        conn=conn,
    )


def tell_of_change(conn: Conn, agenda: Row, subject: str, text: str) -> None:
    """Email subscribers about something new on an agenda that they were told of. Staff agreed to it first."""
    notify_topic_subscribers(
        TOPIC, f"{subject}: {agenda['title']}", f"{text}\n\n{when_and_where(conn, agenda)}", link_path=f"/#agendas/{agenda['id']}", conn=conn,
    )


def run_scheduled_publishing() -> int:
    """Auto-finalize agendas whose scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("agendas"):
        return 0
    system = {"username": SYSTEM}
    with pool.connection() as conn, conn.transaction():
        due = queries.lock_agendas_to_publish(conn)
        for agenda_id in due:
            # Never hold back a scheduled posting: meeting notice deadlines apply. Staff are
            # asked for image descriptions when they set the schedule.
            _, newly_finalized = finalize_agenda(conn, agenda_id, system, by_staff=False)
            log_agenda_event(conn, agenda_id, "scheduled_publish", SYSTEM, "Auto-published on schedule")
            if not newly_finalized:
                # Already in a finalized category, but never stamped: record it so it is not picked up again.
                queries.stamp_finalized(conn, agenda_id)
    return len(due)
