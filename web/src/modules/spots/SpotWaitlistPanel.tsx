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

import React, { useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadError from '../../core/LoadError.jsx';
import RowActions from '../../core/RowActions.jsx';
import { api } from '../../core/api.js';
import { formatDateOnly } from '../../core/format.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { SpotOfferForm, WaitingPersonForm } from './SpotWaitlistForms.jsx';
import { wallTime } from './saleDates.js';
import type { DeletedOut, WaitlistEntryOut } from '../../core/apiTypes/index.js';
import type { StaffSpotMap, StaffSpotPeriod } from './types.js';

const BASE = '/api/calendar/spots';

function offerOf(w: WaitlistEntryOut) {
  if (!w.offered_until) return 'None';
  const spot = `${w.offered_spot}, ${w.offered_period}`;
  return w.offer_open ? `${spot}, until ${wallTime(w.offered_until)}` : `${spot}: ended ${wallTime(w.offered_until)}`;
}

/** Who waits for a spot on a map, in order, and what was offered to them. */
export default function SpotWaitlistPanel({ maps, periods }: { maps: StaffSpotMap[]; periods: StaffSpotPeriod[] }) {
  const showToast = useToast();
  const listed = maps.filter((m) => m.waitlist);
  const [mapId, setMapId] = useState('');
  const current = listed.find((m) => String(m.id) === mapId) || listed[0] || null;
  const { data: rows, error, reload } = useApi<WaitlistEntryOut[]>(current && `${BASE}/maps/${current.id}/waitlist`, { fallback: 'The waiting list could not be loaded.' });
  const [open, setOpen] = useState<{ what: 'edit' | 'offer'; id: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const heading = useViewFocus(open && `${open.what}-${open.id}`);
  const chosen = rows?.find((w) => w.id === open?.id) || null;
  const close = () => setOpen(null);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await action();
      showToast(done);
      await refresh(BASE);
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  }

  if (!current) {
    return <div className="card"><p className="muted flush">No map has a waiting list. Choose who can join under <strong>Waiting list</strong> in Maps &amp; Layout.</p></div>;
  }
  return (
    <>
      <div className="card">
        <h2>Waiting List</h2>
        <div className="field">
          <label htmlFor="spot-waitlist-map">Map</label>
          <select id="spot-waitlist-map" value={current.id} onChange={(e) => { setMapId(e.target.value); close(); }}>
            {listed.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
        <p className="muted">While anyone waits, free spots on this map cannot be reserved online. Offer them to people on the list.</p>
        {error ? <LoadError message={error} onRetry={reload} /> : !rows ? <p role="status" className="muted">Loading…</p> : !rows.length ? (
          <p className="muted">Nobody is waiting.</p>
        ) : (
          <div role="region" aria-label="Waiting list" tabIndex={0} className="scroll-x">
            <DataTable aria-label="Waiting list">
              <thead><tr><th scope="col">Place</th><th scope="col">Name</th><th scope="col">Waiting since</th><th scope="col">Notes</th><th scope="col">Offer</th><th scope="col">Actions</th></tr></thead>
              <tbody>
                {rows.map((w) => (
                  <tr key={w.id}>
                    <td>{w.place}</td>
                    <td><strong>{w.name}</strong><div className="muted">{[w.email, w.phone].filter(Boolean).join(' · ')}</div></td>
                    <td>{formatDateOnly(w.joined_on)}</td>
                    <td>{w.note}{w.staff_note && <div className="muted">Staff: {w.staff_note}</div>}</td>
                    <td>{offerOf(w)}</td>
                    <td>
                      <RowActions label={`More actions for ${w.name}`}>
                        <button type="button" className="btn sm" aria-label={`Offer a spot to ${w.name}`} onClick={() => setOpen({ what: 'offer', id: w.id })}>Offer a spot</button>
                        {w.offer_open && (
                          <BusyButton className="btn sm" busy={busy} aria-label={`Take back the offer to ${w.name}`} onClick={() => run(() => api<WaitlistEntryOut>(`${BASE}/waitlist/${w.id}/offer`, { method: 'DELETE' }), 'Offer taken back')}>Take back the offer</BusyButton>
                        )}
                        <button type="button" className="btn sm" aria-label={`Edit ${w.name}`} onClick={() => setOpen({ what: 'edit', id: w.id })}>Edit</button>
                        <BusyButton className="btn sm danger" busy={busy} aria-label={`Remove ${w.name}`} onClick={() => run(() => api<DeletedOut>(`${BASE}/waitlist/${w.id}`, { method: 'DELETE' }), 'Removed')}>Remove</BusyButton>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>
      {open?.what === 'offer' && chosen
        ? <SpotOfferForm key={chosen.id} headingRef={heading} person={chosen} map={current} periods={periods.filter((p) => p.is_active && p.map_ids.includes(current.id))} onClose={close} />
        : <WaitingPersonForm headingRef={heading} mapId={current.id} editing={open?.what === 'edit' ? chosen : null} onClose={close} />}
    </>
  );
}
