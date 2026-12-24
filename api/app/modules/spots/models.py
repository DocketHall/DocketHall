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

"""What the spot reservation endpoints accept."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ...email_addresses import validate_optional_email
from ...bounded_types import EmailStr, NameStr, ShortStr, TextStr
from ...phone_numbers import validate_phone_field
from ...reserve_links import LINK_NAME_MAX

MAX_SPOTS_PER_ORDER = 50


class FieldDef(BaseModel):
    key: str = Field(..., max_length=40, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(..., min_length=1, max_length=120)
    type: Literal["text", "select"] = "text"
    options: list[ShortStr] = Field(default_factory=list, max_length=50)
    required: bool = False


Scene = Literal["", "lake", "road"]
GroupStyle = Literal["", "rack"]


class MapIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: TextStr = ""
    permit_type_id: int | None = None
    is_active: bool = True
    sort_order: int = Field(default=0, ge=-10000, le=10000)
    scene_above: Scene = ""
    scene_below: Scene = ""
    group_style: GroupStyle = ""


class MapPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: TextStr | None = None
    permit_type_id: int | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=-10000, le=10000)
    scene_above: Scene | None = None
    scene_below: Scene | None = None
    group_style: GroupStyle | None = None


class GroupIn(BaseModel):
    label: ShortStr = ""
    rows: int = Field(..., ge=1, le=100)
    cols: int = Field(..., ge=1, le=100)
    first_number: int = Field(default=1, ge=0, le=1_000_000)
    prefix: str = Field(default="", max_length=12)
    pos_row: int = Field(default=1, ge=1, le=50)
    pos_col: int = Field(default=1, ge=1, le=12)
    price_cents: int | None = Field(default=None, ge=50, le=10_000_000)


class GroupPatch(BaseModel):
    label: ShortStr | None = None
    pos_row: int | None = Field(default=None, ge=1, le=50)
    pos_col: int | None = Field(default=None, ge=1, le=12)
    price_cents: int | None = Field(default=None, ge=50, le=10_000_000)


class SpotPatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=24)
    is_blocked: bool | None = None


class PeriodIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    # City-local wall clock times, "YYYY-MM-DDTHH:MM".
    sales_open_at: str = Field(..., max_length=32)
    # Blank leaves sales open until the period ends.
    sales_close_at: str = Field(default="", max_length=32)
    starts_at: str = Field(..., max_length=32)
    ends_at: str = Field(..., max_length=32)
    price_cents: int = Field(..., ge=50, le=10_000_000)
    hold_minutes: int = Field(default=10, ge=2, le=120)
    fields: list[FieldDef] = Field(default_factory=list, max_length=20)
    waiver_text: TextStr = ""
    address_required: bool = False
    attachment_required: bool = False
    attachment_label: NameStr = ""
    is_active: bool = True
    # Days a buyer may take to pay by check or in person. 0 turns that choice off.
    pay_later_days: int = Field(default=0, ge=0, le=60)
    pay_later_instructions: TextStr = ""
    # The public address, /reserve/<link_name>. Blank keeps the current one, or makes one from the name.
    link_name: str = Field(default="", max_length=LINK_NAME_MAX)
    map_ids: list[int] = Field(..., min_length=1, max_length=100)
    # Online buyers sign in and have a verified address. Staff can sell to anyone.
    residents_only: bool = False
    # Spots one household may have in a residents-only sale. 0 is no limit.
    household_limit: int = Field(default=0, ge=0, le=100)


class BuyerIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    email: EmailStr = ""
    phone: ShortStr = ""

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return validate_optional_email(v)

    _phone = field_validator("phone")(validate_phone_field)


class HoldIn(BuyerIn):
    period_id: int
    spot_ids: list[int] = Field(..., min_length=1, max_length=MAX_SPOTS_PER_ORDER)


class StaffOrderIn(HoldIn):
    address: NameStr = ""
    payment_method: Literal["check", "cash"] = "check"
    payment_ref: ShortStr = ""
    application_received: bool = False
    answers: dict[int, dict[str, ShortStr]] = Field(default_factory=dict, max_length=MAX_SPOTS_PER_ORDER)


class PaymentIn(BaseModel):
    payment_method: Literal["check", "cash"] = "check"
    payment_ref: ShortStr = ""


class BookingPatch(BaseModel):
    tag_number: ShortStr


class CancelIn(BaseModel):
    refund: bool = False
    refund_ref: ShortStr = ""
