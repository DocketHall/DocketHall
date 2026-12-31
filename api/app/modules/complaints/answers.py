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

from ...answers import LEFT_OUT, NoFields, PublicAnswer
from .values import ComplaintStatus, DocumentCategory, EnforcementStage, IntakeChannel, WorkOrderPriority, WorkOrderStatus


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
    doc_category: DocumentCategory
    is_confidential: bool
    pending_review: bool | None = None
    title: str
    filename: str
    content_type: str
    size_bytes: int
    created_at: str


class ActivityOut(PublicAnswer):
    id: int
    complaint_id: int
    action: str
    is_internal: bool
    note: str
    created_at: str


class PublicComplaintOut(PublicAnswer):
    """A case as the log book shows it. The public views carry no messages or reinspections.

    A fine, the next inspection and a hearing are left out: no public screen shows them, so staff would not know.
    """

    id: int
    complaint_number: str
    intake_channel: IntakeChannel
    is_anonymous: bool
    is_real_property_complaint: bool
    subject_property_address: str
    subject_person_name: str
    ordinance_section: str
    conduct_description: str
    date_observed: str | None
    status: ComplaintStatus
    assisting_agency: str
    investigation_report: str
    nov_issued_at: str
    nov_issuing_official: str
    nov_violation_datetime: str
    nov_required_action: str
    nov_compliance_deadline: str | None
    final_resolution: str
    resolved_at: str
    created_at: str
    updated_at: str
    code_section_id: int | None
    enforcement_stage: EnforcementStage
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

    upload_token: str = LEFT_OUT
    receipt_held_back: bool = False


class WorkOrderOut(PublicAnswer):
    id: int
    work_order_number: str
    category: str
    location: str
    description: str
    priority: WorkOrderPriority
    status: WorkOrderStatus
    reporter_name: str
    completed_at: str
    created_at: str
    updated_at: str
    latitude: float | None
    longitude: float | None
    receipt_held_back: bool = False


class WorkOrderStatusOut(PublicAnswer):
    work_order_number: str
    category: str
    location: str
    priority: WorkOrderPriority
    status: WorkOrderStatus
    assigned_crew: str
    # Staff's answer. Their edit screen says that whoever reported the problem sees it.
    completion_notes: str
    completed_at: str
    created_at: str
