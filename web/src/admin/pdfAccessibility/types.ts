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
  status: string;
  label: string;
  detail?: string;
}

export interface Report {
  summary?: string;
  checks?: Check[];
}

export interface AuditItem {
  source_type: string;
  source_id: number;
  title: string;
  filename: string;
  module: string;
  summary: string;
  checks?: Check[];
  companion_status?: string;
  triage_status?: string;
  exempt_reason?: string;
  check_only?: boolean;
  is_finalized?: boolean;
  is_pdf?: boolean;
  is_tagged?: boolean;
  has_original?: boolean;
  human_review?: { reviewed_by: string; note?: string } | null;
}

export interface AuditTotals {
  total?: number;
  scanned?: number;
  needs_review?: number;
  human_reviewed?: number;
  needs_attention?: number;
  non_compliant?: number;
  active_needing_attention?: number;
  companions_approved?: number;
  companions_stale?: number;
  archived_exempt?: number;
  average_score?: number;
  open_requests?: number;
  total_available?: number;
  has_more?: boolean;
  next_offset?: number;
}

export type ExemptionType = 'archived_web' | 'preexisting_document';

export interface Exemption {
  exemption_type: ExemptionType;
  document_date: string;
  conditions: Record<string, boolean>;
}

export interface RepairReport {
  title: string;
  changed?: boolean;
  actions_taken?: string[];
  remaining_problems?: string[];
  web_version_withdrawn?: boolean;
  exemption_revoked?: boolean;
}

export interface RemediationRequest {
  id: number;
  status: string;
  document_title: string;
  document_url?: string;
  notes?: string;
  resolution_note?: string;
  requester_name?: string;
  requester_email?: string;
  requester_phone?: string;
  sla_target_days: number;
  due_date?: string;
  web_version_url?: string;
}

/** The publishing policy and contact details (`/api/pdf/settings`). */
export interface PolicySettings {
  publish_policy?: string;
  remediation_sla_days?: number;
  compliance_date?: string;
  contact_name?: string;
  contact_title?: string;
  contact_phone?: string;
  contact_email?: string;
  remediation_target?: string;
  warnings?: string[];
}

/** What the upload-time check says about a chosen file. */
export interface UploadCheck {
  compliant?: boolean;
  summary?: string;
  is_tagged?: boolean;
}

/** An uploaded file after its metadata and text layer were fixed. */
export interface UploadRemediation {
  before?: Report;
  after?: Report;
  actions_taken?: string[];
  remaining_problems?: string[];
  remediation_scope?: string;
  is_tagged?: boolean;
  pdf_base64?: string;
  filename?: string;
}

/** Something the conversion left out. */
export interface Gap {
  id: string;
  message: string;
}

/** A saved web version. */
export interface Companion {
  status: string;
  title: string;
  language?: string;
  html_content: string;
  source_sha256?: string;
  repaired_source_sha256?: string;
  source_page_count?: number;
  used_ocr?: boolean;
  published_at?: string | null;
  updated_at?: string | null;
  publication?: string;
  is_unedited_conversion?: boolean;
  conversion_warnings?: string[];
  gaps?: Gap[];
}

/** What the preview dialog shows: a saved web version, or a conversion that is not saved. */
export interface HtmlPreview {
  saved?: boolean;
  editing?: boolean;
  from_tags?: boolean;
  title?: string;
  page_count?: number;
  used_ocr?: boolean;
  html?: string;
  loaded_html?: string;
  warnings?: string[];
  language?: string;
  source_sha256?: string;
  gaps?: Gap[];
  pages?: { page: number; paragraphs?: string[] }[];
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
