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

"""Request models for the site settings."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from ..values.bounded_types import Phone
from ..values.phone_numbers import validate_listed_phone
from .values import HomeBlogPosition, HomeBlogStyle


def _check_important_numbers(text: str) -> str:
    """Each line is "name | phone number". The footer prints them, so a line without a number to dial is refused."""
    for n, line in enumerate(text.splitlines(), start=1):
        name, _, number = (part.strip() for part in line.partition("|"))
        if not line.strip():
            continue
        try:
            is_complete = bool(name and validate_listed_phone(number))
        except ValueError:
            is_complete = False
        if not is_complete:
            raise ValueError(f'Line {n}: enter a name, a | and a phone number, such as "Water | 651-555-0100"')
    return text


_ImportantNumbers = Annotated[str, Field(max_length=2000), AfterValidator(_check_important_numbers)]


class GeneralPreferencesIn(BaseModel):
    """Site-wide settings. Only the fields sent are changed."""

    city_title: str = Field(default="", max_length=500)
    city_timezone: str | None = Field(default=None, max_length=64)
    alert_enabled: bool = False
    alert_level: Literal["danger", "warning", "info"] = "danger"
    alert_title: str = Field(default="", max_length=500)
    alert_message: str = Field(default="", max_length=20000)
    alert_link_url: str = Field(default="", max_length=500)
    alert_link_label: str = Field(default="", max_length=2000)
    office_address: str = Field(default="", max_length=500)
    office_phone: Phone = ""
    records_law_name: str = Field(default="", max_length=100)
    footer_text: str = Field(default="", max_length=20000)
    footer_important_numbers: _ImportantNumbers = ""
    city_website_url: str = Field(default="", max_length=500)
    city_website_label: str = Field(default="", max_length=500)
    directory_url: str = Field(default="", max_length=500)
    directory_label: str = Field(default="", max_length=500)
    theme_primary: str = Field(default="#2563eb", max_length=32)
    theme_secondary: str = Field(default="#1d4ed8", max_length=32)
    theme_tint: str = Field(default="#e6f0ff", max_length=32)
    theme_bg: str = Field(default="#f3f5f8", max_length=32)
    theme_surface: str = Field(default="#ffffff", max_length=32)
    theme_header_bg: str = Field(default="#ffffff", max_length=32)
    theme_footer_bg: str = Field(default="", max_length=32)
    home_heading: str = Field(default="", max_length=500)
    home_intro_body: str = Field(default="", max_length=200000)
    home_blog_enabled: bool | None = None
    home_blog_count: int | None = None
    home_blog_style: HomeBlogStyle | None = None
    home_blog_position: HomeBlogPosition | None = None
    home_blog_heading: str | None = Field(default=None, max_length=500)
    home_hidden_cards: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=200)

