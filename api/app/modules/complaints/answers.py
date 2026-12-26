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

"""What the public complaint and 311 endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ...answers import NoFields, PublicAnswer


class ComplaintSettingsOut(PublicAnswer):
    code_citation: str
    privacy_statute: str
    max_compliance_days: int
    hearing_body: str
    hearing_request_days: int
    hearing_instructions: str
    ordinance_presets: list[str]


class DocumentOut(PublicAnswer):
    """A case document. The public log leaves ``pending_review`` out."""

    id: int
    complaint_id: int
    doc_category: str | None
    is_confidential: bool | None
    pending_review: bool | None = None
    title: str | None
    filename: str | None
    content_type: str | None
    size_bytes: int | None
    created_at: str


class ActivityOut(PublicAnswer):
    id: int
    complaint_id: int
    action: str | None
    is_internal: bool | None
    note: str | None
    created_at: str


class PublicComplaintOut(PublicAnswer):
    """A case as the log book shows it. The public views carry no messages or reinspections."""

    id: int
    complaint_number: str | None
    intake_channel: str | None
    is_anonymous: bool | None
    is_real_property_complaint: bool | None
    subject_property_address: str | None
    subject_person_name: str | None
    ordinance_section: str | None
    conduct_description: str | None
    date_observed: str | None
    status: str | None
    assisting_agency: str | None
    investigation_report: str | None
    nov_issued_at: str
    nov_issuing_official: str | None
    nov_violation_datetime: str | None
    nov_required_action: str | None
    nov_compliance_deadline: str | None
    hearing_requested_at: str
    council_meeting_date: str | None
    final_resolution: str | None
    resolved_at: str
    created_at: str
    updated_at: str
    code_section_id: int | None
    enforcement_stage: str
    reinspection_date: str
    citation_amount: str
    citation_issued_at: str
    linked_code_section: NoFields | None
    reinspections: list[NoFields]
    documents: list[DocumentOut]
    activity: list[ActivityOut]
    messages: list[NoFields]


class PublicComplaintLogOut(PublicAnswer):
    items: list[PublicComplaintOut]


class PhotoAddedOut(PublicAnswer):
    added: bool


class FiledComplaintOut(PublicComplaintOut):
    """What the person filing gets back, without the contact details they sent. ``upload_token`` is only for a filing with no account."""

    upload_token: str | None = None
    receipt_held_back: bool = False


class WorkOrderOut(PublicAnswer):
    id: int
    work_order_number: str | None
    category: str | None
    location: str | None
    description: str | None
    priority: str | None
    status: str | None
    reporter_name: str | None
    completed_at: str
    created_at: str
    updated_at: str
    latitude: float | None
    longitude: float | None
    receipt_held_back: bool = False


class WorkOrderStatusOut(PublicAnswer):
    work_order_number: str | None
    category: str | None
    location: str | None
    priority: str | None
    status: str | None
    assigned_crew: str | None
    # Staff's answer. Their edit screen says that whoever reported the problem sees it.
    completion_notes: str | None
    completed_at: str
    created_at: str
