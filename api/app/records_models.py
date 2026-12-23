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

"""What the public records endpoints answer, for the generated API description.

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from .answers import Answer


class RecordFileOut(Answer):
    id: int
    document_id: int
    title: str | None
    filename: str | None
    content_type: str | None
    size_bytes: int | None
    uploaded_by: str | None
    created_at: str | None
    web_page_url: str | None = None
    web_only: bool | None = None
    archived: bool | None = None


class RecordOut(Answer):
    id: int
    doc_number: str | None
    category: str | None
    title: str | None
    counterparty: str | None
    effective_date: str | None
    expiration_date: str
    renewal_notice_days: int
    status: str | None
    tags: str | None
    notes: str | None
    is_public: bool
    auto_unpublish_on_expire: bool
    created_by: str | None
    created_at: str | None
    updated_at: str | None
    expiry_flag: str
    files: list[RecordFileOut]


class RecordsRequestReceiptOut(Answer):
    request_number: str | None
    subject: str | None
    status: str | None
    due_date: str | None
    created_at: str | None


class RecordsRequestStatusOut(Answer):
    request_number: str | None
    subject: str | None
    department: str | None
    status: str | None
    due_date: str | None
    fee_estimate: str | None
    response_notes: str | None
    fulfillment_filename: str
    fulfilled_at: str | None
    created_at: str | None
