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
import SpotPeriodForm from './SpotPeriodForm.jsx';
import { formatCents } from '../../core/money.js';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import PageLinks from '../../core/PageLinks.jsx';
import { reservePath } from '../../core/reservePaths.js';
import RowActions from '../../core/RowActions.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import type { StaffSpotMap, StaffSpotPeriod } from './types.js';
import { span, wallTime } from './saleDates.js';
import type { DeletedOut, StaffSpotPeriodOut } from '../../core/apiTypes/index.js';

const BASE = '/api/calendar/spots';

/** Whether residents can buy now, and if not, why. */
function saleStatus(p: StaffSpotPeriod) {
  if (!p.is_active) return 'Off';
  if (p.sales_closed) return 'Sales closed';
  if (!p.on_sale) return 'Not open yet';
  return p.has_shown_map ? 'On sale' : 'Hidden: none of its maps is shown to the public';
}

export default function SpotPeriodsPanel({ maps, periods }: { maps: StaffSpotMap[]; periods: StaffSpotPeriod[] }) {
  const showToast = useToast();
  const [editing, setEditing] = useState<StaffSpotPeriod | null>(null);
  const [busy, setBusy] = useState(false);
  const heading = useViewFocus(editing?.id);
  const close = () => setEditing(null);
  useEditAddress('season', { rows: periods, editingId: editing?.id, open: setEditing, close });

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await action();
      showToast(done);
      await refresh('/api/calendar/spots');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="card">
        <h2>Seasons &amp; Sales</h2>
        {!periods.length ? <p className="muted">Nothing is on sale yet.</p> : (
          <div role="region" aria-label="Seasons and sales" tabIndex={0} className="scroll-x">
            <DataTable aria-label="Seasons and sales">
              <thead><tr><th scope="col">Name</th><th scope="col">Sales open</th><th scope="col">Sales close</th><th scope="col">Runs</th><th scope="col">Price</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
              <tbody>
                {periods.map((p) => (
                  <tr key={p.id}>
                    <td><strong>{p.name}</strong></td>
                    <td>{wallTime(p.sales_open_at)}</td>
                    <td>{p.sales_close_at ? wallTime(p.sales_close_at) : 'When it ends'}</td>
                    <td>{span(p)}</td>
                    <td>{formatCents(p.price_cents)}</td>
                    <td>{saleStatus(p)}</td>
                    <td>
                      <RowActions label={`More actions for ${p.name}`}>
                      <PageLinks path={reservePath(p.link_name)} name={p.name} />
                      <button type="button" className="btn sm" aria-label={`Edit ${p.name}`} onClick={() => setEditing(p)}>Edit</button>
                      <BusyButton className="btn sm" busy={busy} aria-label={`Copy ${p.name} to next year`} onClick={() => run(() => api<StaffSpotPeriodOut>(`${BASE}/periods/${p.id}/copy`, { method: 'POST' }), 'Copied. Review it, then turn it on.')}>Copy to next year</BusyButton>
                      <BusyButton className="btn sm danger" busy={busy} aria-label={`Delete ${p.name}`} onClick={() => run(() => api<DeletedOut>(`${BASE}/periods/${p.id}`, { method: 'DELETE' }), 'Deleted')}>Delete</BusyButton>
                    </RowActions>
                  </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>

      <SpotPeriodForm headingRef={heading} editing={editing} maps={maps} periods={periods} onClose={close} />
    </>
  );
}
