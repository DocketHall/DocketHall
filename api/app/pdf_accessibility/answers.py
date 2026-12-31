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

"""What the endpoints in this folder answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ..answers import LEFT_OUT, Answer
from .values import (ExemptionType, GenerationMethod, Publication, PublishPolicy, RemediationStatus, TriageStatus, WebVersionStatus)
from ..pdf.answers import PdfCheckOut
from ..pdf.answers import PdfReportOut
from ..pdf.values import ReportSummary


class UploadRemediationOut(Answer):
    filename: str
    changed: bool
    is_tagged: bool
    remediation_scope: str
    remaining_problems: list[str]
    before: PdfReportOut
    after: PdfReportOut
    actions_taken: list[str]
    pdf_base64: str


class ConvertedPageOut(Answer):
    page: int
    paragraphs: list[str]


class ConversionGapOut(Answer):
    id: str
    message: str


class ConvertedDocumentOut(Answer):
    title: str
    page_count: int
    language: str
    source_sha256: str
    unread_pages: list[int]
    warnings: list[str]
    gaps: list[ConversionGapOut]
    from_tags: bool
    used_ocr: bool
    html: str
    pages: list[ConvertedPageOut]


class HumanReviewOut(Answer):
    reviewed_by: str
    reviewed_at: str | None
    note: str


class AuditedPdfOut(Answer):
    source_type: str
    source_id: int | None
    module: str
    check_only: bool
    object_key: str
    title: str
    filename: str
    page_count: int
    is_tagged: bool = LEFT_OUT
    compliant: bool
    summary: ReportSummary
    detail: str = LEFT_OUT
    needs_human_review: bool = LEFT_OUT
    score: int
    checks: list[PdfCheckOut]
    strict_compliant: bool = LEFT_OUT
    strict_blockers: list[str] = LEFT_OUT
    barely_typed_pages: list[int] = LEFT_OUT
    triage_status: TriageStatus
    exempt_reason: str
    archived_label: str
    companion_status: WebVersionStatus | None
    companion_reviewed_by: str
    companion_reviewed_at: str | None
    is_finalized: bool
    priority_score: int
    is_pdf: bool
    human_review: HumanReviewOut | None
    has_original: bool


class PdfAuditSummaryOut(Answer):
    total: int
    scanned: int
    total_available: int
    next_offset: int | None
    has_more: bool
    needs_review: int
    human_reviewed: int
    needs_attention: int
    non_compliant: int
    average_score: int | None
    truncated: bool
    active_needing_attention: int
    companions_approved: int
    companions_stale: int
    archived_exempt: int
    open_requests: int


class PdfAuditOut(Answer):
    summary: PdfAuditSummaryOut
    items: list[AuditedPdfOut]
    warnings: list[str]
    compliance_date: str


class RepairedPdfOut(Answer):
    source_type: str
    source_id: int | None
    is_tagged: bool
    remediation_scope: str
    remaining_problems: list[str]
    before: PdfReportOut
    after: PdfReportOut
    actions_taken: list[str]
    object_key: str
    changed: bool
    original_kept: bool
    web_version_withdrawn: bool
    exemption_revoked: bool


class RemediationRequestOut(Answer):
    id: int
    source_type: str
    source_id: int | None
    document_title: str
    document_url: str
    requester_name: str
    requester_email: str
    notes: str
    status: RemediationStatus
    sla_target_days: int
    due_at: str | None
    due_date: str
    resolution_note: str
    resolved_by: str
    resolved_at: str | None
    created_at: str
    updated_at: str
    requester_phone: str
    web_version_url: str = LEFT_OUT
    result_emailed: bool = LEFT_OUT


class RemediationRequestPageOut(Answer):
    items: list[RemediationRequestOut]


class PdfTriageOut(Answer):
    source_type: str
    source_id: int | None
    triage_status: TriageStatus
    exempt_reason: str
    source_sha256: str
    updated_by: str
    updated_at: str
    exemption_type: ExemptionType
    document_date: str
    conditions: dict[str, bool]


class HumanReviewSavedOut(Answer):
    source_type: str
    source_id: int | None
    reviewed_by: str


class WebVersionSummaryOut(Answer):
    deleted: bool
    source_type: str
    source_id: int | None


class PdfPolicyOut(Answer):
    publish_policy: PublishPolicy
    remediation_sla_days: int
    updated_by: str
    updated_at: str
    compliance_date: str
    contact_name: str
    contact_title: str
    contact_phone: str
    contact_email: str
    remediation_target: str
    response_business_days: int
    warnings: list[str]


class WebVersionOut(Answer):
    id: int
    source_type: str
    source_id: int | None
    source_object_key: str
    source_sha256: str
    source_page_count: int
    title: str
    language: str
    html_content: str
    plain_text: str
    generation_method: GenerationMethod
    used_ocr: bool
    ai_model: str
    review_notes: list[str]
    status: WebVersionStatus
    reviewed_by: str
    reviewed_at: str | None
    published_at: str | None
    created_by: str
    created_at: str
    updated_at: str
    publication: Publication
    keep_pdf_reason: str
    gaps: list[ConversionGapOut]
    conversion_warnings: list[str]
    is_unedited_conversion: bool
    repaired_source_sha256: str
