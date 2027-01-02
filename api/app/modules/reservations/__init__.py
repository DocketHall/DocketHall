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
from ...registry.module_parts import Account, AccountList, Alerts, BackupTable, BellItems, Billing, PublicCard, PublicSite
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from ...text.search_words import SERVICE
from . import fee_lines, migrations, pages, routes, schema, search, tools
from .bookings import PUBLIC_BOOKINGS
from .city_use import FACILITY_RENTALS
from .online_payments import CALENDAR_PAYMENTS
from .reconciliation import RESERVATION_FEE_LINES

BACKUP_TABLES: list[BackupTable] = [
    (
        "reservable_facilities",
        ["id", "name", "description", "daily_fee", "hourly_fee", "hour_rounding", "deposit_amount", "capacity", "rules", "is_active", "sort_order", "created_at", "agreement"],
        set(),
        True,
    ),
    (
        "facility_reservations",
        [
            "id", "reservation_number", "facility_id", "facility_name", "event_date",
            "rental_mode", "start_time", "end_time",
            "event_title", "requester_name", "requester_email", "requester_phone",
            "notes", "fee_cents", "deposit_cents", "fee_note", "payment_status", "status", "approved_before_end", "staff_notes",
            "reviewed_by", "created_at", "updated_at",
            "contact_verified", "confirm_token_hash", "confirm_expires_at", "client_key",
            "deposit_returned_cents", "deposit_settled_on", "deposit_reference", "deposit_kept_reason", "agreement", "agreed_at",
        ],
        set(),
        True,
    ),
    (
        "recreation_programs",
        [
            "id", "title", "category", "description", "instructor", "location",
            "age_group", "schedule_summary", "start_date", "end_date",
            "registration_deadline", "capacity", "fee_amount", "fee_note", "is_public",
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
            "emergency_contact", "notes", "status", "fee_cents", "fee_note", "payment_status",
            "staff_notes", "created_at", "updated_at",
            "hold_expires_at", "confirmed_at", "confirm_token_hash",
            "confirm_expires_at", "contact_verified", "client_key",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="reservations",
    name="Reservations & Rentals",
    description="Residents reserve what the city rents: halls, pavilions and recreation programs.",
    position=80,
    presets={
        "standard": {"reservations": False, "programs": False},
    },
    routers=[routes.router],
    tables=schema.TABLES,
    migrations=migrations.MIGRATIONS,
    folded=(Folded(("0001",), None),),
    backup_tables=BACKUP_TABLES,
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
        {
            "id": "reservations-resident",
            "label": "Reservations & Rentals",
            "section_title": "Member",
            "items": [
                {"section": "my-account/reservations", "label": "My Reservations", "icon": "reservations"},
                {"section": "reserve", "label": "Reserve Facility / Program", "icon": "reservations", "href": "/reserve"},
            ],
        },
    ],
    rate_limits=[
        ("POST", "/api/calendar/reservations/public", 10, 300),
        ("GET", "/api/calendar/reservations/public-lookup", 60, 60),
        ("GET", "/api/calendar/facilities/public/*/price$", 60, 60),
    ],
    public=PublicSite(cards=(PublicCard("reservations", "/reserve"),), search=search.search, search_tier=SERVICE, fees=fee_lines.fees),
    account=Account(lists=(AccountList("reservations", pages.account_reservations, pages.reservation_totals),), items=pages.account_registrations),
    alerts=Alerts(
        webhooks={"program.registered": "Parks & Rec Program Registration"},
        own_events=("calendar_reservation_", "program."),
        bell=BellItems(pages.action_items),
    ),
    billing=Billing(payables=CALENDAR_PAYMENTS, fee_lines=RESERVATION_FEE_LINES),
    assistant_tools=tools.TOOLS,
    offers=(PUBLIC_BOOKINGS, FACILITY_RENTALS),
)
