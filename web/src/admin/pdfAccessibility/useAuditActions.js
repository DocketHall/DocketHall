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
import { api } from '../../core/api.js';
import { EMPTY_EXEMPTION } from './constants.js';

/** What staff can do to one stored file: triage it, fix its metadata, or record a review. */
export function useAuditActions({ loadAudit, showToast }) {
  const [remediatingKey, setRemediatingKey] = useState('');
  const [triageBusyKey, setTriageBusyKey] = useState('');
  const [exemptModal, setExemptModal] = useState(null);
  const [exemptReason, setExemptReason] = useState('');
  const [exemption, setExemption] = useState(EMPTY_EXEMPTION);
  const [reviewBusyKey, setReviewBusyKey] = useState('');

  async function updateTriage(item, nextStatus, reason = '') {
    const rowKey = `${item.source_type}:${item.source_id}`;
    setTriageBusyKey(rowKey);
    try {
      await api(`/api/pdf/triage/${item.source_type}/${item.source_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          triage_status: nextStatus,
          exempt_reason: reason,
          ...(nextStatus === 'archived_exempt' ? exemption : {}),
        }),
      });
      showToast(`Updated triage status for "${item.title}" to ${nextStatus}`, 'ok');
      setExemptModal(null);
      setExemptReason('');
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to update triage status', 'error');
    } finally {
      setTriageBusyKey('');
    }
  }

  function handleTriageSelect(item, nextStatus) {
    if (triageBusyKey) return; // the select stays focusable while the last choice saves
    if (nextStatus === 'archived_exempt') {
      setExemptReason(item.exempt_reason || '');
      setExemption(EMPTY_EXEMPTION);
      setExemptModal(item);
      return;
    }
    updateTriage(item, nextStatus, '');
  }

  async function remediateStored(item) {
    const rowKey = `${item.source_type}:${item.source_id}`;
    setRemediatingKey(rowKey);
    try {
      const res = await api('/api/pdf/audit/remediate', {
        method: 'POST',
        body: JSON.stringify({
          source_type: item.source_type,
          source_id: item.source_id,
          title: item.title,
          run_ocr: true,
        }),
      });
      const left = res.remaining_problems?.length || 0;
      showToast(
        `Set title and language and ran OCR for "${item.title}". `
        + `${left ? `${left} problem(s) remain.` : 'It still needs human review.'} The original was kept.`,
        'info'
      );
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Remediation failed', 'error');
    } finally {
      setRemediatingKey('');
    }
  }

  async function markReviewed(item) {
    const rowKey = `${item.source_type}:${item.source_id}`;
    setReviewBusyKey(rowKey);
    try {
      await api(`/api/pdf/reviews/${item.source_type}/${item.source_id}`, { method: 'POST', body: JSON.stringify({}) });
      showToast(`Recorded your review of "${item.title}"`, 'ok');
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to record the review', 'error');
    } finally {
      setReviewBusyKey('');
    }
  }

  return {
    remediatingKey, triageBusyKey, reviewBusyKey, exemptModal, setExemptModal, exemptReason, setExemptReason,
    exemption, setExemption, updateTriage, handleTriageSelect, remediateStored, markReviewed,
  };
}
