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
import BusyButton from '../../core/BusyButton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { formatDateOnly } from '../../core/format.js';
import LoadError from '../../core/LoadError.jsx';
import type { RemediationRequest } from './types.js';
import type { useRequests } from './useRequests.js';
import { inWords } from '../../core/words.js';

const BADGES: Partial<Record<string, string>> = { fulfilled: 'active', open: 'disabled' };

type Requests = ReturnType<typeof useRequests>;

function ReplyTo({ r }: { r: RemediationRequest }) {
  return (
    <div className="muted small-text gap-below-sm flush-top">
      {r.requester_name || 'Anonymous'}{r.requester_email ? ` (${r.requester_email})` : ''}
      {r.requester_phone ? ` · Phone: ${r.requester_phone}` : ''}
      {!r.requester_email && !r.requester_phone ? ' · No way to reply' : ''} · Answer within {r.sla_target_days} business days
      {r.due_date ? ` · Due ${formatDateOnly(r.due_date)}` : ''}
    </div>
  );
}

function RequestActions({ r, updateRequestStatus }: { r: RemediationRequest } & Pick<Requests, 'updateRequestStatus'>) {
  // Each button says which request it answers, so a list of them can be told apart.
  const which = <>{' '}<span className="sr-only">request {r.id}</span></>;
  return (
    <>
      {r.status !== 'in_progress' && r.status !== 'fulfilled' && (
        <button type="button" className="btn sm" onClick={() => updateRequestStatus(r, 'in_progress')}>
          Start{which}
        </button>
      )}
      {r.status !== 'fulfilled' && (
        <button type="button" className="btn sm primary" onClick={() => updateRequestStatus(r, 'fulfilled')}>
          Mark Fulfilled{which}
        </button>
      )}
      {r.status !== 'declined' && r.status !== 'fulfilled' && (
        <button type="button" className="btn sm" onClick={() => updateRequestStatus(r, 'declined')}>
          Decline{which}
        </button>
      )}
    </>
  );
}

function Request({ r, reqNoteById, setReqNoteById, updateRequestStatus }: Requests & { r: RemediationRequest }) {
  return (
    <div className="panel box-pad">
      <div className="between wraps">
        <strong>{r.document_title}</strong>
        <span className={`badge ${BADGES[r.status] || 'draft'}`}>
          {inWords('document_request_status', r.status)}
        </span>
      </div>
      <ReplyTo r={r} />
      {r.document_url?.startsWith('/') && safeHttpUrl(r.document_url) && (
        <p className="gap-below-sm flush-top small-text">
          <a href={safeHttpUrl(r.document_url)} target="_blank" rel="noreferrer">
            Open the document<span className="sr-only"> {r.document_title} (opens in new tab)</span>
          </a>
        </p>
      )}
      {r.notes && <p className="gap-below-sm flush-top small-text">{r.notes}</p>}
      <div className="cluster-center">
        <label className="labelled-field">
          <span>Resolution note</span>
          <input
            type="text"
            aria-label={`Resolution note for request ${r.id}`}
            placeholder="Resolution note (optional)"
            value={reqNoteById[r.id]?.text ?? r.resolution_note ?? ''}
            onChange={(e) => { const { value } = e.target; setReqNoteById((prev) => ({ ...prev, [r.id]: { text: value, was: prev[r.id]?.was ?? r.resolution_note ?? '' } })); }}
            className="field-md small-text"
          />
        </label>
        <RequestActions r={r} updateRequestStatus={updateRequestStatus} />
      </div>
    </div>
  );
}

function RequestList(props: Requests) {
  const { requests, requestsErr, loadingReqs, loadRequests } = props;
  if (requestsErr) {
    return (
      <LoadError message={requestsErr} onRetry={loadRequests} />
    );
  }
  if (requests.length === 0) {
    return loadingReqs ? null : <EmptyState>No requests for accessible versions yet.</EmptyState>;
  }
  return (
    <div className="stack">
      {requests.map((r) => <Request key={r.id} {...props} r={r} />)}
    </div>
  );
}

export default function RequestsTab(props: Requests) {
  const { requestsHeadingRef, loadRequests, loadingReqs, requestResult } = props;
  return (
    <div className="card">
      <div className="between wraps-head">
        <div>
          <h2 ref={requestsHeadingRef} tabIndex={-1} className="flush">Requests for Accessible Versions</h2>
          <p className="muted subtitle">
            Residents asked for these documents in a form they can use.
          </p>
        </div>
        <BusyButton className="btn sm" onClick={loadRequests} busy={loadingReqs}>
          {loadingReqs ? 'Loading…' : 'Refresh'}
        </BusyButton>
      </div>
      <p role="status" style={{ margin: requestResult ? '0 0 .75rem' : 0 }}>{requestResult}</p>
      <RequestList {...props} />
    </div>
  );
}
