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

"""What staff and residents send."""
from pydantic import BaseModel, Field, field_validator

from ...email_addresses import validate_email_field
from ...phone_numbers import validate_phone_field


class RecordCreateIn(BaseModel):
    doc_number: str = Field(default="", max_length=120)
    category: str = Field(default="Resolution", max_length=120)
    title: str = Field(..., max_length=300)
    counterparty: str = Field(default="", max_length=300)
    effective_date: str = Field(default="", max_length=64)
    expiration_date: str = Field(default="", max_length=64)
    renewal_notice_days: int = Field(default=30, ge=0, le=3650)
    status: str = Field(default="active", max_length=32)
    tags: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=20000)
    is_public: bool = False
    auto_unpublish_on_expire: bool = False


class RecordPatchIn(BaseModel):
    doc_number: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=120)
    title: str | None = Field(default=None, max_length=300)
    counterparty: str | None = Field(default=None, max_length=300)
    effective_date: str | None = Field(default=None, max_length=64)
    expiration_date: str | None = Field(default=None, max_length=64)
    renewal_notice_days: int | None = Field(default=None, ge=0, le=3650)
    status: str | None = Field(default=None, max_length=32)
    tags: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=20000)
    is_public: bool | None = None
    auto_unpublish_on_expire: bool | None = None


class FoiaRequestIn(BaseModel):
    # Every contact detail is optional: a city may not be allowed to ask who wants a record.
    requester_name: str = Field(default="", max_length=200)
    requester_email: str = Field(default="", max_length=254)
    requester_phone: str = Field(default="", max_length=40)
    subject: str = Field(..., max_length=300)
    description: str = Field(default="", max_length=5000)
    department: str = Field(default="City Clerk", max_length=120)

    _validate_email = field_validator("requester_email")(validate_email_field)
    _validate_phone = field_validator("requester_phone")(validate_phone_field)

    @field_validator("requester_name", "subject", "department")
    @classmethod
    def _on_one_line(cls, value: str) -> str:
        """These go in the subject and the headings of emails, where a line break is not allowed."""
        return " ".join(value.split())


class FoiaRequestPatch(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    assigned_to: str | None = Field(default=None, max_length=120)
    due_date: str | None = Field(default=None, max_length=64)
    fee_estimate: str | None = Field(default=None, max_length=120)
    response_notes: str | None = Field(default=None, max_length=10000)
