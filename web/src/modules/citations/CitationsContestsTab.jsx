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
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { amountToCents, centsToAmount, remainingCents } from '../../core/billPayments.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';

const CITATION_NOTIFICATION_EVENTS = [
  {
    key: 'citations_contested',
    label: 'Citation Contested / Hearing Requested',
    description: 'Triggered when a resident contests a citation or requests a hearing online.',
  },
];

const PAGE_SIZE = 200;
const MAX_NOTES = 5000; // as the server allows

/** While contested, dispute_notes holds the resident's reason. Afterwards it holds the whole record. */
const contestReason = (citation) => (citation.dispute_status === 'contested' ? (citation.dispute_notes || '').trim() : '');
const withReason = (reason, decision) => `Resident: ${reason}\nDecision: ${decision}`;

/** How long a decision can be, so that it still fits in one field under the resident's reason. */
function decisionLimit(citation) {
  const reason = contestReason(citation);
  return reason ? Math.max(0, MAX_NOTES - withReason(reason, '').length) : MAX_NOTES;
}

export default function CitationsContestsTab() {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const [citations, setCitations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [filter, setFilter] = useState('contested');
  const [reviewing, setReviewing] = useState(null);
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [adjustedAmount, setAdjustedAmount] = useState('');
  const [saving, setSaving] = useState(false);
  const [resolveError, setResolveError] = useState(null);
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
      const res = await api(`/api/payments/bills?${params}`);
      if (seq !== seqRef.current) return;
      const rows = Array.isArray(res) ? res : [];
      setCitations((prev) => (offset ? [...prev, ...rows.filter((r) => !prev.some((p) => p.id === r.id))] : rows));
      setHasMore(rows.length === PAGE_SIZE);
      setLoadError('');
    } catch (err) {
      if (seq === seqRef.current) setLoadError(err.message || 'Failed to load contested citations');
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    loadCitations();
  }, [loadCitations]);

  function openReview(c) {
    setReviewing(c);
    setResolveError(null);
    // While contested, dispute_notes holds the resident's reason, which is not the city's decision.
    setResolutionNotes(c.dispute_status === 'contested' ? '' : c.dispute_notes || '');
    setAdjustedAmount(centsToAmount(amountToCents(c.amount_due)));
  }

  async function resolveContest(outcome) {
    if (!reviewing) return;
    if (outcome === 'dismissed' && !(await confirmAction({
      title: `Dismiss citation ${reviewing.reference_number}?`,
      message: `The $${centsToAmount(remainingCents(reviewing))} still owed will be waived. The resident is not emailed.`,
      confirmLabel: 'Dismiss and waive',
      danger: true,
    }))) return;
    setSaving(true);
    setResolveError(null);
    try {
      const payload = { dispute_status: outcome };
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
    <div ref={keepRef} className="u-display-grid u-cols-minmax-0-1fr u-gap-100">
      <div>
        <h1 className="u-m-0">Contested &amp; Hearings</h1>
        <p className="muted u-m-p25rem-0-0">
          Review online resident contest requests, record hearing outcomes, adjust fines, or dismiss citations.
        </p>
      </div>
      <div className="card u-p-100 u-display-grid u-gap-75">
        <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-75">
          <h2 className="u-m-0">Hearing Queue</h2>
          <div className="cluster">
            <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter contested citations">
              <option value="contested">Pending Hearing / Contested</option>
              <option value="resolved">Resolved (Upheld / Dismissed)</option>
              <option value="all">All Dispute Activity</option>
            </select>
            <BusyButton type="button" className="btn sm" onClick={() => loadCitations()} busy={loading}>
              Refresh
            </BusyButton>
          </div>
        </div>

        {loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={() => loadCitations()}>Try again</button>
          </div>
        ) : loading ? (
          <LoadingSkeleton variant="table" label="Loading contested citations…" />
        ) : citations.length === 0 ? (
          <EmptyState>No citations match this filter.</EmptyState>
        ) : (
          <div role="region" aria-label="Hearing Queue" tabIndex={0} className="u-scroll-x">
            <DataTable aria-label="Hearing Queue" className="u-w-full u-border-collapse-collapse">
              <thead>
                <tr>
                  <th scope="col" align="left">Citation #</th>
                  <th scope="col" align="left">Recipient</th>
                  <th scope="col" align="left">Violation</th>
                  <th scope="col" align="right">Fine</th>
                  <th scope="col" align="left">Hearing Status</th>
                  <th scope="col" align="left">Contest Reason / Notes</th>
                  <th scope="col" align="right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {citations.map((c) => (
                  <tr key={c.id}>
                    <td><code>{c.reference_number}</code></td>
                    <td>
                      <div>{c.payer_name || '—'}</div>
                      {c.payer_email && <div className="muted u-fs-80">{c.payer_email}</div>}
                    </td>
                    <td>{c.description || '—'}</td>
                    <td align="right">${centsToAmount(amountToCents(c.amount_due))}</td>
                    <td>
                      <span className={`badge ${c.dispute_status === 'dismissed' ? 'published' : 'draft'}`}>
                        {c.dispute_status}
                      </span>
                    </td>
                    <td className="u-maxw-300px u-white-space-pre-wrap u-fs-90">
                      {c.dispute_notes || '—'}
                    </td>
                    <td align="right">
                      <button type="button" className="btn sm" aria-label={`Review / Resolve citation ${c.reference_number}`} onClick={() => openReview(c)}>
                        Review / Resolve
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
        {hasMore && !loading && !loadError && (
          <p className="u-m-0">
            Showing the newest {citations.length}.{' '}
            <button type="button" className="btn sm" onClick={() => loadCitations(citations.length)}>Load older citations</button>
          </p>
        )}
      </div>

      {reviewing && (
        <div className="card u-p-100 u-display-grid u-gap-75 u-border-1px-solid-slate-300">
          <div className="u-display-flex u-justify-space-between u-items-center">
            <h2 ref={reviewHeadingRef} tabIndex={-1} className="u-m-0 u-fs-1p2em">
              Hearing Review: {reviewing.reference_number} ({reviewing.payer_name})
            </h2>
            <button type="button" className="btn sm" onClick={() => setReviewing(null)}>
              Close
            </button>
          </div>
          <FormError error={resolveError} fields={{ amount_due: 'contest-amount', dispute_notes: 'contest-notes' }} />
          <label>
            Adjusted Fine Amount ($)
            <input
              id="contest-amount"
              type="number"
              step="0.01"
              value={adjustedAmount}
              onChange={(e) => setAdjustedAmount(e.target.value)}
            />
          </label>
          {reviewing.dispute_status === 'contested' && reviewing.dispute_notes && (
            <p className="u-m-0 u-white-space-pre-wrap">
              <strong>Resident&rsquo;s reason:</strong> {reviewing.dispute_notes}
            </p>
          )}
          {(reviewing.dispute_contact_email || reviewing.dispute_contact_phone) && (
            <p className="u-m-0">
              <strong>Reply to:</strong>{' '}
              {reviewing.dispute_contact_email && <a href={`mailto:${reviewing.dispute_contact_email}`}>{reviewing.dispute_contact_email}</a>}
              {reviewing.dispute_contact_email && reviewing.dispute_contact_phone && ' or '}
              {reviewing.dispute_contact_phone}
            </p>
          )}
          <label>
            Hearing Decision &amp; Notes
            <textarea
              id="contest-notes"
              rows={3}
              maxLength={decisionLimit(reviewing)}
              value={resolutionNotes}
              onChange={(e) => setResolutionNotes(e.target.value)}
              placeholder="Record hearing findings, reduced fine rationale, or dismissal reason..."
            />
          </label>
          <div className="cluster">
            <BusyButton
              type="button"
              className="btn primary sm"
              busy={saving}
              onClick={() => resolveContest('upheld')}
            >
              {saving ? 'Saving…' : 'Uphold Citation'}
            </BusyButton>
            <BusyButton
              type="button"
              className="btn sm"
              busy={saving}
              onClick={() => resolveContest('dismissed')}
            >
              Dismiss &amp; Waive Citation
            </BusyButton>
          </div>
        </div>
      )}

      <ModuleNotificationsCard
        moduleId="citations"
        title="Citation Notifications"
        events={CITATION_NOTIFICATION_EVENTS}
      />
    </div>
  );
}
