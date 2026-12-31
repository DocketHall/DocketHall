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

import type {
  AuditedPdfOut,
  ConversionGapOut,
  ConvertedDocumentOut,
  PdfAuditOut,
  PdfAuditSummaryOut,
  PdfCheckOut,
  PdfPolicyOut,
  PdfReportOut,
  PdfUploadCheckOut,
  RemediationRequestOut,
  RepairedPdfOut,
  UploadRemediationOut,
  WebVersionOut,
} from '../../core/apiTypes/index.js';

/** Stored PDFs, their web versions and residents' requests (api/app/pdf_accessibility/). */

export type Check = PdfCheckOut;

export type ReportSummary = 'Needs human review' | 'Needs Attention' | 'Non-Compliant';

/**
 * What the automatic checks say about one file (api/app/pdf/check_report.py). A file that could not be
 * read or checked has no `is_tagged`, `detail` or `needs_human_review`.
 */
export type Report = PdfReportOut;

/** One stored file in `/api/pdf/audit`: its report and what is known about the document. */
export type AuditItem = AuditedPdfOut;

export type AuditTotals = PdfAuditSummaryOut;

/** `/api/pdf/audit`. */
export type AuditAnswer = PdfAuditOut;

export type ExemptionType = 'archived_web' | 'preexisting_document';

export interface Exemption {
  exemption_type: ExemptionType;
  document_date: string;
  conditions: Record<string, boolean>;
}

/** `POST /api/pdf/audit/remediate`. */
export type RepairAnswer = RepairedPdfOut;

/** A repair's answer with the title of the file, which the screen adds. */
export interface RepairReport extends RepairAnswer {
  title: string;
}

/** A resident's request as staff see it (api/app/pdf_accessibility/remediation_requests.py). */
export type RemediationRequest = RemediationRequestOut;

/** The publishing policy and contact details (`/api/pdf/settings`). */
export type PolicySettings = PdfPolicyOut;

/** What the upload-time check says about a chosen file (`/api/pdf/check`). */
export type UploadCheck = PdfUploadCheckOut;

/** An uploaded file after its metadata and text layer were fixed (`/api/pdf/remediate`). */
export type UploadRemediation = UploadRemediationOut;

/** Something the conversion left out. */
export type Gap = ConversionGapOut;

/** A saved web version (api/app/pdf_accessibility/web_version_routes.py, `_companion_view`). */
export type Companion = WebVersionOut;

/** A conversion that is not saved (`/api/pdf/accessible-html` and `/api/pdf/audit/{type}/{id}/html`). */
export type ConvertedDocument = ConvertedDocumentOut;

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
}
