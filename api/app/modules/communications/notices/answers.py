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

"""What the public notice endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ....answers import PublicAnswer


class PublicNoticeOut(PublicAnswer):
    id: int
    title: str
    category: str
    summary: str
    body: str
    department: str
    contact_info: str
    attachment_url: str
    publish_at: str | None
    expires_at: str | None
    deadline_at: str | None
    deadline_passed: bool
    is_pinned: bool
    is_published: bool
    created_at: str | None
    updated_at: str | None
    attachment_alt: str
    attachment_filename: str
    # 0 when it is not known: a link to another site, or a file from before sizes were kept.
    attachment_size_bytes: int


class NoticeResponseReceiptOut(PublicAnswer):
    id: int
    notice_id: int
    response_type: str
    applicant_name: str
    created_at: str | None
    receipt_held_back: bool = False
