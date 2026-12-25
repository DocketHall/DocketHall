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

import { useState } from 'react';
import { api, formatMoney } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import { useToast } from '../../core/toast.jsx';
import type { TaxRollEntry, Thrown } from './types.js';

/** Unpaid accounts the county cannot collect from yet, each with a box for its missing parcel ID. */
export default function NoParcelAccounts({ accounts, onSaved }: { accounts: TaxRollEntry[]; onSaved: () => unknown }) {
  const showToast = useToast();
  const [parcels, setParcels] = useState<Record<number, string>>({}); // typed, by account
  const [saving, setSaving] = useState(0);

  const handleSave = async (acct: TaxRollEntry) => {
    const parcel = parcels[acct.account_id].trim();
    setSaving(acct.account_id);
    try {
      await api(`/api/utilities/accounts/${acct.account_id}`, { method: 'PATCH', body: JSON.stringify({ parcel_id: parcel }) });
      showToast(`${acct.account_number} now has parcel ID ${parcel}`, 'ok');
      await onSaved();
    } catch (err) {
      showToast((err as Thrown).message || 'Could not save the parcel ID', 'error');
    } finally {
      setSaving(0);
    }
  };

  return (
    <>
      <h3>Left Out: No Parcel ID ({accounts.length})</h3>
      <p className="muted">
        The county needs a parcel ID to collect a balance. These accounts are not certified or exported, and they keep their
        balances. Enter a parcel ID to include one.
      </p>
      <div role="region" aria-label="Accounts without a parcel ID" tabIndex={0} className="scroll-x">
        <DataTable aria-label="Accounts without a parcel ID">
          <thead>
            <tr>
              <th scope="col">Account #</th>
              <th scope="col">Customer / Owner</th>
              <th scope="col">Service Address</th>
              <th scope="col">Utility Balance</th>
              <th scope="col">Parcel ID</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((it) => (
              <tr key={it.account_id}>
                <td><code>{it.account_number}</code></td>
                <td>{it.customer_name}</td>
                <td>{it.service_address || '—'}</td>
                <td>{formatMoney(Number(it.utility_balance || 0))}</td>
                <td>
                  <div className="actions">
                    <input
                      aria-label={`Parcel ID for ${it.account_number}`}
                      maxLength={64}
                      value={parcels[it.account_id] || ''}
                      onChange={(e) => setParcels({ ...parcels, [it.account_id]: e.target.value })}
                    />
                    <BusyButton
                      className="btn sm"
                      busy={saving === it.account_id}
                      unavailable={!parcels[it.account_id]?.trim()}
                      onClick={() => handleSave(it)}
                    >
                      Save <span className="sr-only">parcel ID for {it.account_number}</span>
                    </BusyButton>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
    </>
  );
}
