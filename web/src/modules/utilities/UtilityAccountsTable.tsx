/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React from 'react';
import { formatMoney } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import type { UtilityAccount } from './types.js';
import { inWords } from '../../core/words.js';

export const sideOf = (outside?: boolean) => (outside ? 'outside the city' : 'inside the city');

/** The accounts shown, with what staff can do to each. */
export default function UtilityAccountsTable({ accounts, onApprove, onTransfer, onChangeSide }: {
  accounts: UtilityAccount[];
  onApprove: (account: UtilityAccount) => void;
  onTransfer: (account: UtilityAccount) => void;
  onChangeSide: (account: UtilityAccount) => void;
}) {
  return (
    <div role="region" aria-label="Utility accounts" tabIndex={0} className="scroll-x">
      <DataTable aria-label="Utility accounts">
        <thead>
          <tr>
            <th scope="col">Account #</th>
            <th scope="col">Resident / Customer</th>
            <th scope="col">Service Address</th>
            <th scope="col">Meter ID</th>
            <th scope="col">Parcel ID</th>
            <th scope="col">Status</th>
            <th scope="col">Balance</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((a) => (
            <tr key={a.id}>
              <td><code>{a.account_number}</code></td>
              <td>
                <div>{a.customer_name}</div>
                {a.customer_email && <div className="muted small-text">{a.customer_email}</div>}
              </td>
              <td>
                {a.service_address || '—'}
                {a.outside_city && <> <span className="badge neutral">Outside the city</span></>}
              </td>
              <td>{a.meter_id || '—'}</td>
              <td>{a.parcel_id || '—'}</td>
              <td>
                <span className={`badge ${a.status === 'active' ? 'active' : a.status === 'pending' ? 'draft' : 'disabled'}`}>
                  {inWords('utility_account_status', a.status || 'active')}
                </span>
              </td>
              <td><strong>{formatMoney(Number(a.previous_balance || 0))}</strong></td>
              <td>
                <div className="actions">
                  {a.status === 'pending' && (
                    <button type="button" className="btn sm primary" aria-label={`Approve utility account ${a.account_number}`} onClick={() => onApprove(a)}>
                      Approve
                    </button>
                  )}
                  {a.status === 'active' && (
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`Transfer utility account ${a.account_number}`}
                      onClick={() => onTransfer(a)}
                    >
                      Transfer
                    </button>
                  )}
                  <button type="button" className="btn sm" aria-label={`Mark ${sideOf(!a.outside_city)}: utility account ${a.account_number}`} onClick={() => onChangeSide(a)}>
                    {a.outside_city ? 'Mark inside the city' : 'Mark outside the city'}
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
    </div>
  );
}
