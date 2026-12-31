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

import { useWatch } from 'react-hook-form';
import { api, formatMoney } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { useToast } from '../../core/toast.jsx';
import type { TaxRollEntry, Thrown } from './types.js';
import type { UtilityAccountOut } from '../../core/apiTypes/index.js';

function ParcelRow({ account, onSaved }: { account: TaxRollEntry; onSaved: () => unknown }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { parcel_id: '' },
    send: async ({ parcel_id }) => {
      try {
        return await api<UtilityAccountOut>(`/api/utilities/accounts/${account.account_id}`, { method: 'PATCH', body: JSON.stringify({ parcel_id: parcel_id.trim() }) });
      } catch (err) {
        showToast((err as Thrown).message || 'Could not save the parcel ID', 'error');
        return NOT_SENT;
      }
    },
    done: async (_, { parcel_id }) => {
      showToast(`${account.account_number} now has parcel ID ${parcel_id.trim()}`, 'ok');
      await onSaved();
    },
  });
  const parcel = useWatch({ control: form.control, name: 'parcel_id' });
  return (
    <tr>
      <td><code>{account.account_number}</code></td>
      <td>{account.customer_name}</td>
      <td>{account.service_address || '—'}</td>
      <td>{formatMoney(Number(account.utility_balance || 0))}</td>
      <td>
        <div className="actions">
          <input aria-label={`Parcel ID for ${account.account_number}`} maxLength={64} {...form.register('parcel_id')} />
          <BusyButton className="btn sm" busy={form.busy} unavailable={!parcel.trim()} onClick={() => form.submit()}>
            Save <span className="sr-only">parcel ID for {account.account_number}</span>
          </BusyButton>
        </div>
      </td>
    </tr>
  );
}

/** Unpaid accounts the county cannot collect from yet, each with a box for its missing parcel ID. */
export default function NoParcelAccounts({ accounts, onSaved }: { accounts: TaxRollEntry[]; onSaved: () => unknown }) {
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
            {accounts.map((it) => <ParcelRow key={it.account_id} account={it} onSaved={onSaved} />)}
          </tbody>
        </DataTable>
      </div>
    </>
  );
}
