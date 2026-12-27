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


import { useEffect, useMemo, useState } from 'react';
import type { ApiError } from '../../core/api.js';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { validationError } from '../../core/http.js';
import { EMPTY_CHECKLIST, WEB_ONLY_TYPES } from './constants.js';
import { isEdited, riskTokensOf, savedPreview } from './previewContent.js';
import type { AuditItem, Companion, HtmlPreview, PreviewState, ConvertedDocument } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';

/** What the preview dialog shows, and the choices made in it. */
export function usePreviewState(): PreviewState {
  const [publication, setPublication] = useState('alongside');
  const [keepReason, setKeepReason] = useState('');
  const [resolvedGaps, setResolvedGaps] = useState<string[]>([]);
  const [approveError, setApproveError] = useState<unknown>(null);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [sourceUrl, setSourceUrl] = useState('');
  const [htmlPreview, setHtmlPreview] = useState<HtmlPreview | null>(null);
  const [previewTarget, setPreviewTarget] = useState<AuditItem | null>(null);
  const [companion, setCompanion] = useState<Companion | null>(null);
  const [companionBusy, setCompanionBusy] = useState(false);
  const [splitView, setSplitView] = useState(false);
  const [checklist, setChecklist] = useState(EMPTY_CHECKLIST);

  useEffect(() => () => {
    if (sourceUrl) URL.revokeObjectURL(sourceUrl);
  }, [sourceUrl]);

  const riskTokens = useMemo(() => riskTokensOf(htmlPreview), [htmlPreview]);

  const checklistReady = (
    checklist.numbers_dates_checked
    && checklist.headings_tables_order_checked
    && checklist.alt_text_checked
  );

  return {
    publication, setPublication, keepReason, setKeepReason, resolvedGaps, setResolvedGaps, approveError, setApproveError,
    saveError, setSaveError, sourceUrl, setSourceUrl, htmlPreview, previewTarget, setPreviewTarget, companion, setCompanion,
    // Only the preview dialog passes a function, and it is open only while there is a preview to change.
    setHtmlPreview: setHtmlPreview as PreviewState['setHtmlPreview'],
    companionBusy, setCompanionBusy, splitView, setSplitView, checklist, setChecklist, riskTokens, checklistReady,
  };
}

/** What the server had when the editor was opened, with no text when there was no web version yet. */
const savedText = (companion: Companion | null) => ({
  html_content: companion?.html_content ?? '', title: companion?.title ?? '', language: companion?.language,
});

/** Loading, saving, approving and unpublishing the web version of a stored file. */
export function useCompanionReview(preview: PreviewState, { loadAudit, showToast }: { loadAudit: () => Promise<void>; showToast: ShowToast }) {
  const {
    publication, setPublication, keepReason, setKeepReason, resolvedGaps, setResolvedGaps, setApproveError, setSaveError,
    setSourceUrl, htmlPreview, setHtmlPreview, previewTarget, setPreviewTarget, companion, setCompanion,
    setCompanionBusy, setSplitView, checklist, setChecklist, checklistReady,
  } = preview;

  async function showSource(item: AuditItem) {
    try {
      const res = await fetch(`/api/pdf/audit/${item.source_type}/${item.source_id}/file`, { credentials: 'same-origin' });
      if (!res.ok) throw new Error('The source PDF could not be opened.');
      setSourceUrl(URL.createObjectURL(await res.blob()));
      setSplitView(true);
    } catch (err) {
      showToast((err as Error).message || 'The source PDF could not be opened.', 'error');
    }
  }

  /** Show something else in place of the editor, or close it, unless that loses edits the person wants to keep. */
  async function leaveEditor(next: HtmlPreview | null) {
    if (isEdited(htmlPreview) && !(await confirmAction({
      title: 'Discard your edits?',
      message: 'Your edits to this web version are not saved. If you go on, they will be lost.',
      confirmLabel: 'Discard edits',
      cancelLabel: 'Keep editing',
      danger: true,
    }))) return;
    setHtmlPreview(next);
  }

  async function convertStoredPdf(item: AuditItem | null) {
    setCompanionBusy(true);
    try {
      // A conversion is asked for only of a stored file.
      const { source_type, source_id } = item as AuditItem;
      const res = await api<ConvertedDocument>(`/api/pdf/audit/${source_type}/${source_id}/html`);
      setSaveError(null);
      setHtmlPreview({ ...res, loaded_html: res.html });
    } catch (err) {
      showToast((err as Error).message || 'The file could not be converted', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  /** Open the saved version when there is one, because that is what gets approved and published. */
  async function openStoredHtml(item: AuditItem) {
    let existing: Companion | null = null;
    try {
      const res = await api<Companion | null>(`/api/pdf/companions/${item.source_type}/${item.source_id}`);
      if (res?.html_content) existing = res;
    } catch (err) {
      if ((err as ApiError).status !== 404) {
        showToast((err as Error).message || 'The saved web version could not be opened', 'error');
        return;
      }
    }
    setPreviewTarget(item);
    setCompanion(existing);
    setSplitView(false);
    setSourceUrl('');
    setChecklist(EMPTY_CHECKLIST);
    setPublication(WEB_ONLY_TYPES.includes(item.source_type) ? 'web_only' : 'alongside');
    setKeepReason('');
    setResolvedGaps([]);
    setApproveError(null);
    setSaveError(null);
    if (existing) setHtmlPreview(savedPreview(existing));
    else await convertStoredPdf(item);
  }

  async function saveCompanionDraft() {
    if (!previewTarget || !htmlPreview?.html) return;
    if (!htmlPreview.language?.trim()) {
      setSaveError(validationError([{ loc: ['body', 'language'], msg: 'Enter the language of the document, for example en or es.' }]));
      return;
    }
    if (companion?.status === 'approved' && !(await confirmAction({
      title: `Replace the published web version of "${(previewTarget as AuditItem).title}"?`,
      message: 'Saving this replaces the published web version. Residents cannot open it again until the new version is reviewed and approved.',
      confirmLabel: 'Replace with draft',
      danger: true,
    }))) return;
    setCompanionBusy(true);
    setSaveError(null);
    try {
      const saved = await api<Companion>(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          title: htmlPreview.title || previewTarget.title || '',
          language: htmlPreview.language.trim(),
          html_content: htmlPreview.html,
          source_sha256: htmlPreview.source_sha256 || '',
          source_page_count: htmlPreview.page_count || 0,
          generation_method: 'ocr_deterministic',
          used_ocr: Boolean(htmlPreview.used_ocr),
        }),
        opened: savedText(companion),
      });
      setCompanion(saved);
      setHtmlPreview(savedPreview(saved));
      setChecklist(EMPTY_CHECKLIST);
      setResolvedGaps([]);
      showToast('Saved the web version as a draft', 'ok');
      await loadAudit();
    } catch (err) {
      setSaveError(err);
    } finally {
      setCompanionBusy(false);
    }
  }

  async function approveCompanion() {
    if (!previewTarget || !companion || !htmlPreview?.saved || !checklistReady) return;
    if (publication === 'web_only' && !(await confirmAction({
      title: `Publish and retire the PDF of "${previewTarget.title}"?`,
      message: 'Residents will get the web page and can no longer open the PDF. Staff keep the PDF. To make it public again, use Unpublish.',
      confirmLabel: 'Publish and retire the PDF',
    }))) return;
    setCompanionBusy(true);
    try {
      const approved = await api<Companion>(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}/approve`, {
        method: 'POST',
        body: JSON.stringify({
          ...checklist,
          publication,
          keep_pdf_reason: publication === 'alongside' ? keepReason.trim() : '',
          resolved_gaps: resolvedGaps,
        }),
        opened: savedText(companion),
      });
      setApproveError(null);
      setCompanion(approved);
      showToast('Approved and published the web version', 'ok');
      await loadAudit();
    } catch (err) {
      setApproveError(err);
      if ((err as ApiError).status === 409) {
        showToast((err as Error).message, 'error');
        // The source PDF or the saved version changed: show what is stored now, unapproved
        await openStoredHtml(previewTarget);
        await loadAudit();
      }
    } finally {
      setCompanionBusy(false);
    }
  }

  async function unpublishCompanion() {
    if (!(await confirmAction({
      title: `Unpublish the web version of "${(previewTarget as AuditItem).title}"?`,
      // Unpublish is offered only for a saved web version of a stored file.
      message: (companion as Companion).publication === 'web_only'
        ? 'Residents can no longer open the web version, and the PDF it replaced becomes public again. The web version stays here as a draft.'
        : 'Residents can no longer open the web version. The PDF stays public. The web version stays here as a draft.',
      confirmLabel: 'Unpublish',
    }))) return;
    setCompanionBusy(true);
    try {
      const { source_type, source_id } = previewTarget as AuditItem;
      const draft = await api<Companion>(`/api/pdf/companions/${source_type}/${source_id}/unpublish`, { method: 'POST' });
      setCompanion(draft);
      setHtmlPreview(savedPreview(draft));
      setChecklist(EMPTY_CHECKLIST);
      showToast('The web version is no longer public', 'ok');
      await loadAudit();
    } catch (err) {
      showToast((err as Error).message || 'The web version could not be unpublished', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  return { showSource, convertStoredPdf, openStoredHtml, saveCompanionDraft, approveCompanion, unpublishCompanion, leaveEditor };
}
