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

"""What the form and poll endpoints accept."""
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from ....email_addresses import normalize_forward_emails, validate_email_field
from ....phone_numbers import validate_phone_field
from .questions import MAX_ANSWERS


class FormIn(BaseModel):
    title: str = Field(..., max_length=200)
    slug: str = Field("", max_length=100)
    form_kind: Literal["form", "poll"] = "form"
    description: str = Field("", max_length=5000)
    fields: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    allow_anonymous: bool = True
    show_poll_results: bool = True
    closes_at: str | None = Field(None, max_length=32)
    is_public: bool = True
    sort_order: int = 0
    forward_emails: str = Field("", max_length=2000)

    @field_validator("forward_emails")
    @classmethod
    def _validate_forward_emails(cls, v: str) -> str:
        return normalize_forward_emails(v)


class FormPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    form_kind: Literal["form", "poll"] | None = None
    description: str | None = Field(None, max_length=5000)
    fields: list[dict[str, Any]] | None = Field(None, max_length=100)
    allow_anonymous: bool | None = None
    show_poll_results: bool | None = None
    closes_at: str | None = Field(None, max_length=32)
    is_public: bool | None = None
    sort_order: int | None = None
    forward_emails: str | None = Field(None, max_length=2000)

    @field_validator("forward_emails")
    @classmethod
    def _validate_forward_emails(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_forward_emails(v)


class FormSubmitIn(BaseModel):
    submitter_name: str = Field("", max_length=160)
    submitter_email: str = Field("", max_length=200)
    submitter_phone: str = Field("", max_length=60)
    responses: dict[str, Any] = Field(default_factory=dict, max_length=MAX_ANSWERS)

    _validate_email = field_validator("submitter_email")(validate_email_field)
    _validate_phone = field_validator("submitter_phone")(validate_phone_field)


class SubmissionPatch(BaseModel):
    status: Literal["new", "reviewed", "archived"] | None = None
    staff_notes: str | None = Field(None, max_length=5000)
