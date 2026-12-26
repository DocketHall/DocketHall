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

"""What the staff directory endpoints accept."""
from pydantic import BaseModel, Field, field_validator

from ....email_addresses import validate_email_field
from ....phone_numbers import PHONE_ERROR


def _check_listed_phone(value: str | None) -> str | None:
    """A listed number may be short, such as 911, or spelled, such as 555-FOR-HELP, but it has digits to dial."""
    if value and value.strip() and sum(ch.isdigit() for ch in value) < 3:
        raise ValueError(PHONE_ERROR)
    return value


class ContactIn(BaseModel):
    name: str = Field(..., max_length=160)
    title_role: str = Field("", max_length=160)
    department: str = Field("", max_length=160)
    email: str = Field("", max_length=254)
    phone: str = Field("", max_length=64)
    office_hours: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)
    is_elected: bool = False
    sort_order: int = 0
    is_public: bool = True

    _check_phone = field_validator("phone")(_check_listed_phone)
    _check_email = field_validator("email")(validate_email_field)


class ContactPatch(BaseModel):
    name: str | None = Field(None, max_length=160)
    title_role: str | None = Field(None, max_length=160)
    department: str | None = Field(None, max_length=160)
    email: str | None = Field(None, max_length=254)
    phone: str | None = Field(None, max_length=64)
    office_hours: str | None = Field(None, max_length=200)
    notes: str | None = Field(None, max_length=2000)
    is_elected: bool | None = None
    sort_order: int | None = None
    is_public: bool | None = None

    _check_phone = field_validator("phone")(_check_listed_phone)
    _check_email = field_validator("email")(validate_email_field)


class FaqIn(BaseModel):
    question: str = Field(..., max_length=500)
    answer: str = Field("", max_length=10000)
    category: str = Field("General", max_length=100)
    sort_order: int = 0
    is_public: bool = True


class FaqPatch(BaseModel):
    question: str | None = Field(None, max_length=500)
    answer: str | None = Field(None, max_length=10000)
    category: str | None = Field(None, max_length=100)
    sort_order: int | None = None
    is_public: bool | None = None


class ResourceIn(BaseModel):
    name: str = Field(..., max_length=200)
    category: str = Field("Local Business", max_length=100)
    description: str = Field("", max_length=5000)
    address: str = Field("", max_length=300)
    phone: str = Field("", max_length=64)
    email: str = Field("", max_length=254)
    website_url: str = Field("", max_length=2048)
    hours: str = Field("", max_length=300)
    is_featured: bool = False
    sort_order: int = 0
    is_public: bool = True

    _check_phone = field_validator("phone")(_check_listed_phone)
    _check_email = field_validator("email")(validate_email_field)


class ResourcePatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    address: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=64)
    email: str | None = Field(None, max_length=254)
    website_url: str | None = Field(None, max_length=2048)
    hours: str | None = Field(None, max_length=300)
    is_featured: bool | None = None
    sort_order: int | None = None
    is_public: bool | None = None

    _check_phone = field_validator("phone")(_check_listed_phone)
    _check_email = field_validator("email")(validate_email_field)


class BoardMemberIn(BaseModel):
    board_name: str = Field(..., max_length=160)
    seat_name: str = Field("", max_length=160)
    member_name: str = Field("", max_length=160)
    email: str = Field("", max_length=254)
    term_start: str = Field("", max_length=32)
    term_end: str = Field("", max_length=32)
    is_vacant: bool = False
    is_public: bool = True
    sort_order: int = 0
    notes: str = Field("", max_length=2000)

    _check_email = field_validator("email")(validate_email_field)


class BoardMemberPatch(BaseModel):
    board_name: str | None = Field(None, max_length=160)
    seat_name: str | None = Field(None, max_length=160)
    member_name: str | None = Field(None, max_length=160)
    email: str | None = Field(None, max_length=254)
    term_start: str | None = Field(None, max_length=32)
    term_end: str | None = Field(None, max_length=32)
    is_vacant: bool | None = None
    is_public: bool | None = None
    sort_order: int | None = None
    notes: str | None = Field(None, max_length=2000)

    _check_email = field_validator("email")(validate_email_field)


class LocationIn(BaseModel):
    name: str = Field(..., max_length=200)
    category: str = Field("Park & Trail", max_length=100)
    description: str = Field("", max_length=5000)
    address: str = Field("", max_length=300)
    hours: str = Field("", max_length=300)
    phone: str = Field("", max_length=64)
    email: str = Field("", max_length=254)
    website_url: str = Field("", max_length=2048)
    amenities: str = Field("", max_length=2000)
    ada_accessible: bool = False
    latitude: float | None = Field(None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(None, ge=-180.0, le=180.0, allow_inf_nan=False)
    sort_order: int = 0
    is_public: bool = True

    _check_phone = field_validator("phone")(_check_listed_phone)
    _check_email = field_validator("email")(validate_email_field)


class LocationPatch(BaseModel):
    name: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    address: str | None = Field(None, max_length=300)
    hours: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=64)
    email: str | None = Field(None, max_length=254)
    website_url: str | None = Field(None, max_length=2048)
    amenities: str | None = Field(None, max_length=2000)
    ada_accessible: bool | None = None
    latitude: float | None = Field(None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(None, ge=-180.0, le=180.0, allow_inf_nan=False)
    sort_order: int | None = None
    is_public: bool | None = None

    _check_phone = field_validator("phone")(_check_listed_phone)
    _check_email = field_validator("email")(validate_email_field)
