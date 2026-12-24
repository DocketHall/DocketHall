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
import { REQUEST_LABELS } from './constants.js';

const BADGES = { fulfilled: 'active', open: 'disabled' };

function ReplyTo({ r }) {
  return (
    <div className="muted" style={{ fontSize: '.82rem', margin: '.2rem 0 .45rem' }}>
      {r.requester_name || 'Anonymous'}{r.requester_email ? ` (${r.requester_email})` : ''}
      {r.requester_phone ? ` · Phone: ${r.requester_phone}` : ''}
      {!r.requester_email && !r.requester_phone ? ' · No way to reply' : ''} · Answer within {r.sla_target_days} business days
      {r.due_at ? ` · Due ${r.due_at.slice(0, 10)}` : ''}
    </div>
  );
}

function RequestActions({ r, updateRequestStatus }) {
  return (
    <>
      {r.status !== 'in_progress' && r.status !== 'fulfilled' && (
        <button type="button" className="btn sm" onClick={() => updateRequestStatus(r, 'in_progress')}>
          Start
        </button>
      )}
      {r.status !== 'fulfilled' && (
        <button type="button" className="btn sm primary" onClick={() => updateRequestStatus(r, 'fulfilled')}>
          Mark Fulfilled
        </button>
      )}
      {r.status !== 'declined' && r.status !== 'fulfilled' && (
        <button type="button" className="btn sm" onClick={() => updateRequestStatus(r, 'declined')}>
          Decline
        </button>
      )}
    </>
  );
}

function Request({ r, reqNoteById, setReqNoteById, updateRequestStatus }) {
  return (
    <div style={{ padding: '.7rem .85rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' }}>
      <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
        <strong>{r.document_title}</strong>
        <span className={`badge ${BADGES[r.status] || 'draft'}`}>
          {REQUEST_LABELS[r.status] || r.status}
        </span>
      </div>
      <ReplyTo r={r} />
      {r.document_url?.startsWith('/') && safeHttpUrl(r.document_url) && (
        <p style={{ margin: '0 0 .45rem', fontSize: '.86rem' }}>
          <a href={safeHttpUrl(r.document_url)} target="_blank" rel="noreferrer">
            Open the document<span className="sr-only"> {r.document_title} (opens in new tab)</span>
          </a>
        </p>
      )}
      {r.notes && <p style={{ margin: '0 0 .45rem', fontSize: '.86rem' }}>{r.notes}</p>}
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <label className="labelled-field">
          <span>Resolution note</span>
          <input
            type="text"
            aria-label={`Resolution note for request ${r.id}`}
            placeholder="Resolution note (optional)"
            value={reqNoteById[r.id] ?? r.resolution_note ?? ''}
            onChange={(e) => { const { value } = e.target; setReqNoteById((prev) => ({ ...prev, [r.id]: value })); }}
            style={{ flex: '1 1 200px', fontSize: '.82rem' }}
          />
        </label>
        <RequestActions r={r} updateRequestStatus={updateRequestStatus} />
      </div>
    </div>
  );
}

function RequestList(props) {
  const { requests, requestsErr, loadingReqs, loadRequests } = props;
  if (requestsErr) {
    return (
      <div className="error-msg" role="alert">
        {requestsErr}{' '}
        <button type="button" className="btn sm" onClick={loadRequests}>Try again</button>
      </div>
    );
  }
  if (requests.length === 0) {
    return loadingReqs ? null : <EmptyState>No requests for accessible versions yet.</EmptyState>;
  }
  return (
    <div style={{ display: 'grid', gap: '.65rem' }}>
      {requests.map((r) => <Request key={r.id} {...props} r={r} />)}
    </div>
  );
}

export default function RequestsTab(props) {
  const { requestsHeadingRef, loadRequests, loadingReqs, requestResult } = props;
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.75rem', gap: '.5rem', flexWrap: 'wrap' }}>
        <div>
          <h2 ref={requestsHeadingRef} tabIndex={-1} style={{ margin: 0 }}>Requests for Accessible Versions</h2>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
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
