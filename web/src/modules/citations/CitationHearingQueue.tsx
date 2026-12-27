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

import React from 'react';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { amountToCents } from '../../core/billPayments.js';
import { formatCents } from '../../core/money.js';
import BusyButton from '../../core/BusyButton.jsx';
import type { CitationBill } from './types.js';
import { inWords } from '../../core/words.js';

export default function CitationHearingQueue({
  filter,
  setFilter,
  loadCitations,
  loading,
  loadError,
  citations,
  openReview,
  hasMore,
}: {
  filter: string;
  setFilter: (filter: string) => void;
  loadCitations: (offset?: number) => void;
  loading: boolean;
  loadError: string;
  citations: CitationBill[];
  openReview: (citation: CitationBill) => void;
  hasMore: boolean;
}) {
  return (
    <div className="card stack">
      <div className="cluster-between">
        <h2 className="flush">Hearing Queue</h2>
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
        <div role="region" aria-label="Hearing Queue" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Hearing Queue">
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
                    {c.payer_email && <div className="muted small-text">{c.payer_email}</div>}
                  </td>
                  <td>{c.description || '—'}</td>
                  <td align="right">{formatCents(amountToCents(c.amount_due))}</td>
                  <td>
                    <span className={`badge ${c.dispute_status === 'dismissed' ? 'published' : 'draft'}`}>
                      {inWords('dispute_status', c.dispute_status)}
                    </span>
                  </td>
                  <td className="excerpt keep-lines">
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
        <p className="flush">
          Showing the newest {citations.length}.{' '}
          <button type="button" className="btn sm" onClick={() => loadCitations(citations.length)}>Load older citations</button>
        </p>
      )}
    </div>
  );
}
