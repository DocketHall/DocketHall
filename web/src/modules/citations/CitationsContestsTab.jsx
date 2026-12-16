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

import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';

const CITATION_NOTIFICATION_EVENTS = [
  {
    key: 'citations_contested',
    label: 'Citation Contested / Hearing Requested',
    description: 'Triggered when a resident contests a citation or requests a hearing online.',
  },
];

export default function CitationsContestsTab() {
  const showToast = useToast();
  const [citations, setCitations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('contested');
  const [reviewing, setReviewing] = useState(null);
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [adjustedAmount, setAdjustedAmount] = useState('');
  const [saving, setSaving] = useState(false);

  const loadCitations = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api('/api/payments/bills?bill_type=citation&limit=250');
      setCitations(Array.isArray(res) ? res : (res?.bills || []));
    } catch (err) {
      showToast(err.message || 'Failed to load contested citations', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadCitations();
  }, [loadCitations]);

  const filtered = citations.filter((c) => {
    const status = String(c.dispute_status || '').toLowerCase();
    if (filter === 'contested') return status === 'contested';
    if (filter === 'resolved') return status === 'upheld' || status === 'dismissed';
    return Boolean(status);
  });

  function openReview(c) {
    setReviewing(c);
    setResolutionNotes(c.dispute_notes || '');
    setAdjustedAmount(c.amount_due != null ? String(c.amount_due) : '');
  }

  async function resolveContest(outcome) {
    if (!reviewing) return;
    setSaving(true);
    try {
      const payload = {
        dispute_status: outcome,
        dispute_notes: resolutionNotes.trim(),
      };
      if (outcome === 'dismissed') {
        payload.payment_status = 'waived';
      } else if (outcome === 'upheld' && adjustedAmount !== '') {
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
      showToast(err.message || 'Failed to update citation hearing outcome', 'error');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div>
        <h1 style={{ margin: 0 }}>Contested Citations &amp; Hearings</h1>
        <p className="muted" style={{ margin: '.25rem 0 0' }}>
          Review online resident contest requests, record hearing outcomes, adjust fines, or dismiss citations.
        </p>
      </div>
      <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.75rem' }}>
          <h2 style={{ margin: 0 }}>Hearing Queue</h2>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter contested citations">
              <option value="contested">Pending Hearing / Contested</option>
              <option value="resolved">Resolved (Upheld / Dismissed)</option>
              <option value="all">All Dispute Activity</option>
            </select>
            <button type="button" className="btn sm" onClick={loadCitations} disabled={loading}>
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <p className="muted">Loading contested citations…</p>
        ) : filtered.length === 0 ? (
          <p className="muted">No citations match this filter.</p>
        ) : (
          <div role="region" aria-label="Hearing Queue" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="Hearing Queue" style={{ width: '100%', borderCollapse: 'collapse' }}>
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
                {filtered.map((c) => (
                  <tr key={c.id}>
                    <td><code>{c.reference_number}</code></td>
                    <td>
                      <div>{c.payer_name || '—'}</div>
                      {c.payer_email && <div className="muted" style={{ fontSize: '.82rem' }}>{c.payer_email}</div>}
                    </td>
                    <td>{c.description || '—'}</td>
                    <td align="right">${Number(c.amount_due || 0).toFixed(2)}</td>
                    <td>
                      <span className={`badge ${c.dispute_status === 'dismissed' ? 'published' : 'draft'}`}>
                        {c.dispute_status}
                      </span>
                    </td>
                    <td style={{ maxWidth: '300px', whiteSpace: 'pre-wrap', fontSize: '.88rem' }}>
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
            </table>
          </div>
        )}
      </div>

      {reviewing && (
        <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem', border: '1px solid var(--border-strong, #cbd5e1)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h3 style={{ margin: 0 }}>
              Hearing Review: {reviewing.reference_number} ({reviewing.payer_name})
            </h3>
            <button type="button" className="btn sm" onClick={() => setReviewing(null)}>
              Close
            </button>
          </div>
          <label>
            Adjusted Fine Amount ($)
            <input
              type="number"
              step="0.01"
              value={adjustedAmount}
              onChange={(e) => setAdjustedAmount(e.target.value)}
            />
          </label>
          <label>
            Hearing Decision &amp; Notes
            <textarea
              rows={3}
              value={resolutionNotes}
              onChange={(e) => setResolutionNotes(e.target.value)}
              placeholder="Record hearing findings, reduced fine rationale, or dismissal reason..."
            />
          </label>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn primary sm"
              disabled={saving}
              onClick={() => resolveContest('upheld')}
            >
              {saving ? 'Saving…' : 'Uphold Citation'}
            </button>
            <button
              type="button"
              className="btn sm"
              disabled={saving}
              onClick={() => resolveContest('dismissed')}
            >
              Dismiss &amp; Waive Citation
            </button>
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
