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

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ...email_addresses import validate_email_field
from ...phone_numbers import validate_phone_field


# A request waits as "unconfirmed" until its emailed link is opened. Staff choose among the others.
RESERVATION_STATUSES = ("unconfirmed", "pending", "approved", "declined", "cancelled")


class FacilityIn(BaseModel):
    name: str = Field(..., max_length=200)
    description: str = Field("", max_length=5000)
    daily_fee: str = Field("$0.00", max_length=32)
    hourly_fee: str = Field("", max_length=32)
    deposit_amount: str = Field("", max_length=32)
    capacity: str = Field("", max_length=64)
    rules: str = Field("", max_length=10000)
    is_active: bool = True
    sort_order: int = 0


class FacilityPatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=5000)
    daily_fee: str | None = Field(None, max_length=32)
    hourly_fee: str | None = Field(None, max_length=32)
    deposit_amount: str | None = Field(None, max_length=32)
    capacity: str | None = Field(None, max_length=64)
    rules: str | None = Field(None, max_length=10000)
    is_active: bool | None = None
    sort_order: int | None = None


class PublicReservationIn(BaseModel):
    facility_id: int
    event_date: str = Field(..., max_length=20)
    rental_mode: Literal["full_day", "hourly"] = "full_day"
    start_time: str = Field("", max_length=16)
    end_time: str = Field("", max_length=16)
    event_title: str = Field("", max_length=200)
    requester_name: str = Field(..., min_length=1, max_length=160)
    requester_email: str = Field("", max_length=254)
    requester_phone: str = Field("", max_length=60)
    notes: str = Field("", max_length=2000)

    _validate_requester_email = field_validator("requester_email")(validate_email_field)
    _validate_requester_phone = field_validator("requester_phone")(validate_phone_field)


class ReservationPatch(BaseModel):
    status: Literal["pending", "approved", "declined", "cancelled"] | None = None
    payment_status: Literal["unpaid", "paid", "waived"] | None = None
    fee_amount: str | None = Field(None, max_length=64)
    staff_notes: str | None = Field(None, max_length=5000)
