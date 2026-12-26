/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/** Stored PDFs, their web versions and residents' requests (api/app/pdf_accessibility/). */

export interface Check {
  id: string;
  status: 'pass' | 'warn' | 'fail';
  label: string;
  detail: string;
}

export type ReportSummary = 'Needs human review' | 'Needs Attention' | 'Non-Compliant';

/**
 * What the automatic checks say about one file (api/app/pdf/check_report.py). A file that could not be
 * read or checked has no `is_tagged`, `detail` or `needs_human_review`.
 */
export interface Report {
  filename: string;
  page_count: number;
  compliant: boolean;
  summary: ReportSummary;
  score: number;
  checks: Check[];
  is_tagged?: boolean;
  detail?: string;
  needs_human_review?: boolean;
  strict_compliant?: boolean;
  strict_blockers?: string[];
}

export type TriageStatus = 'active' | 'archive_candidate' | 'archived_exempt';

export type WebVersionStatus = 'draft' | 'approved' | 'stale' | 'archived';

/** One stored file in `/api/pdf/audit`: its report and what is known about the document. */
export interface AuditItem extends Report {
  source_type: string;
  source_id: number;
  title: string;
  module: string;
  object_key: string;
  check_only: boolean;
  triage_status: TriageStatus;
  exempt_reason: string;
  archived_label: string;
  companion_status: WebVersionStatus | null;
  companion_reviewed_by: string;
  companion_reviewed_at: string | null;
  is_finalized: boolean;
  priority_score: number;
  is_pdf: boolean;
  has_original: boolean;
  human_review: { reviewed_by: string; reviewed_at: string; note: string } | null;
}

export interface AuditTotals {
  total: number;
  scanned: number;
  needs_review: number;
  human_reviewed: number;
  needs_attention: number;
  non_compliant: number;
  active_needing_attention: number;
  companions_approved: number;
  companions_stale: number;
  archived_exempt: number;
  /** Null when no file was checked. */
  average_score: number | null;
  open_requests: number;
  total_available: number;
  has_more: boolean;
  next_offset: number | null;
  /** A limit on bytes or time ended the scan early. */
  truncated: boolean;
}

/** `/api/pdf/audit`. */
export interface AuditAnswer {
  items: AuditItem[];
  summary: AuditTotals;
  warnings: string[];
  compliance_date: string;
}

export type ExemptionType = 'archived_web' | 'preexisting_document';

export interface Exemption {
  exemption_type: ExemptionType;
  document_date: string;
  conditions: Record<string, boolean>;
}

/** `POST /api/pdf/audit/remediate`. */
export interface RepairAnswer {
  source_type: string;
  source_id: number;
  is_tagged: boolean;
  remediation_scope: string;
  remaining_problems: string[];
  before: Report;
  after: Report;
  actions_taken: string[];
  object_key: string;
  changed: boolean;
  original_kept: boolean;
  web_version_withdrawn: boolean;
  exemption_revoked: boolean;
}

/** A repair's answer with the title of the file, which the screen adds. */
export interface RepairReport extends RepairAnswer {
  title: string;
}

export type RequestStatus = 'open' | 'in_progress' | 'fulfilled' | 'declined';

/** A resident's request as staff see it (api/app/pdf_accessibility/remediation_requests.py). */
export interface RemediationRequest {
  id: number;
  source_type: string;
  source_id: number | null;
  status: RequestStatus;
  document_title: string;
  document_url: string;
  notes: string;
  resolution_note: string;
  resolved_by: string;
  resolved_at: string | null;
  requester_name: string;
  requester_email: string;
  requester_phone: string;
  sla_target_days: number;
  due_at: string | null;
  /** The day in the city's time zone, or "". */
  due_date: string;
  created_at: string;
  updated_at: string;
  /** Sent with the list only, not with the answer to a change. */
  web_version_url?: string;
}

/** `PATCH /api/pdf/remediation-requests/{id}`. */
export interface UpdatedRemediationRequest extends RemediationRequest {
  result_emailed: boolean;
}

/** The publishing policy and contact details (`/api/pdf/settings`). */
export interface PolicySettings {
  publish_policy: 'advisory' | 'strict';
  remediation_sla_days: number;
  updated_by: string;
  updated_at: string | null;
  compliance_date: string;
  contact_name: string;
  contact_title: string;
  contact_phone: string;
  contact_email: string;
  remediation_target: string;
  response_business_days: number;
  warnings: string[];
}

/** What the upload-time check says about a chosen file (`/api/pdf/check`). */
export interface UploadCheck extends Report {
  problems: string[];
}

/** An uploaded file after its metadata and text layer were fixed (`/api/pdf/remediate`). */
export interface UploadRemediation {
  filename: string;
  /** False when nothing in the file needed to change, so the same file comes back. */
  changed: boolean;
  is_tagged: boolean;
  remediation_scope: string;
  remaining_problems: string[];
  before: Report;
  after: Report;
  actions_taken: string[];
  pdf_base64: string;
}

/** Something the conversion left out. */
export interface Gap {
  id: string;
  message: string;
}

/** A saved web version (api/app/pdf_accessibility/web_version_routes.py, `_companion_view`). */
export interface Companion {
  id: number;
  source_type: string;
  source_id: number;
  source_object_key: string;
  source_sha256: string;
  source_page_count: number;
  title: string;
  language: string;
  html_content: string;
  plain_text: string;
  generation_method: 'ocr_deterministic' | 'ai_draft' | 'manual';
  used_ocr: boolean;
  ai_model: string;
  review_notes: string[];
  status: WebVersionStatus;
  reviewed_by: string;
  reviewed_at: string | null;
  published_at: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
  publication: 'alongside' | 'web_only';
  keep_pdf_reason: string;
  gaps: Gap[];
  conversion_warnings: string[];
  is_unedited_conversion: boolean;
  /** "" unless the version is out of date only because its PDF was repaired. */
  repaired_source_sha256: string;
}

/** A conversion that is not saved (`/api/pdf/accessible-html` and `/api/pdf/audit/{type}/{id}/html`). */
export interface ConvertedDocument {
  title: string;
  page_count: number;
  language: string;
  source_sha256: string;
  unread_pages: number[];
  warnings: string[];
  gaps: Gap[];
  from_tags: boolean;
  used_ocr: boolean;
  html: string;
  pages: { page: number; paragraphs: string[] }[];
}

/**
 * What the preview dialog shows: a conversion, or a saved web version, which fills in only some of the
 * same fields.
 */
export interface HtmlPreview extends Partial<ConvertedDocument> {
  saved?: boolean;
  editing?: boolean;
  loaded_html?: string;
}

export interface Checklist {
  numbers_dates_checked: boolean;
  headings_tables_order_checked: boolean;
  alt_text_checked: boolean;
  visual_keyboard_checked: boolean;
  review_note: string;
}

/** The state of `usePreviewState` in useCompanionReview.ts. */
export interface PreviewState {
  htmlPreview: HtmlPreview | null;
  setHtmlPreview: (next: HtmlPreview | null | ((prev: HtmlPreview) => HtmlPreview)) => void;
  previewTarget: AuditItem | null;
  setPreviewTarget: (target: AuditItem | null) => void;
  companion: Companion | null;
  setCompanion: (companion: Companion | null) => void;
  companionBusy: boolean;
  setCompanionBusy: (busy: boolean) => void;
  splitView: boolean;
  setSplitView: (next: boolean | ((prev: boolean) => boolean)) => void;
  sourceUrl: string;
  setSourceUrl: (url: string) => void;
  riskTokens: string[];
  saveError: unknown;
  approveError: unknown;
  checklist: Checklist;
  setChecklist: (next: Checklist | ((prev: Checklist) => Checklist)) => void;
  checklistReady: boolean;
  resolvedGaps: string[];
  setResolvedGaps: (next: string[] | ((prev: string[]) => string[])) => void;
  publication: string;
  setPublication: (value: string) => void;
  keepReason: string;
  setKeepReason: (value: string) => void;
  setSaveError: (error: unknown) => void;
  setApproveError: (error: unknown) => void;
}

/** Everything the preview dialog is given: that state, and the actions of `useCompanionReview`. */
export interface PreviewProps extends PreviewState {
  htmlPreview: HtmlPreview; // the dialog is open only while there is one
  uploadBlobUrl: string;
  showSource: (item: AuditItem) => unknown;
  convertStoredPdf: (item: AuditItem | null) => unknown;
  saveCompanionDraft: () => unknown;
  approveCompanion: () => unknown;
  unpublishCompanion: () => unknown;
  leaveEditor: (next: HtmlPreview | null) => unknown;
}
