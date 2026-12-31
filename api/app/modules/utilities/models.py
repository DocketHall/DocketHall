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

"""What the billing screens send."""

from pydantic import BaseModel, Field

from ...values.bounded_types import Email
from .rates import LineItemOverrideIn


class MeterReadingIn(BaseModel):
    meter_id: str = Field("", max_length=64)
    prev_date: str = Field("", max_length=32)
    cur_date: str = Field("", max_length=32)
    prev_read: float = Field(default=0.0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    cur_read: float = Field(default=0.0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)


class GenerateBillIn(BaseModel):
    account_id: int | None = None
    account_number: str = Field("", max_length=64)
    customer_name: str = Field("", max_length=160)
    customer_email: Email = ""
    mailing_address_line1: str = Field("", max_length=200)
    mailing_address_line2: str = Field("", max_length=200)
    service_address: str = Field("", max_length=240)
    billing_cycle: str = Field("1", max_length=32)
    billing_date: str = Field("", max_length=32)
    due_date: str = Field("", max_length=32)
    service_period_from: str = Field("", max_length=32)
    service_period_to: str = Field("", max_length=32)
    previous_balance: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    payments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    adjustments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    meter_readings: list[MeterReadingIn] = Field(default_factory=list, max_length=20)
    total_consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    sewer_consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    line_items_override: list[LineItemOverrideIn] | None = Field(default=None, max_length=100)
    gl_account_code: str = Field("", max_length=64)
