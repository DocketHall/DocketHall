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

from datetime import date

from fastapi import HTTPException

from ... import webhooks
from ...audit import record_audit
from ...auth.config import is_demo_mode
from ...civic_time import city_today, clock_in_words
from ...db import pool
from ...field_errors import field_error
from ...mail import send_notification_email
from ...registry import is_module_enabled
from ...rows import Conn
from ...site_settings.contact import city_hall
from ...subscriptions import notify_topic_subscribers
from ...writes import NOW
from . import packet_queue, queries
from .helpers import load_preferences, log_agenda_event, require_image_descriptions, require_media_accessibility
from .services import loaded_agenda
from ...dates import in_words, saved_date


def named_finalized(status: str | None) -> bool:
    return (status or "").lower().startswith("finalized")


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


def finalize_agenda(
    conn: Conn, agenda_id: int, user: dict, *, status: str | None = None, require_descriptions: bool = True
) -> tuple[dict, bool]:
    """Finalize an agenda in the caller's transaction. Returns (agenda, newly_finalized).

    When newly_finalized is True, call notify_agenda_finalized() in the same transaction.
    `status` defaults to the city's finalized category.
    """
    prev = queries.lock_agenda(conn, agenda_id)
    if not prev:
        raise HTTPException(status_code=404, detail="Agenda not found")
    if prev["finalized_at"] is not None or named_finalized(prev["status"]):
        return loaded_agenda(conn, agenda_id), False
    if require_descriptions:
        # Staff are publishing it now. A schedule is checked for a date when it is set.
        require_meeting_date(prev["meeting_date"])
        require_image_descriptions(conn, agenda_id)
        require_media_accessibility(conn, agenda_id)
    next_status = status or _finalized_category(conn)
    queries.update_agenda(conn, agenda_id, {"status": next_status, "finalized_at": NOW, "scheduled_publish_at": None})
    log_agenda_event(conn, agenda_id, f"moved to {next_status}", user["username"])
    packet_queue.add(conn, agenda_id)
    loaded = loaded_agenda(conn, agenda_id)
    record_audit(
        user["username"], "agenda.finalized", "agendas", agenda_id, f"Finalized agenda '{loaded['title']}'", conn=conn
    )
    return loaded, True


def _when_and_where(conn: Conn, agenda: dict) -> str:
    """The date, time and place, a line for each that is known."""
    settings = load_preferences(conn)
    known = (
        ("Date", in_words(agenda["meeting_date"])),
        ("Time", clock_in_words(agenda["meeting_time"] or settings["meeting_time"])),
        ("Place", settings["meeting_location"].strip()),
    )
    return "\n".join(f"{label}: {value}" for label, value in known if value)


def notify_agenda_finalized(agenda: dict, user: dict, *, conn: Conn) -> None:
    """Queue mail and webhooks about a newly finalized agenda. Call inside the transaction that finalized it."""
    agenda_id = agenda["id"]
    send_notification_email(
        "agendas_finalized",
        f"[DocketHall] Agenda Finalized: {agenda['title']}",
        f"Agenda '{agenda['title']}' ({agenda['body']}, {in_words(agenda['meeting_date'])}) was finalized by {user['username']}.",
        link_path=f"/app#agendas/{agenda_id}",
        conn=conn,
        not_to=user.get("email", ""),
    )
    notify_topic_subscribers(
        "agendas",
        f"[DocketHall] New Meeting Agenda Published: {agenda['title']}",
        f"The agenda for {agenda['body']} ({agenda['title']}) has been published.\n\n{_when_and_where(conn, agenda)}",
        link_path=f"/#agendas/{agenda_id}",
        conn=conn,
    )
    webhooks.dispatch_webhook_event("agenda.finalized", {"agenda_id": agenda_id, "status": "finalized"}, conn=conn)


def notify_agenda_withdrawn(conn: Conn, agenda: dict) -> None:
    """Tell the people who hear of new agendas that this one is no longer public. Call inside the transaction.

    Nobody is told about a meeting that is over: staff reopen its agenda to correct the record.
    """
    day = saved_date(agenda["meeting_date"])
    if day and day < city_today(conn):
        return
    notify_topic_subscribers(
        "agendas",
        f"[DocketHall] Meeting Agenda Withdrawn: {agenda['title']}",
        f"The city has withdrawn the agenda it published for {agenda['body']} ({agenda['title']}). "
        "A corrected agenda may follow. This does not say that the meeting is cancelled: "
        f"contact {city_hall(conn)} to ask.\n\n{_when_and_where(conn, agenda)}",
        link_path="/#agendas",
        conn=conn,
    )


def run_scheduled_publishing() -> int:
    """Auto-finalize agendas whose scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("agendas"):
        return 0
    system = {"username": "system"}
    published = []
    with pool.connection() as conn, conn.transaction():
        due = queries.lock_agendas_to_publish(conn)
        for agenda_id in due:
            # Never hold back a scheduled posting: meeting notice deadlines apply. Staff are
            # asked for image descriptions when they set the schedule.
            agenda, newly_finalized = finalize_agenda(conn, agenda_id, system, require_descriptions=False)
            log_agenda_event(conn, agenda_id, "scheduled_publish", "system", "Auto-published on schedule")
            if newly_finalized:
                published.append(agenda)
            else:
                # Already in a finalized category, but never stamped: record it so it is not picked up again.
                queries.stamp_finalized(conn, agenda_id)
        for agenda in published:
            notify_agenda_finalized(agenda, system, conn=conn)
    return len(due)
