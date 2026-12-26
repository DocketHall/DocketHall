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


"""What reservations add to the shared pages: the bell and My Account."""
from ...civic_time import city_today
from ...dates import in_words
from ...module_parts import AccountItem, AccountPage
from ...money import parse_fee_cents, shown_fee
from ...notification_items import Bell, table_exists
from ...registry import is_feature_enabled
from ...rows import Conn
from . import queries
from .city_use import unplaced_meetings
from .links import program_path
from .program_roster import program_registration_items
from .reservations import reservation_request_items


def action_items(bell: Bell) -> list[dict]:
    """Facility reservations and program registrations."""
    if bell.is_resident:
        return []
    items: list[dict] = []
    if (
        table_exists(bell.cur, "facility_reservations")
        and is_feature_enabled("reservations", "reservations")
        and bell.shows("calendar_reservation_requested", "calendar.manage")
    ):
        items += reservation_request_items(bell.cur)
        items += meeting_location_items(bell.cur.connection)
    if table_exists(bell.cur, "program_registrations") and bell.shows("calendar_program_registration", "calendar.manage"):
        items += program_registration_items(bell.cur)
    return items


def meeting_location_items(conn: Conn) -> list[dict]:
    """Ask for the Meeting Location while a meeting to come could be in a facility that residents can rent."""
    if not queries.active_facilities(conn):
        return []
    meetings = unplaced_meetings(conn, city_today(conn))
    if not meetings:
        return []
    return [{
        "key": "reservation-meeting-location",
        "category": "calendar",
        "badge": "Reservation",
        "severity": "action",
        "title": "Set the Meeting Location in the agenda preferences",
        "detail": (
            f"Without it, residents can rent the room where “{meetings[0].title}” meets on "
            f"{in_words(meetings[0].day.isoformat())}."
        ),
        "route": "#preferences-agenda",
        "created_at": "",
    }]


def account_reservations(page: AccountPage) -> list[dict]:
    """Facility reservations requested with this address."""
    if not page.email or not is_feature_enabled("reservations", "reservations"):
        return []
    r_rows = page.conn.execute(
        "SELECT id, reservation_number, facility_name, event_date, rental_mode, "
        "start_time, end_time, event_title, fee_amount, payment_status, status, created_at "
        "FROM facility_reservations WHERE LOWER(requester_email) = LOWER(%s) "
        "ORDER BY event_date DESC, id DESC LIMIT %s OFFSET %s",
        (page.email, page.limit, page.offset),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "reservation_number": r["reservation_number"],
            "facility_name": r["facility_name"],
            "event_date": r["event_date"].isoformat() if hasattr(r["event_date"], "isoformat") else str(r["event_date"]),
            "rental_mode": r["rental_mode"] or "full_day",
            "start_time": r["start_time"] or "",
            "end_time": r["end_time"] or "",
            "event_title": r["event_title"] or "",
            "fee_amount": r["fee_amount"] or "",
            "payment_status": r["payment_status"] or "unpaid",
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in r_rows
    ]


def reservation_totals(reservations: list[dict]) -> dict[str, int]:
    return {
        "reservations": len(reservations),
        "unpaid_items": sum(
            1 for r in reservations
            if r["payment_status"] == "unpaid"
            and r["status"] in ("approved", "confirmed")
            and parse_fee_cents(r["fee_amount"]) > 0
        ),
    }


def account_registrations(page: AccountPage) -> list[AccountItem]:
    """Program registrations made with this address."""
    if not page.email or not is_feature_enabled("reservations", "programs"):
        return []
    rows = page.conn.execute(
        "SELECT r.registration_number, r.participant_name, r.status, r.payment_status, r.fee_amount, "
        "p.id AS program_id, p.title, p.status AS program_status, p.is_public "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE LOWER(r.contact_email) = LOWER(%s) ORDER BY r.created_at DESC, r.id DESC LIMIT %s",
        (page.email, page.limit),
    ).fetchall()
    items = []
    for r in rows:
        cancelled = r["program_status"] == "cancelled"
        status = "cancelled" if cancelled else r["status"]
        detail = f"{r['participant_name']}. Registration {r['registration_number']}."
        if status == "confirmed" and r["payment_status"] == "unpaid" and parse_fee_cents(r["fee_amount"]) > 0:
            detail += f" Fee {shown_fee(r['fee_amount'])} not paid."
        href = program_path(r["program_id"], r["title"]) if r["is_public"] and not cancelled else ""
        items.append(AccountItem(r["title"], detail, status, href))
    return items
