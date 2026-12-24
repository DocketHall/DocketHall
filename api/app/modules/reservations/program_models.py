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

"""What the program screens send."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ...email_addresses import validate_optional_email
from ...phone_numbers import validate_phone_field


class ProgramIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: str = Field("Recreation", max_length=80)
    description: str = Field("", max_length=4000)
    instructor: str = Field("", max_length=160)
    location: str = Field("", max_length=200)
    age_group: str = Field("", max_length=100)
    schedule_summary: str = Field("", max_length=240)
    start_date: str = Field(..., max_length=64)
    end_date: str = Field(default="", max_length=64)
    registration_deadline: str = Field(default="", max_length=64)
    capacity: int = Field(20, ge=0, le=10000)
    fee_amount: str = Field("$0.00", max_length=40)
    is_public: bool = True
    status: Literal["open", "closed", "cancelled"] = "open"


class ProgramPatch(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=20000)
    instructor: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=500)
    age_group: str | None = Field(default=None, max_length=500)
    schedule_summary: str | None = Field(default=None, max_length=20000)
    start_date: str | None = Field(default=None, max_length=64)
    end_date: str | None = Field(default=None, max_length=64)
    registration_deadline: str | None = Field(default=None, max_length=64)
    capacity: int | None = Field(None, ge=0, le=10000)
    fee_amount: str | None = Field(default=None, max_length=500)
    is_public: bool | None = None
    status: Literal["open", "closed", "cancelled"] | None = None


class PublicProgramRegisterIn(BaseModel):
    participant_name: str = Field("", max_length=160)
    participant_age: str = Field("", max_length=40)
    guardian_name: str = Field("", max_length=160)
    contact_email: str = Field("", max_length=254)
    contact_phone: str = Field("", max_length=60)
    emergency_contact: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)
    # Sent alone, from an emailed link, to confirm an earlier registration in this program.
    confirm_token: str = Field("", max_length=100)

    _validate_phone = field_validator("contact_phone")(validate_phone_field)

    @field_validator("contact_email")
    @classmethod
    def _check_contact_email(cls, v: str) -> str:
        return validate_optional_email(v)


class RegistrationPatch(BaseModel):
    status: Literal["confirmed", "waitlisted", "cancelled"] | None = None
    payment_status: Literal["unpaid", "paid", "waived"] | None = None
    staff_notes: str | None = Field(default=None, max_length=20000)
