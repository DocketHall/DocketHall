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

"""The values that a field can have. The web app's types come from these."""

from typing import Literal

GroupStyle = Literal["", "rack"]
BookingStatus = Literal["held", "confirmed", "cancelled", "expired"]
OrderStatus = Literal["held", "awaiting_payment", "confirmed", "cancelled", "expired"]
OrderPaymentStatus = Literal["unpaid", "paid", "partial_refund", "refunded"]
Scene = Literal["", "lake", "road"]

# Who may put themselves on the waiting list of a map.
Waitlist = Literal["", "staff", "residents", "everyone"]

# No column holds these.
SpotFieldType = Literal["text", "select"]
# "kept" is for somebody else: whoever had it last season, or the waiting list. "yours" is kept for the person looking.
SpotState = Literal["open", "taken", "unavailable", "kept", "yours"]
# Whether the person looking can join the waiting list, or what they must do first. "no" when only staff add people.
MayJoin = Literal["yes", "sign_in", "confirm_email", "verify_address", "spots_free", "no"]
