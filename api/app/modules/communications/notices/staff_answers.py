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

from ....answers import LEFT_OUT, Answer
from .values import NoticeCategory, ResponseType


class StaffNoticeOut(Answer):
    id: int
    title: str
    category: NoticeCategory
    summary: str
    body: str
    department: str
    contact_info: str
    attachment_url: str
    publish_at: str
    expires_at: str | None
    deadline_at: str | None
    is_pinned: bool
    is_published: bool
    created_at: str
    updated_at: str
    attachment_alt: str
    attachment_filename: str
    attachment_size_bytes: int
    created_by: str
    notify_subscribers: bool
    past_hide_date: bool = LEFT_OUT


class NoticeResponseOut(Answer):
    id: int
    notice_id: int
    response_type: ResponseType
    applicant_name: str
    applicant_email: str
    applicant_phone: str
    organization: str
    cover_note: str
    created_at: str


class NoticeResponsePageOut(Answer):
    items: list[NoticeResponseOut]
