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

import React, { useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../../core/publicFetch.js';
import BusyButton from '../../../core/BusyButton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import DataTable from '../../../core/DataTable.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import { onHashChange } from '../../../core/router.js';
import type { FormEvent } from 'react';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitStatusOut } from '../../../core/apiTypes/index.js';

type PublicStatus = Pick<PermitDetail, 'permit_number' | 'permit_type_name' | 'permit_use_name' | 'property_address' | 'status' | 'created_at' | 'issued_at'>;

export default function PermitLookupCard() {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<PublicStatus[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // The footer's "Track Permit Status" link opens this page at the lookup.
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focusLookup = () => {
      if (location.hash === '#permit-status') inputRef.current?.focus();
    };
    focusLookup();
    return onHashChange(focusLookup);
  }, []);

  const searchPermits = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    if (q.trim().length < 2) {
      setError(validationError([{ loc: ['query', 'q'], msg: 'Enter at least 2 characters to search.' }]));
      return;
    }
    setBusy(true);
    try {
      setRows(await publicFetch<PermitStatusOut[]>(`/api/permits/public/lookup?q=${encodeURIComponent(q.trim())}`, { fallback: 'Permit search is unavailable right now. Please try again.' }));
    } catch (err) {
      setRows(null);
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" id="permit-status">
      <h2 className="flush-top">Check Permit Status</h2>
      <p className="muted flush-top">
        Look up public permit status by Permit # (e.g. <code>PRM-2026-0001</code>) or street address.
      </p>
      <form data-no-unsaved onSubmit={searchPermits} className="row row-end">
        <div className="field field-main">
          <label htmlFor="permit-lookup-q">Permit # or Property Address</label>
          <input
            id="permit-lookup-q"
            name="q"
            ref={inputRef}
            placeholder="e.g. PRM-2026- or 123 Lake Ave"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <BusyButton type="submit" className="btn primary" busy={busy}>
          {busy ? 'Searching…' : 'Check Status'}
        </BusyButton>
        <FormError error={error} />
      </form>
      <div role="status" aria-live="polite">
      {Array.isArray(rows) && (
        rows.length === 0 ? (
          <EmptyState>No matching permits found.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Check Permit Status" className="scroll-x">
          <DataTable aria-label="Check Permit Status">
            <thead>
              <tr><th scope="col">Permit #</th><th scope="col">Type / Use</th><th scope="col">Property Address</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.permit_number}>
                  <td><strong>{p.permit_number}</strong></td>
                  <td>{p.permit_type_name} — {p.permit_use_name}</td>
                  <td>{p.property_address || '—'}</td>
                  <td><StatusBadge kind="permit_status" status={p.status} /></td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )
      )}
      </div>
    </div>
  );
}
