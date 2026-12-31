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
import LoadError from '../../core/LoadError.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import { refresh, useLoadedPages, useSettled } from '../../core/loaded.js';
import { PROOF_KINDS } from '../../core/savedAddresses.js';
import { useToast } from '../../core/toast.jsx';
import ReasonForm from './ReasonForm.jsx';
import type { ResidencyRecord } from './types.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import type { ResidencyEndedOut, VerifiedPeopleOut } from '../../core/apiTypes/index.js';

const PAGE = 50;
const PAGES = {
  size: PAGE,
  rowsOf: (answer: VerifiedPeopleOut) => answer.people,
  moreAfter: (answer: VerifiedPeopleOut) => answer.people.length >= PAGE,
};
const PROOF = Object.fromEntries(PROOF_KINDS);

/** Everyone whose address is verified today. */
export default function VerifiedTab() {
  const showToast = useToast();
  const heading = useRef<HTMLHeadingElement>(null);
  const [search, setSearch] = useState('');
  const [ending, setEnding] = useState(0);
  const typed = useSettled(search, 250);
  const query = new URLSearchParams({ search: typed });
  const list = useLoadedPages<ResidencyRecord, VerifiedPeopleOut>(
    `/api/residency/verified?${query}`, PAGES, (at) => api<VerifiedPeopleOut>(at), { keep: true },
  );
  const error = list.error || list.moreError;

  const onEnded = (person: ResidencyRecord) => {
    showToast(`${person.name} is no longer verified`, 'ok');
    setEnding(0);
    list.change((answer) => ({ ...answer, people: answer.people.filter((p) => p.id !== person.id) }));
    heading.current?.focus();
    void refresh('/api/residency');
  };

  return (
    <div className="card">
      <h2 ref={heading} tabIndex={-1}>Verified addresses</h2>
      <div className="form-stack">
        <Field label="Search by name, email or address">
          <input type="search" name="search" maxLength={SEARCH_LENGTH} value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
      </div>
      {error && <LoadError message={`The list could not be loaded: ${error}`} onRetry={list.error ? list.reload : list.loadMore} />}
      {list.items.length > 0 && (
        <ul className="address-list">
          {list.items.map((person) => (
            <li key={person.id}>
              <div>
                <strong>{person.name}</strong>
                <div>{person.address}</div>
                <div className="muted">
                  Until {formatDateOnly(person.expires_on)} · {PROOF[person.proof_kind] || person.proof_kind}, seen by {person.decided_by} on {formatDateOnly(person.decided_on)}
                </div>
              </div>
              {ending === person.id ? (
                <ReasonForm
                  label={`End the verification of ${person.name}`}
                  sendLabel="End verification"
                  onCancel={() => setEnding(0)}
                  send={(reason) => api<ResidencyEndedOut>(`/api/residency/verified/${person.id}/end`, { method: 'POST', body: JSON.stringify({ reason }) })}
                  onSent={() => onEnded(person)}
                />
              ) : (
                <button type="button" className="btn sm" aria-label={`End the verification of ${person.name}`} onClick={() => setEnding(person.id)}>End verification</button>
              )}
            </li>
          ))}
        </ul>
      )}
      {!list.items.length && (list.loading || list.stale) && <p className="muted" role="status">Loading…</p>}
      {!list.items.length && list.first && !list.stale && <EmptyState>{search ? 'Nobody matches.' : 'No address is verified yet.'}</EmptyState>}
      {list.hasMore && <BusyButton className="btn" busy={list.asking} onClick={list.loadMore}>Show more</BusyButton>}
    </div>
  );
}
