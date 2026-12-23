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

"""What the public calendar, reservation, spot and program endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ..answers import PublicAnswer


class FacilityOut(PublicAnswer):
    id: int
    name: str
    description: str
    daily_fee: str
    hourly_fee: str
    deposit_amount: str
    capacity: str
    rules: str
    is_active: bool
    sort_order: int


class BookedSlotOut(PublicAnswer):
    """``facility_name`` is only in the public calendar."""

    facility_id: int
    facility_name: str | None = None
    event_date: str
    rental_mode: str
    start_time: str
    end_time: str


class CalendarItemOut(PublicAnswer):
    """A meeting, event or reservation. Only events have ``end_time``."""

    uid: str
    kind: str
    title: str
    event_date: str
    start_time: str
    end_time: str | None = None
    location: str
    category: str
    description: str


class PublicCalendarOut(PublicAnswer):
    month: str
    facilities: list[FacilityOut]
    items: list[CalendarItemOut]
    booked_slots: list[BookedSlotOut]


class PublicFacilitiesOut(PublicAnswer):
    facilities: list[FacilityOut]
    booked_slots: list[BookedSlotOut]


class ReservationLookupOut(PublicAnswer):
    id: int
    reservation_number: str
    facility_name: str
    event_date: str
    rental_mode: str
    start_time: str
    end_time: str
    event_title: str
    fee_amount: str
    payment_status: str
    status: str


class CreatedReservationOut(PublicAnswer):
    id: int
    reservation_number: str
    facility_id: int
    facility_name: str
    event_date: str | None
    rental_mode: str
    start_time: str
    end_time: str
    event_title: str
    requester_name: str
    notes: str
    fee_amount: str
    payment_status: str
    status: str
    created_at: str | None
    updated_at: str | None
    contact_verified: bool
    needs_email_confirmation: bool


class SpotSaleMapOut(PublicAnswer):
    id: int
    name: str
    description: str


class SpotFieldOut(PublicAnswer):
    """One question a spot application asks."""

    key: str | None = None
    label: str | None = None
    type: str | None = None
    options: list[str] | None = None
    required: bool | None = None


class SpotPeriodOut(PublicAnswer):
    """A sale period. ``maps`` is only in the list of periods."""

    id: int
    name: str
    sales_open_at: str
    starts_at: str
    ends_at: str
    price_cents: int
    hold_minutes: int
    fields: list[SpotFieldOut]
    waiver_text: str
    address_required: bool
    attachment_required: bool
    attachment_label: str
    is_active: bool
    pay_later_days: int
    pay_later_instructions: str
    link_name: str
    on_sale: bool
    maps: list[SpotSaleMapOut] | None = None
    map_ids: list[int] | None = None


class SpotPeriodsOut(PublicAnswer):
    periods: list[SpotPeriodOut]


class PublicSpotOut(PublicAnswer):
    id: int
    label: str
    row: int
    col: int
    price_cents: int
    state: str


class PublicSpotGroupOut(PublicAnswer):
    id: int
    label: str
    pos_row: int
    pos_col: int
    spots: list[PublicSpotOut]


class PublicSpotMapOut(PublicAnswer):
    id: int
    name: str
    description: str
    scene_above: str
    scene_below: str
    group_style: str
    groups: list[PublicSpotGroupOut]


class PublicSpotBookingOut(PublicAnswer):
    id: int
    spot_id: int
    spot_label: str
    map_name: str
    price_cents: int
    status: str
    tag_number: str


class PublicSpotOrderOut(PublicAnswer):
    id: int
    order_number: str
    status: str
    payment_status: str
    total_cents: int
    hold_expires_at: str
    details_complete: bool
    buyer_name: str
    pay_by: str
    period: SpotPeriodOut
    bookings: list[PublicSpotBookingOut]


class ReleasedOut(PublicAnswer):
    released: bool


class PublicProgramOut(PublicAnswer):
    id: int
    title: str
    category: str
    description: str
    instructor: str
    location: str
    age_group: str
    schedule_summary: str
    start_date: str
    end_date: str
    registration_deadline: str
    capacity: int
    fee_amount: str
    is_public: bool
    status: str
    created_at: str | None
    updated_at: str | None
    enrolled_count: int
    waitlist_count: int
    spots_remaining: int | None
    is_full: bool


class ProgramRegistrationOut(PublicAnswer):
    """A new registration. Confirming from an emailed link answers only the fields without a default."""

    id: int
    registration_number: str
    program_id: int
    status: str
    program_title: str
    hold_expires_at: str | None
    participant_name: str | None = None
    participant_age: str | None = None
    guardian_name: str | None = None
    notes: str | None = None
    fee_amount: str | None = None
    payment_status: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    schedule_summary: str | None = None
    start_date: str | None = None
    confirmation_emailed: bool | None = None


class RegistrationLookupOut(PublicAnswer):
    id: int
    registration_number: str
    program_id: int
    status: str
    fee_amount: str
    payment_status: str
    created_at: str | None
    updated_at: str | None
    program_title: str
    schedule_summary: str
    start_date: str | None
    hold_expires_at: str | None
