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

"""What the facility and reservation screens send."""
from __future__ import annotations

from typing import get_args
from typing import Literal

from pydantic import BaseModel, Field

from ...values.bounded_types import Email, Phone, RequiredText, ShortStr, TypedCentsOrZero, TypedDay
from ...values.fee_formulas import FORMULA_LENGTH
from ...answers.rental_modes import HourRounding, RentalMode
from .values import FeeStatus
from .values import ReservationStatus


# A request waits as "unconfirmed" until its emailed link is opened. Staff choose among the others.
RESERVATION_STATUSES = get_args(ReservationStatus)


AGREEMENT_LENGTH = 50_000


class FacilityIn(BaseModel):
    name: RequiredText = Field(..., max_length=200)
    description: str = Field("", max_length=5000)
    # Both may be formulas, such as "$150 + $100 per hour".
    daily_fee: str = Field("$0.00", max_length=FORMULA_LENGTH)
    hourly_fee: str = Field("", max_length=FORMULA_LENGTH)
    # What part of an hour costs: that part of the price, or as much as a whole hour.
    hour_rounding: HourRounding = "exact"
    deposit_amount: str = Field("", max_length=32)
    capacity: str = Field("", max_length=64)
    rules: str = Field("", max_length=10000)
    # What a renter must accept first.
    agreement: str = Field("", max_length=AGREEMENT_LENGTH)
    is_active: bool = True
    sort_order: int = 0


class FacilityPatch(BaseModel):
    name: RequiredText | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=5000)
    daily_fee: str | None = Field(None, max_length=FORMULA_LENGTH)
    hourly_fee: str | None = Field(None, max_length=FORMULA_LENGTH)
    hour_rounding: HourRounding | None = None
    deposit_amount: str | None = Field(None, max_length=32)
    capacity: str | None = Field(None, max_length=64)
    rules: str | None = Field(None, max_length=10000)
    agreement: str | None = Field(None, max_length=AGREEMENT_LENGTH)
    is_active: bool | None = None
    sort_order: int | None = None


class PublicReservationIn(BaseModel):
    facility_id: int
    event_date: str = Field(..., max_length=20)
    rental_mode: RentalMode = "full_day"
    start_time: str = Field("", max_length=16)
    end_time: str = Field("", max_length=16)
    event_title: str = Field("", max_length=200)
    requester_name: RequiredText = Field(..., max_length=160)
    requester_email: Email = ""
    requester_phone: Phone = ""
    notes: str = Field("", max_length=2000)
    # The words that the page showed and the renter accepted, so that nobody accepts words they did not see.
    agreement: str = Field("", max_length=AGREEMENT_LENGTH)


class ReservationPatch(BaseModel):
    # "restored" is not stored: it gives a declined or cancelled one the status it had before.
    status: Literal["approved", "declined", "cancelled", "restored"] | None = None
    payment_status: FeeStatus | None = None
    # Typed dollars, or a whole number of cents.
    fee_cents: TypedCentsOrZero | None = None
    deposit_cents: TypedCentsOrZero | None = None
    # Only staff read this one.
    staff_notes: str | None = Field(None, max_length=5000)
    # Goes in the email about the new status, and nowhere else.
    message_to_renter: str = Field("", max_length=2000)


class DepositIn(BaseModel):
    """What became of a deposit that was paid."""

    # Typed dollars, or a whole number of cents. 0 when the city keeps it all.
    returned_cents: TypedCentsOrZero
    # The check number or receipt.
    reference: ShortStr = ""
    # The renter reads this one.
    kept_reason: str = Field("", max_length=1000)
    # Today when left out.
    settled_on: TypedDay | None = None
