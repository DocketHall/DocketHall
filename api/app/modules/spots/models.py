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

from pydantic import BaseModel, Field

from ...values.bounded_types import Email, NameStr, Phone, RequiredText, ShortStr, TextStr
from ...registry.reserve_links import LINK_NAME_MAX
from .values import GroupStyle, Scene, SpotFieldType, Waitlist

MAX_SPOTS_PER_ORDER = 50


class FieldDef(BaseModel):
    key: str = Field(..., max_length=40, pattern=r"^[a-z][a-z0-9_]*$")
    label: RequiredText = Field(..., max_length=120)
    type: SpotFieldType = "text"
    options: list[ShortStr] = Field(default_factory=list, max_length=50)
    required: bool = False




class MapIn(BaseModel):
    name: RequiredText = Field(..., max_length=200)
    description: TextStr = ""
    permit_type_id: int | None = None
    is_active: bool = True
    sort_order: int = Field(default=0, ge=-10000, le=10000)
    scene_above: Scene = ""
    scene_below: Scene = ""
    group_style: GroupStyle = ""
    waitlist: Waitlist = ""


class MapPatch(BaseModel):
    name: RequiredText | None = Field(default=None, max_length=200)
    description: TextStr | None = None
    permit_type_id: int | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=-10000, le=10000)
    scene_above: Scene | None = None
    scene_below: Scene | None = None
    group_style: GroupStyle | None = None
    waitlist: Waitlist | None = None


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
    label: RequiredText | None = Field(default=None, max_length=24)
    is_blocked: bool | None = None


class PeriodIn(BaseModel):
    name: RequiredText = Field(..., max_length=200)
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
    # The season whose holders can have the same spots again before anyone else, until when, and for how many seasons
    # in a row. 0 is no limit.
    renewals_from_id: int | None = None
    renewals_until: str = Field(default="", max_length=32)
    renewals_most_seasons: int = Field(default=0, ge=0, le=50)


class BuyerIn(BaseModel):
    name: RequiredText = Field(..., max_length=200)
    email: Email = ""
    phone: Phone = ""



class HoldIn(BuyerIn):
    period_id: int
    spot_ids: list[int] = Field(..., min_length=1, max_length=MAX_SPOTS_PER_ORDER)


class StaffOrderIn(HoldIn):
    address: NameStr = ""
    payment_method: Literal["check", "cash"] = "check"
    payment_ref: ShortStr = ""
    # A lower price for each spot, or 0, and why. Without it the price of the season counts.
    reduced_price_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    price_reason: str = Field(default="", max_length=200)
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


class WaitlistJoinIn(BaseModel):
    """Somebody who puts themselves on a waiting list. Their email address is the one of their account."""

    name: RequiredText = Field(..., max_length=200)
    phone: Phone = ""
    note: str = Field(default="", max_length=500)


class WaitlistEntryIn(BuyerIn):
    note: str = Field(default="", max_length=500)
    staff_note: str = Field(default="", max_length=500)
    # Blank is today. An earlier day is for a list that was kept on paper.
    joined_on: str = Field(default="", max_length=10)


class WaitlistEntryPatch(BaseModel):
    name: RequiredText | None = Field(default=None, max_length=200)
    email: Email | None = None
    phone: Phone | None = None
    note: str | None = Field(default=None, max_length=500)
    staff_note: str | None = Field(default=None, max_length=500)
    joined_on: str | None = Field(default=None, max_length=10)


class OfferIn(BaseModel):
    period_id: int
    spot_id: int
    # City-local wall clock time.
    until: str = Field(..., max_length=32)
