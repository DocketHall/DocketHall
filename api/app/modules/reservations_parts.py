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
from ..city_calendar.program_roster import program_registration_items
from ..city_calendar.reservations import reservation_request_items
from ..module_parts import AccountPage
from ..money import parse_fee_cents
from ..notification_items import Bell, table_exists
from ..registry import is_feature_enabled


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
    if table_exists(bell.cur, "program_registrations") and bell.shows("calendar_program_registration", "calendar.manage"):
        items += program_registration_items(bell.cur)
    return items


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


def account_counts(lists: dict[str, list[dict]]) -> dict[str, int]:
    reservations = lists["reservations"]
    return {
        "reservations": len(reservations),
        "unpaid_items": sum(
            1 for r in reservations
            if r["payment_status"] == "unpaid"
            and r["status"] in ("approved", "confirmed")
            and parse_fee_cents(r["fee_amount"]) > 0
        ),
    }
