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

"""City Calendar & Facility Reservations module definition."""
from .. import calendar_mod, spots_routes
from ..registry import CivicModule

CALENDAR_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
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
        "calendar_events",
        ["id", "title", "event_date", "start_time", "end_time", "location", "category", "description", "is_public", "created_by", "created_at"],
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
    (
        "spot_maps",
        ["id", "name", "description", "permit_type_id", "is_active", "sort_order", "created_at"],
        set(),
        True,
    ),
    (
        "spot_groups",
        ["id", "map_id", "label", "pos_row", "pos_col", "price_cents"],
        set(),
        True,
    ),
    (
        "spots",
        ["id", "map_id", "group_id", "label", "row_num", "col_num", "is_blocked"],
        set(),
        True,
    ),
    (
        "spot_periods",
        ["id", "name", "sales_open_at", "starts_at", "ends_at", "price_cents", "hold_minutes", "fields", "waiver_text", "address_required", "attachment_required", "attachment_label", "is_active", "created_at", "pay_later_days", "pay_later_instructions"],
        {"fields"},
        True,
    ),
    (
        "spot_period_maps",
        ["id", "period_id", "map_id"],
        set(),
        True,
    ),
    (
        "spot_orders",
        ["id", "order_number", "period_id", "buyer_name", "buyer_email", "buyer_phone", "buyer_address", "total_cents", "status", "payment_status", "payment_method", "payment_ref", "hold_expires_at", "attachment_key", "attachment_name", "waiver_text", "waiver_accepted_at", "details_completed_at", "created_by", "created_at", "paid_at"],
        set(),
        True,
    ),
    (
        "spot_bookings",
        ["id", "order_id", "spot_id", "starts_at", "ends_at", "answers", "price_cents", "refunded_cents", "status", "tag_number", "permit_id", "created_at"],
        {"answers"},
        True,
    ),
]

MODULE = CivicModule(
    id="calendar",
    name="City Calendar & Rentals",
    description="Public community calendar synced with council meetings, plus configurable municipal facility reservations.",
    routers=[calendar_mod.router, spots_routes.router],
    bootstrap=calendar_mod.bootstrap,
    permissions=[
        {"key": "calendar.manage", "label": "Manage City Calendar, Events & Facility Reservations"},
    ],
    features=[
        {"key": "reservations", "label": "Municipal Facility Reservations", "description": "Allow residents to book pavilions/halls online with optional fee collection.", "default": True},
        {"key": "programs", "label": "Recreation Programs & Activities", "description": "Publish classes and activities and take registrations.", "default": True},
        {"key": "spot_reservations", "label": "Pick-a-Spot Reservations", "description": "Sell numbered spots from a diagram, such as storage racks, pavilions or seats.", "default": True},
    ],
    nav_groups=[
        {
            "id": "calendar-staff",
            "label": "Calendar & Rentals",
            "section_title": "Staff",
            "permission": "calendar.manage",
            "items": [
                {"section": "calendar-manage", "label": "Reservations & Events", "permission": "calendar.manage"},
                {"section": "preferences-calendar", "label": "Calendar & Rental Settings", "permission": "calendar.manage"},
            ],
        },
    ],
    backup_tables=CALENDAR_BACKUP_TABLES,
)
