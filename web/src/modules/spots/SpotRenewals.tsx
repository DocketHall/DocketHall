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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { counted } from '../../core/words.js';
import { wallTime } from './saleDates.js';
import type { RenewalsRemindedOut, SpotRenewalOut } from '../../core/apiTypes/index.js';
import type { StaffSpotPeriod } from './types.js';

/** Who had each spot last season, and whether it is reserved again. */
export default function SpotRenewals({ period }: { period: StaffSpotPeriod }) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const url = `/api/calendar/spots/periods/${period.id}/renewals`;
  const { data: rows, error, reload } = useApi<SpotRenewalOut[]>(url, { fallback: 'The renewals could not be loaded.' });
  const waiting = (rows ?? []).filter((r) => !r.reserved);

  async function remind() {
    setBusy(true);
    try {
      const { emailed } = await api<RenewalsRemindedOut>(`${url}/remind`, { method: 'POST' });
      showToast(`Emailed ${counted(emailed, 'person', 'people')}`);
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h2>Renewals</h2>
      <p className="muted flush-top">
        {period.renewals_open ? `Kept for last season's holders until ${wallTime(period.renewals_until)}.` : `The last day to renew was ${wallTime(period.renewals_until)}.`}
        {rows && ` ${rows.length - waiting.length} of ${rows.length} reserved.`}
      </p>
      {error ? <LoadError message={error} onRetry={reload} /> : !rows ? <p role="status" className="muted">Loading…</p> : !rows.length ? (
        <p className="muted">Nobody had a spot that can be renewed.</p>
      ) : (
        <>
          {period.renewals_open && period.is_active && waiting.some((r) => r.buyer_email) && (
            <p><BusyButton className="btn sm" busy={busy} onClick={remind}>Email those who have not renewed</BusyButton></p>
          )}
          <div role="region" aria-label="Renewals" tabIndex={0} className="scroll-x">
            <DataTable aria-label="Renewals">
              <thead><tr><th scope="col">Spot</th><th scope="col">Had it last season</th><th scope="col">Seasons in a row</th><th scope="col">This season</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.spot_id}>
                    <td>{r.map_name} {r.spot_label}</td>
                    <td>{r.buyer_name}<div className="muted">{[r.buyer_email, r.buyer_phone].filter(Boolean).join(' · ')}</div></td>
                    <td>{r.seasons}</td>
                    <td>{r.reserved ? 'Reserved' : 'Not yet'}</td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        </>
      )}
    </div>
  );
}
