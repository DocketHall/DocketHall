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

from pydantic import JsonValue

from ...answers import LEFT_OUT, Answer
from .response_models import ChecklistDocumentOut, CustomFieldOut, PortalSettingsOut
from .values import (AgencyApprovalState, ApproverRole, ContractorRegistration, ContractorStanding, PerformedBy, AsBuiltStatus, CertificateState, ChecklistStatus, ClockStart, ComplianceDue, ComplianceResult, ComplianceStatus, ConditionKind, ConditionState, ContractorStatus, ExpirationRule, FeeCategory, FeeEntryType, FeeItemStatus, HoldStep, InspectionResult, InspectionState, LinkDirection, LinkType, OccupancyCertificate, PermitKind, PermitPaymentStatus, PermitStatus, PricingMode, RenewalKind, RevokedFrom, StepStatus, Urgency)
from ...payments.values import BillType


class AiChecksOut(Answer):
    completeness: bool
    code_check: bool


class PermitReviewOut(Answer):
    id: int
    check_type: str
    model: str
    report: str
    created_by: str
    created_at: str
    is_current: bool = LEFT_OUT


class AiStateOut(Answer):
    enabled: bool
    configured: bool
    checks: AiChecksOut
    reviews: list[PermitReviewOut]
    up_to_date: AiChecksOut


class EvaluationOut(Answer):
    review: PermitReviewOut
    cached: bool = LEFT_OUT
    message: str = LEFT_OUT


class DocumentChecklistOut(Answer):
    name: str
    required: bool
    note: str
    built_in: bool
    done: bool


class FeeEntryOut(Answer):
    id: int
    permit_id: int
    entry_type: FeeEntryType
    description: str
    amount_cents: int
    payment_method: str
    reference_number: str
    recorded_by: str
    notes: str
    category: FeeCategory
    status: FeeItemStatus
    invoice_ref: str
    invoice_date: str | None
    paid_fee_id: int | None
    paid_at: str | None
    created_at: str
    owed_cents: int


class FeeOnBillOut(Answer):
    reference_number: str
    payment_status: str
    owed_cents: int
    text: str


class FeeSummaryOut(Answer):
    fees_assessed_cents: int
    waivers_cents: int
    payments_cents: int
    refunds_cents: int
    balance_due_cents: int
    overpaid_cents: int
    escrow_deposited_cents: int
    escrow_refunded_cents: int
    escrow_held_cents: int
    escrow_charged_cents: int
    escrow_shortfall_cents: int
    escrow_shortfall_due_cents: int
    not_collected_cents: int
    escrow_required_cents: int
    escrow_due_cents: int


class LinkedPermitOut(Answer):
    link_id: int
    permit_id: int
    permit_number: str
    permit_type_name: str
    permit_use_name: str
    status: PermitStatus
    property_address: str
    project_name: str
    direction: LinkDirection
    link_type: LinkType
    notes: str


class PermitActivityLogOut(Answer):
    id: int
    action: str
    actor: str
    note: str
    created_at: str


class PermitDocumentOut(Answer):
    id: int
    permit_id: int
    doc_category: str
    title: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by: str
    created_at: str
    inspection_id: int | None
    checklist_item: str
    revision_round: int
    is_superseded: bool


class ContractorDocumentOut(Answer):
    id: int
    contractor_id: int
    doc_category: str
    title: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by: str
    created_at: str
    revision_round: int
    is_superseded: bool


class PermitChecklistDetailOut(Answer):
    item: str
    note: str = LEFT_OUT
    status: ChecklistStatus
    notes: str | None = None


class PermitInspectionOut(Answer):
    id: int
    permit_id: int
    inspection_type: str
    scheduled_date: str
    requested_window: str
    inspector: str
    result: InspectionResult
    state: InspectionState
    state_words: str
    notes: str
    checklist: list[PermitChecklistDetailOut]
    signature_data: str
    signed_by: str
    completed_at: str | None
    created_at: str
    can_cancel: bool = LEFT_OUT
    permit_number: str = LEFT_OUT
    property_address: str = LEFT_OUT
    permit_type_name: str = LEFT_OUT


class PermitMessageOut(Answer):
    id: int
    permit_id: int
    sender_username: str
    sender_role: str
    is_internal: bool
    body: str
    created_at: str


class PermitWatcherOut(Answer):
    user_id: int
    username: str
    role: str
    email: str


class AgencyApprovalOut(Answer):
    id: int
    agency: str
    is_required: bool
    received_on: str
    approval_number: str
    expires_on: str
    state: AgencyApprovalState


class PermitConditionOut(Answer):
    id: int
    kind: ConditionKind
    description: str
    hold_step: HoldStep
    met_on: str
    document_number: str
    state: ConditionState


class PermitWorkflowStepOut(Answer):
    id: int
    permit_id: int
    step_name: str
    department: str
    assigned_to: str
    status: StepStatus
    notes: str
    completed_at: str | None
    created_at: str


class StatutoryClockOut(Answer):
    applies: bool
    type_days: int | None
    type_days_extended: int | None
    days_allowed: int | None
    days_if_extended: int | None
    started: bool
    statutory_days: int | None
    deadline_date: str
    days_remaining: int | None
    urgency: Urgency
    counted_from: ClockStart = LEFT_OUT
    start_date: str = LEFT_OUT
    extended: bool = LEFT_OUT


class AbuttingOwnerOut(Answer):
    name: str
    address: str
    parcel_id: str = LEFT_OUT


class PlanningDataOut(Answer):
    """What a planning permit adds. Neighbors' details and the agenda item are for staff only."""

    complete_date: str = LEFT_OUT
    extension_notice_date: str = LEFT_OUT
    zoning_district: str = LEFT_OUT
    neighbor_notice_sent_date: str = LEFT_OUT
    planning_commission_date: str = LEFT_OUT
    public_hearing_date: str = LEFT_OUT
    council_hearing_date: str = LEFT_OUT
    hearing_time: str = LEFT_OUT
    hearing_place: str = LEFT_OUT
    hearing_comments_to: str = LEFT_OUT
    conditions_of_approval: str = LEFT_OUT
    extended_60_days: bool = LEFT_OUT
    # Its own numbers of days to decide. Nothing means those of its type, and 0 no deadline.
    decision_days: int | None = None
    decision_days_extended: int | None = None
    abutting_owners: list[AbuttingOwnerOut] = LEFT_OUT
    agenda_backlog_id: int = LEFT_OUT


class PermitSummaryOut(Answer):
    """One line of a list of permits: what it shows, and what its filters ask about."""

    id: int
    permit_number: str
    permit_type_name: str
    permit_use_name: str
    permit_kind: PermitKind
    applicant_name: str
    applicant_email: str
    applicant_phone: str
    property_address: str
    suite_name: str
    parcel_id: str
    status: PermitStatus
    assigned_to: str
    created_at: str | None
    submitted_at: str | None
    expires_at: str | None
    renewable: bool
    statutory_clock: StatutoryClockOut
    renewal_revoked: bool
    missing_documents: list[str]
    workflow_steps: list[PermitWorkflowStepOut]
    fee_summary: FeeSummaryOut


class PermitDetailOut(Answer):
    id: int
    permit_number: str
    applicant_user_id: int | None
    applicant_username: str
    permit_type_id: int | None
    permit_use_id: int | None
    permit_type_name: str
    permit_use_name: str
    applicant_name: str
    applicant_email: str
    applicant_phone: str
    property_address: str
    building_name: str
    suite_name: str
    parcel_id: str
    owner_name: str
    contractor_name: str
    contractor_license: str
    project_description: str
    estimated_value: str
    estimated_value_cents: int | None
    accepted_terms: bool
    status: PermitStatus
    fee_amount: str
    fee_amount_cents: int | None
    payment_status: PermitPaymentStatus
    review_notes: str
    reviewed_by: str
    assigned_to: str
    created_at: str | None
    submitted_at: str | None
    updated_at: str | None
    issued_at: str | None
    closed_at: str | None
    expires_at: str | None
    permit_kind: PermitKind
    renewed_from_id: int | None
    renewable: bool
    revocation_reason: str
    revoked_from_status: RevokedFrom
    project_name: str
    custom_data: dict[str, JsonValue]
    planning_data: PlanningDataOut
    contractor_id: int | None
    as_built_status: AsBuiltStatus
    as_built_approved_by: str
    as_built_approved_at: str | None
    parcel_verified: bool
    assessment_final_date: str | None
    requires_as_built: bool
    as_built_undecided: bool
    as_built_criteria: list[str]
    as_built_criteria_met: list[str]
    as_built_requirements_text: str
    as_built_approver_role: ApproverRole
    as_built_approver_job: str
    performed_by: PerformedBy
    contractor_standing: ContractorStanding
    contractor_registration: ContractorRegistration
    certificate_override_at: str | None
    statutory_clock: StatutoryClockOut
    renewal_revoked: bool
    purchased: bool
    can_withdraw: bool
    entered_by: str
    linked_permits: list[LinkedPermitOut]
    unmet_prerequisites: list[LinkedPermitOut]
    documents: list[PermitDocumentOut]
    document_checklist: list[DocumentChecklistOut]
    missing_documents: list[str]
    workflow_steps: list[PermitWorkflowStepOut]
    agency_approvals: list[AgencyApprovalOut]
    outstanding_agencies: list[str]
    conditions: list[PermitConditionOut]
    conditions_before_issue: list[str]
    conditions_before_closing: list[str]
    inspections: list[PermitInspectionOut]
    certificate_of_occupancy: OccupancyCertificate
    closing_inspection_issues: list[str]
    certificate_name: str
    messages: list[PermitMessageOut]
    activity_log: list[PermitActivityLogOut]
    as_built_deciders: list[str]
    as_built_note: str
    fee_entries: list[FeeEntryOut]
    fee_summary: FeeSummaryOut
    payment_text: str
    fee_on_bill: FeeOnBillOut | None
    unassessed_listed_fee: str
    watchers: list[PermitWatcherOut]
    what_next: str
    told: str = LEFT_OUT


class CalculatedFeesOut(Answer):
    """What the fees would be, before they are put on the ledger."""

    base_fee_dollars: float
    plan_review_fee_dollars: float
    total_fee_dollars: float
    basis: str


class AssessorRowOut(Answer):
    permit_number: str
    file_date: str
    status: str
    closed_date: str
    permit_type: str
    permit_date: str
    owner_name: str
    owner_address: str
    project_value: float
    project_description: str
    assessment_final_date: str | None
    parcel_id: str
    property_address: str
    work_type: str
    estimated_value: str
    issued_date: str


class AssessorReportOut(Answer):
    city_title: str
    rows: list[AssessorRowOut]
    count: int
    total_project_value: float
    cut_short: bool


class PermitWorkflowTemplateOut(Answer):
    step_name: str
    department: str
    assigned_to: str


class StaffPermitTypeOut(Answer):
    id: int
    name: str
    description: str
    sort_order: int
    is_active: bool
    kind: PermitKind
    expiration_rule: ExpirationRule
    required_fields: list[str]
    custom_fields: list[CustomFieldOut]
    workflow_template: list[PermitWorkflowTemplateOut] = LEFT_OUT
    pricing_mode: PricingMode
    base_fee_cents: int | None
    state_surcharge_cents: int
    auto_issue_on_payment: bool
    requires_as_built: bool
    as_built_criteria: list[str]
    as_built_requirements_text: str
    as_built_approver_role: ApproverRole
    contractor_registration: ContractorRegistration
    decision_days: int | None
    decision_days_extended: int | None
    comes_with_purchase: bool = LEFT_OUT


class StaffPermitUseOut(Answer):
    id: int
    permit_type_id: int
    name: str
    description: str
    fee_note: str
    sort_order: int
    gl_account_code: str = LEFT_OUT
    upfront_fee_cents: int | None
    extra_documents: list[ChecklistDocumentOut]
    custom_fields: list[CustomFieldOut]
    requires_plans: bool
    requires_coi: bool
    requires_survey: bool
    gives_occupancy: bool
    is_active: bool
    fee_amount: str
    fee_text: str
    fee_formula: str
    # What an application is charged at once, or None; whether that depends on the project value; and what applicants read.
    charged_cents: int | None
    asks_value: bool
    apply_fee_text: str
    escrow_cents: int


class StaffCatalogOut(Answer):
    """An applicant is sent the public one: without account codes and the steps that staff follow."""

    settings: PortalSettingsOut
    types: list[StaffPermitTypeOut]
    uses: list[StaffPermitUseOut]


class UsePriceOut(Answer):
    fee_text: str


class ComplianceProgramOut(Answer):
    id: int
    program_type: str
    property_address: str
    parcel_id: str
    unit_count: int
    owner_name: str
    local_agent_name: str
    local_agent_phone: str
    local_agent_email: str
    cycle_months: int
    last_inspected_date: str
    next_inspection_date: str
    last_result: ComplianceResult
    inspector: str
    certificate_number: str
    status: ComplianceStatus
    notes: str
    due_status: ComplianceDue
    days_until_due: int | None
    certificate_state: CertificateState
    certificate_override_at: str | None
    created_at: str
    updated_at: str
    told: str = LEFT_OUT


class ContractorOut(Answer):
    id: int
    license_number: str
    business_name: str
    license_type: str
    contact_name: str = LEFT_OUT
    email: str = LEFT_OUT
    phone: str = LEFT_OUT
    address: str = LEFT_OUT
    license_expires_at: str = LEFT_OUT
    insurance_carrier: str = LEFT_OUT
    insurance_policy_no: str = LEFT_OUT
    insurance_expires_at: str = LEFT_OUT
    bond_amount: str = LEFT_OUT
    bond_expires_at: str = LEFT_OUT
    status: ContractorStatus
    notes: str = LEFT_OUT
    coi_filename: str = LEFT_OUT
    coi_content_type: str = LEFT_OUT
    coi_size_bytes: int = LEFT_OUT
    coi_on_file: bool
    insured: bool
    documents: list[ContractorDocumentOut] = LEFT_OUT
    compliant: bool
    expiring_soon: bool
    compliance_issues: list[str]
    created_at: str | None = None
    updated_at: str | None = None
    told: str = LEFT_OUT


class ContractorCheckOut(Answer):
    matched: bool
    compliant: bool
    issues: list[str]
    contractor: ContractorOut | None
    message: str = LEFT_OUT


class RegisteredContractorOut(Answer):
    id: int
    license_number: str
    business_name: str
    license_type: str
    coi_on_file: bool
    compliant: bool
    insurance_expired: bool


class ContractorMatchOut(Answer):
    id: int
    business_name: str
    license_number: str
    status: ContractorStatus
    # Otherwise only the business name is the same.
    same_license: bool


class ContractorMatchesOut(Answer):
    matches: list[ContractorMatchOut]
    can_register: bool


class ContractorInvitationOut(Answer):
    told: str


class ContractorPermitOut(Answer):
    id: int
    permit_number: str
    permit_type_name: str
    property_address: str
    status: PermitStatus
    created_at: str


class MyContractorOut(Answer):
    contractor: ContractorOut | None


class NextStepOut(Answer):
    text: str
    tab: str


class NextStepsOut(Answer):
    target: str
    left: list[NextStepOut]
    told: str


class LedgerRowOut(Answer):
    permit_number: str
    permit_type: str
    name: str
    contractor_name: str
    contractor_license: str
    project_address: str
    date_issued: str
    date_finaled: str
    valuation: float
    city_fee: float
    city_fee_75: float
    plan_check_fee: float
    plan_check_fee_75: float
    surcharge: float
    paid: float
    is_paid: bool
    paid_mark: str


class LedgerSettingsOut(Answer):
    city_fee_split: float
    plan_check_split: float
    surcharge_rate: float
    min_surcharge: float
    include_contractor_license: bool
    include_valuation: bool
    include_city_fee_split: bool
    include_plan_check: bool
    include_plan_check_split: bool
    include_surcharge: bool
    include_paid: bool
    include_date_finaled: bool


class LedgerTotalsOut(Answer):
    valuation: float
    city_fee: float
    city_fee_75: float
    plan_check_fee: float
    plan_check_fee_75: float
    surcharge: float
    paid: float
    total_inspector_fees: float


class LedgerReportOut(Answer):
    city_title: str
    year: int
    quarter: int | None
    period_label: str
    config: LedgerSettingsOut
    rows: list[LedgerRowOut]
    totals: LedgerTotalsOut


class InspectorRowOut(Answer):
    permit_number: str
    property_address: str
    contact: str
    permit_type: str
    scope_summary: str
    issued_date: str
    pending_inspections: str
    as_built_status: str
    latest_note: str
    status: str


class InspectorReportOut(Answer):
    rows: list[InspectorRowOut]
    count: int
    cut_short: bool


class LinkCandidateOut(Answer):
    id: int
    permit_number: str
    permit_type_name: str
    permit_use_name: str
    property_address: str
    project_name: str
    status: PermitStatus


class DigestSentOut(Answer):
    sent: bool
    items: int
    summary: list[str] = LEFT_OUT


class CodeEnforcementOut(Answer):
    id: int
    complaint_number: str
    subject_property_address: str
    ordinance_section: str
    status: str
    enforcement_stage: str
    nov_compliance_deadline: str
    reinspection_date: str
    citation_amount: str
    conduct_description: str
    created_at: str | None


class ParcelInspectionOut(Answer):
    id: int
    permit_id: int
    permit_number: str
    inspection_type: str
    scheduled_date: str
    inspector: str
    result: str
    notes: str
    completed_at: str | None


class ParcelOut(Answer):
    id: int | None
    parcel_id: str
    address: str
    building_name: str
    suite_name: str
    owner_name: str
    lot: str
    block: str
    section: str
    notes: str
    zoning_district: str
    latitude: float | None
    longitude: float | None


class ParcelPermitOut(Answer):
    id: int
    permit_number: str
    permit_type_name: str
    permit_use_name: str
    status: str
    applicant_name: str
    contractor_name: str
    contractor_license: str
    property_address: str
    parcel_id: str
    estimated_value: str
    fee_amount: str
    payment_status: str
    submitted_at: str | None
    issued_at: str | None


class PermitSurveyOut(Answer):
    id: int
    property_id: int
    permit_id: int | None
    permit_number: str
    survey_type: str
    survey_date: str | None
    surveyor_name: str
    filename: str
    notes: str
    uploaded_by: str
    created_at: str


class PropertyProfileOut(Answer):
    found: bool
    parcel: ParcelOut
    permits: list[ParcelPermitOut]
    surveys: list[PermitSurveyOut]
    inspections: list[ParcelInspectionOut]
    compliance_programs: list[ComplianceProgramOut]
    code_enforcement: list[CodeEnforcementOut]


class MapParcelOut(Answer):
    id: int
    parcel_id: str
    address: str
    owner_name: str
    zoning_district: str
    latitude: float | None
    longitude: float | None
    active_permits: int
    open_code_cases: int | None


class RemindersSentOut(Answer):
    sent_count: int
    skipped_count: int
    unsent_count: int
    recipients: list[str]


class RenewalCountsOut(Answer):
    total: int
    business_licenses: int
    compliance_programs: int
    contractors: int


class RenewalOut(Answer):
    category: RenewalKind
    category_label: str
    source_id: int
    reference: str
    bill_reference: str
    bill_type: BillType
    entity_name: str
    email: str
    address: str
    description: str
    fee_cents: int | None
    expires_at: str | None
    days_remaining: int
    bill_exists: bool
    payment_status: str
    bill_amount: str


class UpcomingRenewalsOut(Answer):
    days_ahead: int
    summary: RenewalCountsOut
    items: list[RenewalOut]


class RenewalsGeneratedOut(Answer):
    days_ahead: int
    total_upcoming: int
    created_bills: int
    skipped_existing: int
    emailed: int
    items: list[RenewalOut]


class ComplianceCountsOut(Answer):
    total: int
    overdue: int
    due_soon: int
    ok: int


class ContractorCountsOut(Answer):
    total: int
    compliant: int
    blocked: int
    expiring_soon: int


class EnforcementCountsOut(Answer):
    total: int | None
    open: int | None
    overdue: int | None


class InspectionCountsOut(Answer):
    scheduled: int
    passed: int
    failed: int
    partial: int


class MonthCountOut(Answer):
    month: str
    count: int
    estimated_value: float


class StatusCountOut(Answer):
    status: str
    count: int


class TypeCountOut(Answer):
    type: str
    count: int


class PermitReportOut(Answer):
    total: int
    open: int
    issued: int
    avg_turnaround_days: float | None
    total_estimated_value: float
    by_status: list[StatusCountOut]
    by_type: list[TypeCountOut]
    by_month: list[MonthCountOut]
    statutory_overdue: int
    statutory_warning: int


class RevenueOut(Answer):
    fees_assessed_cents: int
    waivers_cents: int
    payments_cents: int
    refunds_cents: int
    balance_due_cents: int
    overpaid_cents: int
    escrow_deposited_cents: int
    escrow_refunded_cents: int
    escrow_held_cents: int
    escrow_charged_cents: int
    escrow_shortfall_cents: int
    escrow_shortfall_due_cents: int
    not_collected_cents: int


class PermitReportSummaryOut(Answer):
    permits: PermitReportOut
    revenue: RevenueOut
    inspections: InspectionCountsOut
    contractors: ContractorCountsOut
    compliance_programs: ComplianceCountsOut
    code_enforcement: EnforcementCountsOut


class AssignableStaffOut(Answer):
    id: int
    username: str
    role: str
    title: str
    email: str


class CsvImportOut(Answer):
    imported: int
    skipped: int
    errors: list[str]


class LatestSurveyOut(Answer):
    id: int
    survey_type: str
    survey_date: str | None
    year: int
    surveyor_name: str
    filename: str
    permit_number: str


class SurveyLookupOut(Answer):
    count: int
    latest: LatestSurveyOut | None
