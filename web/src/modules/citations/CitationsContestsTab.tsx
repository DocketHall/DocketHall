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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../core/api.js';
import { amountToCents, remainingCents } from '../../core/billPayments.js';
import { centsToAmount } from '../../core/money.js';
import { formatCents } from '../../core/money.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import CitationHearingQueue from './CitationHearingQueue.jsx';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePageTitle } from '../../core/pageTitle.js';
import CitationHearingReview from './CitationHearingReview.jsx';
import type { CitationBill, Thrown } from './types.js';

const CITATION_NOTIFICATION_EVENTS = [
  {
    key: 'citations_contested',
    label: 'Citation Contested / Hearing Requested',
    description: 'Triggered when a resident contests a citation or requests a hearing online.',
    everyone: true,
  },
];

const PAGE_SIZE = 200;
const MAX_NOTES = 5000; // as the server allows

/** While contested, dispute_notes holds the resident's reason. Afterwards it holds the whole record. */
const contestReason = (citation: CitationBill) => (citation.dispute_status === 'contested' ? (citation.dispute_notes || '').trim() : '');
const withReason = (reason: string, decision: string) => `Resident: ${reason}\nDecision: ${decision}`;

/** How long a decision can be, so that it still fits in one field under the resident's reason. */
function decisionLimit(citation: CitationBill) {
  const reason = contestReason(citation);
  return reason ? Math.max(0, MAX_NOTES - withReason(reason, '').length) : MAX_NOTES;
}

export default function CitationsContestsTab() {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const [citations, setCitations] = useState<CitationBill[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [filter, setFilter] = useState('contested');
  const [reviewing, setReviewing] = useState<CitationBill | null>(null);
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [adjustedAmount, setAdjustedAmount] = useState('');
  const [saving, setSaving] = useState(false);
  const [resolveError, setResolveError] = useState<unknown>(null);
  const reviewHeadingRef = useViewFocus(reviewing?.id);
  usePageTitle(reviewing ? `Hearing Review: ${reviewing.reference_number}` : null);

  const seqRef = useRef(0);

  const loadCitations = useCallback(async (offset = 0) => {
    const seq = ++seqRef.current;
    setLoading(true);
    try {
      const params = new URLSearchParams({
        bill_type: 'citation',
        dispute_status: filter === 'all' ? 'any' : filter,
        limit: String(PAGE_SIZE),
        ...(offset ? { offset: String(offset) } : {}),
      });
      const res = await api<CitationBill[]>(`/api/payments/bills?${params}`);
      if (seq !== seqRef.current) return;
      const rows = Array.isArray(res) ? res : [];
      setCitations((prev) => (offset ? [...prev, ...rows.filter((r) => !prev.some((p) => p.id === r.id))] : rows));
      setHasMore(rows.length === PAGE_SIZE);
      setLoadError('');
    } catch (err) {
      if (seq === seqRef.current) setLoadError((err as Thrown).message || 'Failed to load contested citations');
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    loadCitations();
  }, [loadCitations]);

  function openReview(c: CitationBill) {
    setReviewing(c);
    setResolveError(null);
    // While contested, dispute_notes holds the resident's reason, which is not the city's decision.
    setResolutionNotes(c.dispute_status === 'contested' ? '' : c.dispute_notes || '');
    setAdjustedAmount(centsToAmount(amountToCents(c.amount_due)));
  }

  // The email about a contest leads to ?edit=contest-<id>.
  useEditAddress('contest', { rows: citations, editingId: reviewing?.id, open: openReview, close: () => setReviewing(null) });

  async function resolveContest(outcome: CitationBill['dispute_status']) {
    if (!reviewing) return;
    if (outcome === 'dismissed' && !(await confirmAction({
      title: `Dismiss citation ${reviewing.reference_number}?`,
      message: `The ${formatCents(remainingCents(reviewing))} still owed will be waived. The decision and your notes are emailed to the resident, if there is an address.`,
      confirmLabel: 'Dismiss and waive',
      danger: true,
    }))) return;
    setSaving(true);
    setResolveError(null);
    try {
      const payload: Partial<Pick<CitationBill, 'dispute_status' | 'dispute_notes' | 'payment_status' | 'amount_due'>> = { dispute_status: outcome };
      const notes = resolutionNotes.trim();
      const reason = contestReason(reviewing);
      if (!reason) {
        payload.dispute_notes = notes;
      } else if (notes) {
        // One field stores both, so keep the resident's reason above the decision.
        payload.dispute_notes = withReason(reason, notes);
      }
      if (outcome === 'dismissed') {
        payload.payment_status = 'waived';
      } else if (adjustedAmount !== '' && amountToCents(adjustedAmount) !== amountToCents(reviewing.amount_due)) {
        payload.amount_due = String(adjustedAmount);
      }
      await api(`/api/payments/bills/${reviewing.id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      showToast(
        outcome === 'dismissed'
          ? `Citation ${reviewing.reference_number} dismissed & waived`
          : `Citation ${reviewing.reference_number} upheld`,
        'ok',
      );
      setReviewing(null);
      await loadCitations();
    } catch (err) {
      setResolveError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div ref={keepRef} className="single-column">
      <div>
        <h1 className="flush">Contested &amp; Hearings</h1>
        <p className="muted gap-above-sm flush-bottom">
          Review online resident contest requests, record hearing outcomes, adjust fines, or dismiss citations.
        </p>
      </div>
      <CitationHearingQueue
        filter={filter}
        setFilter={setFilter}
        loadCitations={loadCitations}
        loading={loading}
        loadError={loadError}
        citations={citations}
        openReview={openReview}
        hasMore={hasMore}
      />

      {reviewing && (
        <CitationHearingReview
          reviewHeadingRef={reviewHeadingRef}
          reviewing={reviewing}
          setReviewing={setReviewing}
          resolveError={resolveError}
          adjustedAmount={adjustedAmount}
          setAdjustedAmount={setAdjustedAmount}
          decisionLimit={decisionLimit}
          resolutionNotes={resolutionNotes}
          setResolutionNotes={setResolutionNotes}
          saving={saving}
          resolveContest={resolveContest}
        />
      )}

      <ModuleNotificationsCard
        moduleId="citations"
        title="Citation Notifications"
        events={CITATION_NOTIFICATION_EVENTS}
      />
    </div>
  );
}
