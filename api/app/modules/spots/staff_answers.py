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


from ...answers import Answer
from .answers import SpotFieldOut
from .values import BookingStatus, GroupStyle, OrderPaymentStatus, OrderStatus, Scene, Waitlist


class SpotOut(Answer):
    id: int
    label: str
    row: int
    col: int
    is_blocked: bool


class SpotGroupOut(Answer):
    id: int
    label: str
    pos_row: int
    pos_col: int
    price_cents: int | None
    spots: list[SpotOut]


class SpotMapOut(Answer):
    id: int
    name: str
    description: str
    permit_type_id: int | None
    is_active: bool
    sort_order: int
    groups: list[SpotGroupOut]
    scene_above: Scene
    scene_below: Scene
    group_style: GroupStyle
    waitlist: Waitlist


class PermitTypeChoiceOut(Answer):
    id: int
    name: str


class StaffSpotPeriodOut(Answer):
    id: int
    name: str
    sales_open_at: str
    sales_close_at: str | None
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
    residents_only: bool
    household_limit: int
    renewals_from_id: int | None
    renewals_until: str
    renewals_most_seasons: int
    renewals_open: bool
    on_sale: bool
    sales_closed: bool
    map_ids: list[int]
    has_shown_map: bool


class WaitlistEntryOut(Answer):
    id: int
    place: int
    name: str
    email: str
    phone: str
    note: str
    staff_note: str
    joined_on: str
    # The last spot offered. "" when none was.
    offered_spot: str
    offered_period: str
    offered_until: str
    # Whether it is still kept for them.
    offer_open: bool


class SpotRenewalOut(Answer):
    """A spot that somebody had last season and may have again."""

    spot_id: int
    spot_label: str
    map_name: str
    buyer_name: str
    buyer_email: str
    buyer_phone: str
    # How many seasons in a row they have had it, this far.
    seasons: int
    # Somebody has reserved it for the new season: as a rule, they did.
    reserved: bool


class RenewalsRemindedOut(Answer):
    emailed: int


class SpotsReleasedOut(Answer):
    released: bool | int


class SpotBookingOut(Answer):
    id: int
    spot_id: int
    spot_label: str
    map_id: int
    map_name: str
    price_cents: int
    status: BookingStatus
    answers: dict[str, str]
    tag_number: str
    permit_id: int | None
    refunded_cents: int


class SpotOrderOut(Answer):
    id: int
    order_number: str
    period_id: int
    buyer_name: str
    buyer_email: str
    buyer_phone: str
    buyer_address: str
    total_cents: int
    status: OrderStatus
    payment_status: OrderPaymentStatus
    payment_method: str
    payment_ref: str
    price_reason: str
    has_attachment: bool
    attachment_name: str
    created_at: str
    pay_by: str
    bookings: list[SpotBookingOut]


class SavedTagOut(Answer):
    id: int
    tag_number: str
