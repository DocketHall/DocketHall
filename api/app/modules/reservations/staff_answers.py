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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ...answers import LEFT_OUT, Answer
from ...answers.rental_modes import HourRounding, RentalMode
from .values import FeeStatus, ProgramStatus, RegistrationStatus, ReservationStatus


class ReservationProgramOut(Answer):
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
    # As staff wrote it, which may be a formula; what a place costs now; and how that was worked out.
    fee_amount: str
    fee_note: str
    fee_text: str
    fee_how: str
    is_public: bool
    status: ProgramStatus
    created_at: str
    updated_at: str
    enrolled_count: int
    waitlist_count: int
    spots_remaining: int | None
    is_full: bool
    promoted_registration_numbers: list[str] = LEFT_OUT


class StaffProgramRegistrationOut(Answer):
    id: int
    registration_number: str
    program_id: int
    participant_name: str
    participant_age: str
    guardian_name: str
    contact_email: str
    contact_phone: str
    emergency_contact: str
    notes: str
    status: RegistrationStatus
    fee_text: str
    fee_note: str
    total_cents: int
    payment_status: FeeStatus
    staff_notes: str
    created_at: str
    updated_at: str
    program_title: str
    schedule_summary: str
    start_date: str
    hold_expires_at: str | None
    told: str = LEFT_OUT
    promoted_registration_number: str = LEFT_OUT


class ReservationFacilityOut(Answer):
    id: int
    name: str
    description: str
    daily_fee: str
    hourly_fee: str
    hour_rounding: HourRounding
    # What some lengths of time cost.
    hourly_examples: str
    deposit_amount: str
    capacity: str
    rules: str
    agreement: str
    is_active: bool
    sort_order: int


class AcceptedAgreementOut(Answer):
    reservation_number: str
    requester_name: str
    # The words as they were when the renter accepted them.
    agreement: str
    agreed_at: str


class ReservationOut(Answer):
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
    requester_email: str
    requester_phone: str
    notes: str
    fee_cents: int
    deposit_cents: int
    total_cents: int
    fee_text: str
    # How the fee was worked out.
    fee_note: str
    payment_status: FeeStatus
    status: ReservationStatus
    staff_notes: str
    reviewed_by: str
    created_at: str
    updated_at: str
    contact_verified: bool
    approved_before_end: bool
    # What became of a deposit that was paid. Null until staff say so.
    deposit_returned_cents: int | None
    deposit_settled_on: str
    deposit_reference: str
    deposit_kept_reason: str
    # When the renter accepted the rental agreement, or null.
    agreed_at: str | None
    city_conflict: str = LEFT_OUT
    holiday_note: str = LEFT_OUT
    other_requests: str = LEFT_OUT
    told: str = LEFT_OUT
