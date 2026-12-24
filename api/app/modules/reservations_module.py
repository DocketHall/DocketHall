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

"""Reservations & Rentals module definition: facilities and programs."""
from ..city_calendar import rental_routes, rental_schema
from ..city_calendar.bookings import PUBLIC_BOOKINGS
from ..city_calendar.online_payments import CALENDAR_PAYMENTS
from ..registry import CivicModule
from . import reservations_parts as parts, reservations_tools

RESERVATIONS_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "reservable_facilities",
        ["id", "name", "description", "daily_fee", "hourly_fee", "deposit_amount", "capacity", "rules", "is_active", "sort_order", "created_at"],
        set(),
        True,
    ),
    (
        "facility_reservations",
        [
            "id", "reservation_number", "facility_id", "facility_name", "event_date",
            "rental_mode", "start_time", "end_time",
            "event_title", "requester_name", "requester_email", "requester_phone",
            "notes", "fee_amount", "payment_status", "status", "staff_notes",
            "reviewed_by", "created_at", "updated_at",
            "contact_verified", "confirm_token_hash", "confirm_expires_at",
        ],
        set(),
        True,
    ),
    (
        "recreation_programs",
        [
            "id", "title", "category", "description", "instructor", "location",
            "age_group", "schedule_summary", "start_date", "end_date",
            "registration_deadline", "capacity", "fee_amount", "is_public",
            "status", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "program_registrations",
        [
            "id", "registration_number", "program_id", "participant_name",
            "participant_age", "guardian_name", "contact_email", "contact_phone",
            "emergency_contact", "notes", "status", "fee_amount", "payment_status",
            "staff_notes", "created_at", "updated_at",
            "hold_expires_at", "confirmed_at", "confirm_token_hash",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="reservations",
    position=80,
    public_cards=("reservations",),
    public_paths={"reservations": "/reserve"},
    name="Reservations & Rentals",
    description="Residents reserve what the city rents: halls, pavilions and recreation programs.",
    routers=[rental_routes.router],
    tables=rental_schema.TABLES,
    permissions=[],
    features=[
        {"key": "reservations", "label": "Municipal Facility Reservations", "description": "Allow residents to book pavilions/halls online with optional fee collection.", "default": True, "routes": [r"^/api/calendar/(reservations|facilities)(/|$)"]},
        {"key": "programs", "new_install": False, "label": "Recreation Programs & Activities", "description": "Publish classes and activities and take registrations.", "default": True, "routes": [r"^/api/calendar/programs(/|$)"]},
    ],
    nav_groups=[
        {
            "id": "reservations-staff",
            "label": "Reservations & Rentals",
            "section_title": "Staff",
            "permission": "calendar.manage",
            "items": [
                {"section": "calendar-manage/reservations", "label": "Reservations & Rentals", "permission": "calendar.manage"},
            ],
        },
    ],
    backup_tables=RESERVATIONS_BACKUP_TABLES,
    payables=CALENDAR_PAYMENTS,
    offers=(PUBLIC_BOOKINGS,),
    account_lists={"reservations": parts.account_reservations},
    account_counts=parts.account_counts,
    webhook_events={"program.registered": "Parks & Rec Program Registration"},
    action_items=parts.action_items,
    action_item_keys=("reservation-", "program-reg-"),
    own_events=("calendar_reservation_", "program."),
    presets={
        "standard": {"reservations": False, "programs": False},
    },
    assistant_tools=reservations_tools.TOOLS,
)
