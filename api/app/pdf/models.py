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

"""What the public accessibility endpoints answer, for the generated API description.

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from ..answers import Answer


class AccessibilityContactOut(Answer):
    contact_name: str
    contact_title: str
    contact_phone: str
    contact_email: str
    remediation_target: str
    response_business_days: int


class RemediationRequestReceiptOut(Answer):
    id: int
    source_type: str
    source_id: int | None
    document_title: str
    document_url: str
    requester_name: str
    requester_email: str
    notes: str
    status: str
    sla_target_days: int
    due_at: str | None
    resolution_note: str
    resolved_by: str
    resolved_at: str | None
    created_at: str | None
    updated_at: str | None
    requester_phone: str
    message: str
    reply_possible: bool
    confirmation_emailed: bool
    due_date: str


class ArchivedDocumentOut(Answer):
    source_type: str
    source_id: int
    title: str | None
    document_date: str
    exemption_type: str
    label: str
    url: str


class ArchiveOut(Answer):
    items: list[ArchivedDocumentOut]
    contact: AccessibilityContactOut


class PublicCompanionLinkOut(Answer):
    """``web_only`` is on approved companions, ``message`` on those being updated."""

    source_type: str
    source_id: int
    title: str
    url: str
    web_only: bool | None = None
    message: str | None = None


class PublicCompanionsOut(Answer):
    items: list[PublicCompanionLinkOut]
    updating: list[PublicCompanionLinkOut]


class PublicCompanionOut(Answer):
    source_type: str
    source_id: int
    title: str
    language: str
    html_content: str
    source_page_count: int
    used_ocr: bool
    reviewed_at: str | None
    published_at: str | None
    publication: str
    is_archived_exempt: bool
    archived_label: str
