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

from ...answers import LEFT_OUT, Answer
from .values import ExpiryFlag, FoiaStatus, RecordStatus


class StaffRecordFileOut(Answer):
    id: int
    document_id: int
    title: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by: str
    created_at: str


class StaffRecordOut(Answer):
    id: int
    doc_number: str
    category: str
    title: str
    counterparty: str
    effective_date: str
    expiration_date: str
    renewal_notice_days: int
    status: RecordStatus
    tags: str
    notes: str
    is_public: bool
    hidden_as_expired: bool
    auto_unpublish_on_expire: bool
    created_by: str
    created_at: str
    updated_at: str
    expiry_flag: ExpiryFlag
    files: list[StaffRecordFileOut]


class RecordPageOut(Answer):
    items: list[StaffRecordOut]
    expiring_count: int
    categories: list[str]


class FoiaRequestOut(Answer):
    id: int
    request_number: str
    requester_name: str
    requester_email: str
    requester_phone: str
    subject: str
    description: str
    department: str
    status: FoiaStatus
    due_date: str
    assigned_to: str
    fee_estimate: str
    response_notes: str
    fulfillment_filename: str
    fulfilled_at: str | None
    created_at: str
    updated_at: str
    told: str = LEFT_OUT
