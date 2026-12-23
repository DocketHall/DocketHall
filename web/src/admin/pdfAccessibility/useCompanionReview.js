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
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { EMPTY_CHECKLIST, WEB_ONLY_TYPES } from './constants.js';
import { riskTokensOf, savedPreview } from './previewContent.js';

/** What the preview dialog shows, and the choices made in it. */
export function usePreviewState() {
  const [publication, setPublication] = useState('alongside');
  const [keepReason, setKeepReason] = useState('');
  const [resolvedGaps, setResolvedGaps] = useState([]);
  const [approveError, setApproveError] = useState(null);
  const [sourceUrl, setSourceUrl] = useState('');
  const [htmlPreview, setHtmlPreview] = useState(null);
  const [previewTarget, setPreviewTarget] = useState(null);
  const [companion, setCompanion] = useState(null);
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
    sourceUrl, setSourceUrl, htmlPreview, setHtmlPreview, previewTarget, setPreviewTarget, companion, setCompanion,
    companionBusy, setCompanionBusy, splitView, setSplitView, checklist, setChecklist, riskTokens, checklistReady,
  };
}

/** Loading, saving and approving the accessible version of a stored PDF. */
export function useCompanionReview(preview, { loadAudit, showToast }) {
  const {
    publication, setPublication, keepReason, setKeepReason, resolvedGaps, setResolvedGaps, setApproveError,
    setSourceUrl, htmlPreview, setHtmlPreview, previewTarget, setPreviewTarget, companion, setCompanion,
    setCompanionBusy, setSplitView, checklist, setChecklist, checklistReady,
  } = preview;

  async function showSource(item) {
    try {
      const res = await fetch(`/api/pdf/audit/${item.source_type}/${item.source_id}/file`, { credentials: 'same-origin' });
      if (!res.ok) throw new Error('The source PDF could not be opened.');
      setSourceUrl(URL.createObjectURL(await res.blob()));
      setSplitView(true);
    } catch (err) {
      showToast(err.message || 'The source PDF could not be opened.', 'error');
    }
  }

  async function convertStoredPdf(item) {
    setCompanionBusy(true);
    try {
      setHtmlPreview(await api(`/api/pdf/audit/${item.source_type}/${item.source_id}/html`));
    } catch (err) {
      showToast(err.message || 'Failed to generate accessible HTML', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  /** Open the saved version when there is one, because that is what gets approved and published. */
  async function openStoredHtml(item) {
    let existing = null;
    try {
      const res = await api(`/api/pdf/companions/${item.source_type}/${item.source_id}`);
      if (res?.html_content) existing = res;
    } catch (err) {
      if (err.status !== 404) {
        showToast(err.message || 'Failed to open the saved accessible HTML', 'error');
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
    if (existing) setHtmlPreview(savedPreview(existing));
    else await convertStoredPdf(item);
  }

  async function saveCompanionDraft() {
    if (!previewTarget || !htmlPreview?.html) return;
    if (companion?.status === 'approved' && !(await confirmAction({
      title: 'Replace the published version?',
      message: 'Saving this conversion replaces the published accessible version. Residents cannot open it again until the new version is reviewed and approved.',
      confirmLabel: 'Replace with draft',
      danger: true,
    }))) return;
    setCompanionBusy(true);
    try {
      const saved = await api(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          title: htmlPreview.title || previewTarget.title || '',
          language: htmlPreview.language || 'en-US',
          html_content: htmlPreview.html,
          source_sha256: htmlPreview.source_sha256 || '',
          source_page_count: htmlPreview.page_count || 0,
          generation_method: 'ocr_deterministic',
          used_ocr: Boolean(htmlPreview.used_ocr),
        }),
      });
      setCompanion(saved);
      setHtmlPreview(savedPreview(saved));
      setChecklist(EMPTY_CHECKLIST);
      showToast('Saved accessible HTML companion as draft', 'ok');
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to save companion draft', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  async function approveCompanion() {
    if (!previewTarget || !companion || !htmlPreview?.saved || !checklistReady) return;
    setCompanionBusy(true);
    try {
      const approved = await api(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}/approve`, {
        method: 'POST',
        body: JSON.stringify({
          ...checklist,
          expected_updated_at: companion.updated_at || '',
          publication,
          keep_pdf_reason: publication === 'alongside' ? keepReason.trim() : '',
          resolved_gaps: resolvedGaps,
        }),
      });
      setApproveError(null);
      setCompanion(approved);
      showToast('Approved and published accessible HTML companion', 'ok');
      await loadAudit();
    } catch (err) {
      setApproveError(err);
      showToast(err.message || 'Failed to approve companion', 'error');
      if (err.status === 409) {
        // The source PDF or the saved version changed: show what is stored now, unapproved
        await openStoredHtml(previewTarget);
        await loadAudit();
      }
    } finally {
      setCompanionBusy(false);
    }
  }

  return { showSource, convertStoredPdf, openStoredHtml, saveCompanionDraft, approveCompanion };
}
