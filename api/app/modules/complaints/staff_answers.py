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
from .values import AssetCondition, AssetStatus, ComplaintStatus, DocumentCategory, EnforcementStage, IntakeChannel, ReinspectionOutcome, WorkOrderPriority, WorkOrderStatus


class AssetSummaryOut(Answer):
    total: int
    operational: int
    needs_attention: int
    pm_due: int
    pm_to_order: int


class ComplaintAssetOut(Answer):
    id: int
    asset_tag: str
    name: str
    category: str
    location: str
    status: AssetStatus
    condition: AssetCondition
    manufacturer: str
    model_serial: str
    installed_date: str
    warranty_expires: str
    maintenance_interval_days: int
    last_maintained_at: str
    next_maintenance_due: str
    is_pm_due: bool
    notes: str
    created_at: str
    updated_at: str
    open_work_orders: int
    total_work_orders: int


class AssetPageOut(Answer):
    summary: AssetSummaryOut
    items: list[ComplaintAssetOut]


class StaffWorkOrderOut(Answer):
    id: int
    work_order_number: str
    source_complaint_id: int | None
    category: str
    asset_id: str
    location: str
    description: str
    priority: WorkOrderPriority
    status: WorkOrderStatus
    assigned_crew: str
    estimated_cost: str
    reporter_name: str
    reporter_email: str
    completion_notes: str
    completed_at: str
    created_at: str
    updated_at: str
    latitude: float | None
    longitude: float | None
    asset_record_id: int | None
    has_photo: bool
    told: str = LEFT_OUT


class MaintenanceOrdersOut(Answer):
    created_count: int
    work_orders: list[StaffWorkOrderOut]


class ComplaintActivityOut(Answer):
    id: int
    complaint_id: int
    action: str
    actor_username: str = LEFT_OUT
    is_internal: bool
    note: str
    created_at: str


class ComplaintDocumentOut(Answer):
    id: int
    complaint_id: int
    doc_category: DocumentCategory
    is_confidential: bool
    pending_review: bool
    title: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by: str = LEFT_OUT
    created_at: str


class ComplaintMessageOut(Answer):
    id: int
    complaint_id: int
    sender_username: str
    sender_role: str
    is_internal: bool
    body: str
    created_at: str


class ComplaintWorkOrderOut(Answer):
    id: int
    work_order_number: str
    status: str


class LinkedCodeSectionOut(Answer):
    id: int
    section_number: str
    title: str
    summary: str
    chapter_number: str
    chapter_title: str


class ReinspectionOut(Answer):
    id: int
    complaint_id: int
    inspect_date: str
    inspector: str
    outcome: ReinspectionOutcome
    notes: str
    created_at: str


class StaffComplaintOut(Answer):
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
    hearing_requested_at: str = LEFT_OUT
    council_meeting_date: str = LEFT_OUT
    final_resolution: str
    resolved_at: str
    created_at: str
    updated_at: str
    code_section_id: int | None
    enforcement_stage: EnforcementStage
    reinspection_date: str = LEFT_OUT
    citation_amount: str = LEFT_OUT
    citation_issued_at: str = LEFT_OUT
    linked_code_section: LinkedCodeSectionOut | None
    reinspections: list[ReinspectionOut]
    documents: list[ComplaintDocumentOut]
    activity: list[ComplaintActivityOut]
    messages: list[ComplaintMessageOut]
    complainant_user_id: int | None = None
    complainant_username: str = LEFT_OUT
    complainant_name: str = LEFT_OUT
    complainant_email: str = LEFT_OUT
    complainant_phone: str = LEFT_OUT
    complainant_address: str = LEFT_OUT
    assigned_to: str = LEFT_OUT
    internal_notes: str = LEFT_OUT
    nov_observed_violation: str = LEFT_OUT
    can_view_private: bool = LEFT_OUT
    restricted_document_count: int = LEFT_OUT
    work_orders: list[ComplaintWorkOrderOut] = LEFT_OUT
    told: str = LEFT_OUT
    complainant_emailed: bool = LEFT_OUT
    upload_token: str = LEFT_OUT


class ServiceRequestOut(Answer):
    work_order_number: str
    category: str
    location: str
    status: WorkOrderStatus


class MyComplaintsOut(Answer):
    items: list[StaffComplaintOut]
    service_requests: list[ServiceRequestOut]


class ComplaintStatsOut(Answer):
    total: int
    open_count: int
    overdue_nov_count: int
    avg_resolution_days: float | None


class ComplaintPageOut(Answer):
    items: list[StaffComplaintOut]
    stats: ComplaintStatsOut


class ReinspectionQueueOut(Answer):
    id: int
    complaint_number: str
    subject_property_address: str
    ordinance_section: str
    enforcement_stage: EnforcementStage
    reinspection_date: str
    nov_compliance_deadline: str | None
    assigned_to: str
    status: ComplaintStatus
    is_overdue: bool
