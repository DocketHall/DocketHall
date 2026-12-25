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

import { useState } from 'react';
import type React from 'react';
import type { ApiError } from '../../core/api.js';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { EMPTY_EXEMPTION, TRIAGE_LABELS } from './constants.js';
import type { useAudit } from './useAudit.js';
import type { AuditItem, Exemption, RepairReport, RepairAnswer } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';

interface ActionContext {
  loadAudit: () => Promise<void>;
  showToast: ShowToast;
}

const keyOf = (item: AuditItem) => `${item.source_type}:${item.source_id}`;
const triageUrl = (item: AuditItem) => `/api/pdf/triage/${item.source_type}/${item.source_id}`;

/** Sorting files into active, archive candidates and exempt ones, one at a time or several together. */
function useTriage({ loadAudit, auditItems, showToast }: ActionContext & { auditItems: AuditItem[] }) {
  const [triageBusyKey, setTriageBusyKey] = useState('');
  const [exemptModal, setExemptModal] = useState<AuditItem | null>(null);
  const [exemptError, setExemptError] = useState<unknown>(null);
  const [exemptReason, setExemptReason] = useState('');
  const [exemption, setExemption] = useState(EMPTY_EXEMPTION);
  const [chosen, setChosen] = useState<string[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkResult, setBulkResult] = useState('');
  // A file that is no longer listed, or was made exempt, is not changed unseen
  const selectable = auditItems.filter((it) => it.triage_status !== 'archived_exempt');
  const selected = chosen.filter((key) => selectable.some((it) => keyOf(it) === key));

  async function put(item: AuditItem, body: { triage_status: string; exempt_reason: string } & Partial<Exemption>) {
    setTriageBusyKey(keyOf(item));
    try {
      await api(triageUrl(item), { method: 'PUT', body: JSON.stringify(body) });
      showToast(`"${item.title}" is now: ${TRIAGE_LABELS[body.triage_status]}`, 'ok');
    } finally {
      setTriageBusyKey('');
    }
  }

  async function saveExemption(e: React.FormEvent) {
    e.preventDefault();
    if (triageBusyKey) return;
    setExemptError(null);
    try {
      // The form that submits is shown only for a chosen file.
      await put(exemptModal as AuditItem, { triage_status: 'archived_exempt', exempt_reason: exemptReason.trim(), ...exemption });
    } catch (err) {
      setExemptError(err);
      return;
    }
    setExemptModal(null);
    await loadAudit();
  }

  async function saveTriage(item: AuditItem, nextStatus: string) {
    if (nextStatus === 'archived_exempt') {
      setExemptReason(item.exempt_reason || '');
      setExemption(EMPTY_EXEMPTION);
      setExemptError(null);
      setExemptModal(item);
      return;
    }
    if (item.triage_status === 'archived_exempt' && !(await confirmAction({
      title: 'Remove the exemption?',
      message: `The exemption of "${item.title}" and its reason will be removed. To exempt the file again, somebody must confirm every condition again.`,
      confirmLabel: 'Remove exemption',
      danger: true,
    }))) return;
    try {
      await put(item, { triage_status: nextStatus, exempt_reason: '' });
      await loadAudit();
    } catch (err) {
      showToast((err as Error).message || 'The triage status could not be saved', 'error');
    }
  }

  function toggleSelected(key: string) {
    setBulkResult('');
    setChosen((keys) => (keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key]));
  }

  async function bulkTriage(nextStatus: string) {
    const items = selectable.filter((it) => selected.includes(keyOf(it)));
    const failed: AuditItem[] = [];
    let reason = '';
    setBulkBusy(true);
    for (const item of items) {
      try {
        await api(triageUrl(item), { method: 'PUT', body: JSON.stringify({ triage_status: nextStatus, exempt_reason: '' }) });
      } catch (err) {
        failed.push(item);
        reason = (err as Error).message;
      }
    }
    setChosen(failed.map(keyOf));
    setBulkResult(
      `${items.length - failed.length} set to ${TRIAGE_LABELS[nextStatus]}.`
      + (failed.length ? ` ${failed.length} not changed: ${failed.map((it) => it.title).join(', ')}. ${reason}` : ''),
    );
    setBulkBusy(false);
    await loadAudit();
  }

  return {
    triageBusyKey, exemptModal, setExemptModal, exemptError, exemptReason, setExemptReason, exemption, setExemption,
    saveExemption, saveTriage, selected, toggleSelected, bulkBusy, bulkResult, bulkTriage,
  };
}

/** What a repair undoes, in the words of the question asked first. */
function lostByRepair(item: AuditItem) {
  return [
    item.companion_status === 'approved' && 'The published web version goes offline until somebody approves it again. If it replaced the PDF, the PDF is public again.',
    item.triage_status === 'archived_exempt' && 'The exemption is removed, because it covers only the unchanged file.',
  ].filter(Boolean);
}

/** Fixing a stored file's title and text layer. */
function useRepair({ loadAudit, showToast }: ActionContext) {
  const [remediatingKey, setRemediatingKey] = useState('');
  const [repairResult, setRepairResult] = useState<RepairReport | null>(null);

  async function remediateStored(item: AuditItem) {
    const lost = lostByRepair(item);
    if (lost.length && !(await confirmAction({
      title: 'Change this file?',
      message: `Fixing "${item.title}" changes the file. ${lost.join(' ')}`,
      confirmLabel: 'Fix the file',
      danger: true,
    }))) return;
    setRemediatingKey(keyOf(item));
    setRepairResult(null);
    try {
      const res = await api<RepairAnswer>('/api/pdf/audit/remediate', {
        method: 'POST',
        body: JSON.stringify({
          source_type: item.source_type, source_id: item.source_id, title: item.title, run_ocr: true, confirm_withdrawal: lost.length > 0,
        }),
      });
      setRepairResult({ ...res, title: item.title });
      await loadAudit();
    } catch (err) {
      showToast((err as Error).message || 'The file could not be fixed', 'error');
      if ((err as ApiError).status === 409) await loadAudit(); // something changed since the list was loaded
    } finally {
      setRemediatingKey('');
    }
  }

  return { remediatingKey, repairResult, setRepairResult, remediateStored };
}

/** Recording that a person checked a file, and taking that back. */
function useReviews({ loadAudit, showToast }: ActionContext) {
  const [reviewItem, setReviewItem] = useState<AuditItem | null>(null);
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewError, setReviewError] = useState<unknown>(null);
  const url = (item: AuditItem) => `/api/pdf/reviews/${item.source_type}/${item.source_id}`;

  function openReview(item: AuditItem) {
    setReviewError(null);
    setReviewItem(item);
  }

  async function markReviewed(item: AuditItem, note: string) {
    setReviewBusy(true);
    setReviewError(null);
    try {
      await api(url(item), { method: 'POST', body: JSON.stringify({ note: note.trim() }) });
      setReviewItem(null);
      showToast(`Recorded your review of "${item.title}"`, 'ok');
      await loadAudit();
    } catch (err) {
      setReviewError(err);
    } finally {
      setReviewBusy(false);
    }
  }

  async function undoReview(item: AuditItem) {
    // Undo is offered only for a reviewed file.
    if (!(await confirmAction({
      title: 'Undo this review?',
      message: `The review of "${item.title}" by ${(item.human_review as NonNullable<AuditItem['human_review']>).reviewed_by} will be removed. The audit log keeps a copy.`,
      confirmLabel: 'Undo review',
    }))) return;
    try {
      await api(url(item), { method: 'DELETE' });
      showToast(`Removed the review of "${item.title}"`, 'ok');
      await loadAudit();
    } catch (err) {
      showToast((err as Error).message || 'The review could not be removed', 'error');
    }
  }

  return { reviewItem, setReviewItem, reviewBusy, reviewError, openReview, markReviewed, undoReview };
}

/** What staff can do to stored files: triage them, fix their metadata, or record a review. */
export function useAuditActions({ loadAudit, auditItems, showToast }: ActionContext & { auditItems: AuditItem[] }) {
  return {
    ...useTriage({ loadAudit, auditItems, showToast }),
    ...useRepair({ loadAudit, showToast }),
    ...useReviews({ loadAudit, showToast }),
  };
}

/** What the Stored Files tab and its dialogs are given. */
export type AuditView = ReturnType<typeof useAudit> & ReturnType<typeof useAuditActions> & {
  openStoredHtml: (item: AuditItem) => unknown;
};
