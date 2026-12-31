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

"""What the public reservation and program endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ...answers import LEFT_OUT, PublicAnswer
from ...answers.facility_answers import BookedSlotOut, FacilityOut
from ...answers.rental_modes import RentalMode
from .values import FeeStatus, ProgramStatus, RegistrationStatus, ReservationStatus


class PublicFacilitiesOut(PublicAnswer):
    facilities: list[FacilityOut]
    booked_slots: list[BookedSlotOut]


class RentalPriceOut(PublicAnswer):
    total_cents: int
    total_text: str
    detail: str


class ReservationLookupOut(PublicAnswer):
    id: int
    reservation_number: str
    facility_name: str
    event_date: str
    rental_mode: RentalMode
    start_time: str
    end_time: str
    event_title: str
    fee_text: str
    total_cents: int
    payment_status: FeeStatus
    status: ReservationStatus


class CreatedReservationOut(PublicAnswer):
    id: int
    reservation_number: str
    facility_id: int
    facility_name: str
    event_date: str
    rental_mode: RentalMode
    start_time: str
    end_time: str
    event_title: str
    requester_name: str
    notes: str
    fee_text: str
    total_cents: int
    payment_status: FeeStatus
    status: ReservationStatus
    created_at: str
    updated_at: str
    contact_verified: bool
    needs_email_confirmation: bool
    receipt_held_back: bool = False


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
    # What a place costs now, how that was worked out, and what the city says about it.
    fee_text: str
    fee_how: str
    fee_note: str
    is_public: bool
    status: ProgramStatus
    created_at: str
    updated_at: str
    enrolled_count: int
    waitlist_count: int
    spots_remaining: int | None
    is_full: bool


class ProgramRegistrationOut(PublicAnswer):
    """A new registration. Confirming from an emailed link answers the fields without a default, and the fee and whether it is paid."""

    id: int
    registration_number: str
    program_id: int
    status: RegistrationStatus
    program_title: str
    hold_expires_at: str | None
    participant_name: str = LEFT_OUT
    participant_age: str = LEFT_OUT
    guardian_name: str = LEFT_OUT
    notes: str = LEFT_OUT
    fee_text: str = LEFT_OUT
    total_cents: int = LEFT_OUT
    payment_status: FeeStatus = LEFT_OUT
    created_at: str = LEFT_OUT
    updated_at: str = LEFT_OUT
    schedule_summary: str = LEFT_OUT
    start_date: str = LEFT_OUT
    confirmation_emailed: bool = LEFT_OUT
    receipt_held_back: bool = LEFT_OUT


class RegistrationLookupOut(PublicAnswer):
    id: int
    registration_number: str
    program_id: int
    status: RegistrationStatus
    program_cancelled: bool
    fee_text: str
    total_cents: int
    payment_status: FeeStatus
    created_at: str
    updated_at: str
    program_title: str
    schedule_summary: str
    start_date: str
    hold_expires_at: str | None
