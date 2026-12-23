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
import BusyButton from '../../../core/BusyButton.jsx';
import { api, formatMoney } from '../../../core/api.js';

/** Shown once every inspection of an issued permit has passed. */
export default function CloseoutNotice({ permit, busy, setBusy, onUpdated, showToast }) {
  const escrowBalance = Number(permit.fee_summary?.escrow_held_cents || 0) / 100;
  return (
    <div
      style={{
        background: '#f0fdf4',
        border: '1px solid #86efac',
        color: '#166534',
        borderRadius: 8,
        padding: '.65rem .85rem',
        marginBottom: '.75rem',
        fontSize: '.88rem',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        flexWrap: 'wrap',
        gap: '.5rem',
      }}
    >
      <div>
        <strong>All Inspections Passed — Ready for Closeout:</strong>{' '}
        Download the Certificate of Occupancy PDF or close this permit.
        {escrowBalance > 0 && (
          <span> (Note: {formatMoney(escrowBalance)} remaining in escrow.)</span>
        )}
      </div>
      <BusyButton
        type="button"
        className="btn sm primary"
        busy={busy || (permit.requires_as_built && permit.as_built_status !== 'approved')}
        title={permit.requires_as_built && permit.as_built_status !== 'approved' ? 'Waiting on approved As-Built drawing.' : undefined}
        onClick={async () => {
          setBusy(true);
          try {
            const updated = await api(`/api/permits/${permit.id}`, {
              method: 'PATCH',
              body: JSON.stringify({ status: 'closed' }),
            });
            onUpdated(updated);
            showToast(`Closed ${permit.permit_number}`, 'ok');
          } catch (err) {
            showToast(err.message, 'error');
          } finally {
            setBusy(false);
          }
        }}
      >
        Mark Permit Closed
      </BusyButton>
    </div>
  );
}
