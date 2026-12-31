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

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from ...bounded_types import Email, Phone, RequiredText
from ...fee_formulas import FORMULA_LENGTH


class ProgramIn(BaseModel):
    title: RequiredText = Field(..., max_length=200)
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
    # May be a formula, such as "$12 per week".
    fee_amount: str = Field("$0.00", max_length=FORMULA_LENGTH)
    fee_note: str = Field("", max_length=500)
    is_public: bool = True
    status: Literal["open", "closed", "cancelled"] = "open"


class ProgramPatch(BaseModel):
    title: RequiredText | None = Field(default=None, max_length=500)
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
    fee_amount: str | None = Field(default=None, max_length=FORMULA_LENGTH)
    fee_note: str | None = Field(default=None, max_length=500)
    is_public: bool | None = None
    status: Literal["open", "closed", "cancelled"] | None = None


def _age(typed: str) -> str:
    age = typed.strip()
    if age and not re.match(r"[0-9]{1,3}\b", age):
        raise ValueError("Enter an age, such as 9 or 18 months")
    return age


class PublicProgramRegisterIn(BaseModel):
    participant_name: str = Field("", max_length=160)
    participant_age: Annotated[str, Field(max_length=40), AfterValidator(_age)] = ""
    guardian_name: str = Field("", max_length=160)
    contact_email: Email = ""
    contact_phone: Phone = ""
    emergency_contact: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)
    # Sent alone, from an emailed link, to confirm an earlier registration in this program.
    confirm_token: str = Field("", max_length=100)



class RegistrationPatch(BaseModel):
    status: Literal["confirmed", "waitlisted", "cancelled"] | None = None
    payment_status: Literal["unpaid", "paid", "waived"] | None = None
    staff_notes: str | None = Field(default=None, max_length=20000)
