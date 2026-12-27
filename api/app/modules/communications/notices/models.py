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

"""What the notice endpoints accept."""
from typing import Literal

from pydantic import BaseModel, Field

from ....bounded_types import Email, Phone, RequiredText


class NoticeIn(BaseModel):
    title: RequiredText = Field(..., max_length=300)
    category: Literal["news", "public_notice", "bid", "job"] = "news"
    summary: str = Field(default="", max_length=2000)
    body: str = Field(default="", max_length=50000)
    department: str = Field(default="", max_length=120)
    contact_info: str = Field(default="", max_length=500)
    attachment_url: str = Field(default="", max_length=2048)
    attachment_alt: str = Field(default="", max_length=2000)
    expires_at: str | None = Field(default=None, max_length=64)
    deadline_at: str | None = Field(default=None, max_length=64)
    publish_at: str | None = Field(default=None, max_length=64)
    is_pinned: bool = False
    is_published: bool = True
    notify_subscribers: bool = False
    # How many people staff were told this emails. More than that, and they are asked again.
    confirmed_recipients: int = 0


class NoticePatch(BaseModel):
    title: RequiredText | None = Field(default=None, max_length=300)
    category: Literal["news", "public_notice", "bid", "job"] | None = None
    summary: str | None = Field(default=None, max_length=2000)
    body: str | None = Field(default=None, max_length=50000)
    department: str | None = Field(default=None, max_length=120)
    contact_info: str | None = Field(default=None, max_length=500)
    attachment_url: str | None = Field(default=None, max_length=2048)
    attachment_alt: str | None = Field(default=None, max_length=2000)
    expires_at: str | None = Field(default=None, max_length=64)
    deadline_at: str | None = Field(default=None, max_length=64)
    publish_at: str | None = Field(default=None, max_length=64)
    is_pinned: bool | None = None
    is_published: bool | None = None
    notify_subscribers: bool | None = None
    confirmed_recipients: int = 0


class NoticeResponseIn(BaseModel):
    applicant_name: RequiredText = Field(..., max_length=200)
    applicant_email: Email = ""
    applicant_phone: Phone = ""
    organization: str = Field(default="", max_length=200)
    cover_note: str = Field(default="", max_length=5000)

