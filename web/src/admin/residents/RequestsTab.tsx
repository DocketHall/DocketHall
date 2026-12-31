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

import React, { useRef, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import { refresh, useLoadedPages } from '../../core/loaded.js';
import { CONNECTIONS, PROOF_KINDS } from '../../core/savedAddresses.js';
import { useToast } from '../../core/toast.jsx';
import ReasonForm from './ReasonForm.jsx';
import type { ResidencyRequest } from './types.js';
import type { ResidencyApprovedOut, ResidencyRequestsOut } from '../../core/apiTypes/index.js';

const BASE = '/api/residency/requests';
const PAGE = 50;
const PAGES = {
  size: PAGE,
  rowsOf: (answer: ResidencyRequestsOut) => answer.requests,
  moreAfter: (answer: ResidencyRequestsOut) => answer.requests.length >= PAGE,
};
const CONNECTION_WORDS: Partial<Record<string, string>> = { owner: 'Owns it', renter: 'Rents it', manager: 'Landlord or manager', business: 'Has a business there' };

interface RequestProps {
  request: ResidencyRequest;
  onDone: (request: ResidencyRequest, said: string) => void;
}

function Decision({ request, onDone }: RequestProps) {
  const [kind, setKind] = useState<string>(request.proof_kind);
  const [declining, setDeclining] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const approve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      const res = await api<ResidencyApprovedOut>(`${BASE}/${request.id}/approve`, { method: 'POST', body: JSON.stringify({ proof_kind: kind }) });
      onDone(request, `Verified ${request.name} until ${formatDateOnly(res.expires_on)}`);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  if (declining) {
    return (
      <ReasonForm
        label={`Decline ${request.name}`}
        sendLabel="Decline"
        onCancel={() => setDeclining(false)}
        onSend={async (reason) => {
          await api(`${BASE}/${request.id}/decline`, { method: 'POST', body: JSON.stringify({ reason }) });
          onDone(request, `Declined ${request.name}`);
        }}
      />
    );
  }
  return (
    <form className="form-stack" onSubmit={approve} aria-label={`Decide on ${request.name}`}>
      <Field label="Proof you saw" required>
        <select name="proof_kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          {PROOF_KINDS.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
        </select>
      </Field>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy} aria-label={`Approve ${request.name}`}>Approve</BusyButton>
        <button type="button" className="btn" aria-label={`Decline ${request.name}`} onClick={() => setDeclining(true)}>Decline</button>
      </div>
    </form>
  );
}

function Request({ request, onDone }: RequestProps) {
  const connection = CONNECTION_WORDS[request.connection] || Object.fromEntries(CONNECTIONS)[request.connection] || request.connection;
  return (
    <li>
      <div>
        <h3>{request.name}</h3>
        <div><strong>{request.address}</strong></div>
        <div>{connection}. {request.lives_there ? 'Says they live there.' : 'Does not say they live there.'}</div>
        <div className="muted">Asked {formatDateOnly(request.requested_on)} · {[request.email, request.phone].filter(Boolean).join(' · ')}</div>
        {request.has_file
          ? <div><a href={`${BASE}/${request.id}/proof`} download>Download the proof<span className="sr-only"> from {request.name}</span></a> ({request.file_name})</div>
          : <div>Will show proof at City Hall. Approve once you have seen it.</div>}
        {request.hints && request.hints.length > 0 && (
          <ul aria-label="What the city's records say">{request.hints.map((hint) => <li key={hint}>{hint}</li>)}</ul>
        )}
      </div>
      <Decision request={request} onDone={onDone} />
    </li>
  );
}

/** Residents waiting for an answer, oldest first. */
export default function RequestsTab() {
  const showToast = useToast();
  const heading = useRef<HTMLHeadingElement>(null);
  const list = useLoadedPages<ResidencyRequest, ResidencyRequestsOut>(BASE, PAGES, (at) => api<ResidencyRequestsOut>(at));
  const error = list.error || list.moreError;

  const onDone = (request: ResidencyRequest, said: string) => {
    showToast(said, 'ok');
    list.change((answer) => ({ ...answer, requests: answer.requests.filter((r) => r.id !== request.id) }));
    heading.current?.focus(); // the pressed button is gone
    void refresh('/api/residency');
  };

  return (
    <div className="card">
      <h2 ref={heading} tabIndex={-1}>Addresses to check</h2>
      <p className="muted">The proof is deleted as soon as you decide. The notes from other city records are only a hint: a match does not prove that this person lives there.</p>
      {error && <LoadError message={`The requests could not be loaded: ${error}`} onRetry={list.error ? list.reload : list.loadMore} />}
      {list.items.length > 0 && (
        <ul className="address-list">
          {list.items.map((request) => <Request key={request.id} request={request} onDone={onDone} />)}
        </ul>
      )}
      {list.loading && <p className="muted" role="status">Loading…</p>}
      {!list.items.length && list.first && <EmptyState>Nobody is waiting for an answer.</EmptyState>}
      {list.hasMore && <BusyButton className="btn" busy={list.asking} onClick={list.loadMore}>Show more</BusyButton>}
    </div>
  );
}
