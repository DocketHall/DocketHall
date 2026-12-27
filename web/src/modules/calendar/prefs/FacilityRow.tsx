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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import PageLinks from '../../../core/PageLinks.jsx';
import RowActions from '../../../core/RowActions.jsx';
import { announce } from '../../../core/announce.js';
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { facilitySlug, reservePath } from '../../../core/reservePaths.js';
import FacilityEditForm from './FacilityEditForm.jsx';
import type useFacilityFees from './useFacilityFees.jsx';
import type { Facility } from '../types.js';

type FeeTools = ReturnType<typeof useFacilityFees>;

function deleteQuestion(fac: Facility) {
  const total = fac.reservation_count || 0;
  if (!total) return `Delete "${fac.name}"? It has no reservations.`;
  const upcoming = fac.upcoming_reservation_count || 0;
  return `Delete "${fac.name}" and its ${total} ${total === 1 ? 'reservation' : 'reservations'}, ${
    upcoming || 'none'} of them still to come? The people who made them are not emailed.`;
}

export default function FacilityRow({ fac, feeErrorProps, feeError, saveFee, load }: FeeTools & {
  fac: Facility;
  load: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  return (
    <>
    <tr>
      <td>
        <strong>{fac.name}</strong>
        {fac.description && <div className="muted small-text">{fac.description}</div>}
      </td>
      <td>
        <input
          aria-label={`Daily fee for ${fac.name}`}
          {...feeErrorProps(fac, 'daily_fee')}
          className="input-xs"
          defaultValue={fac.daily_fee}
          onBlur={(e) => {
            if (!e.target.value.trim()) e.target.value = fac.daily_fee;
            saveFee(e.target, fac, 'daily_fee', 'daily fee');
          }}
        />
        {feeError(fac, 'daily_fee')}
      </td>
      <td>
        <input
          aria-label={`Hourly fee for ${fac.name}`}
          {...feeErrorProps(fac, 'hourly_fee')}
          className="input-xs"
          placeholder="None"
          defaultValue={fac.hourly_fee || ''}
          onBlur={(e) => saveFee(e.target, fac, 'hourly_fee', 'hourly fee')}
        />
        {feeError(fac, 'hourly_fee')}
      </td>
      <td>
        <input
          aria-label={`Deposit for ${fac.name}`}
          {...feeErrorProps(fac, 'deposit_amount')}
          className="input-xs"
          placeholder="None"
          defaultValue={fac.deposit_amount || ''}
          onBlur={(e) => saveFee(e.target, fac, 'deposit_amount', 'deposit')}
        />
        {feeError(fac, 'deposit_amount')}
      </td>
      <td>{fac.capacity || '—'}</td>
      <td>
        <span className={`badge ${fac.is_active ? 'active' : 'disabled'}`}>
          {fac.is_active ? 'Active' : 'Hidden'}
        </span>
      </td>
      <td>
        <RowActions label={`More actions for facility ${fac.name}`} focusGroup="facility-remove">
          <button
            type="button"
            className="btn sm"
            aria-label={`Edit facility ${fac.name}`}
            aria-expanded={editing}
            onClick={() => setEditing((open) => !open)}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn sm"
            aria-label={fac.is_active ? `Hide facility ${fac.name}` : `Enable facility ${fac.name}`}
            onClick={async () => {
              if (fac.is_active && !(await confirmAction({
                title: `Hide "${fac.name}"?`,
                message: 'Residents can no longer request it until you enable it again. Reservations already made stay.',
                confirmLabel: 'Hide',
              }))) return;
              await api(`/api/calendar/facilities/${fac.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ is_active: !fac.is_active }),
              });
              await load();
              announce(`${fac.name} ${fac.is_active ? 'hidden' : 'enabled'}`);
            }}
          >
            {fac.is_active ? 'Hide' : 'Enable'}
          </button>
            <PageLinks path={reservePath(facilitySlug(fac))} name={fac.name} />
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete facility ${fac.name}`}
            data-focus-group="facility-remove"
            onClick={async (e) => {
              const restore = holdFocus(e.currentTarget);
              if (!(await confirmAction(deleteQuestion(fac)))) return;
              await api(`/api/calendar/facilities/${fac.id}`, { method: 'DELETE' });
              await load();
              announce(`Removed ${fac.name}`);
              restore();
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
    {editing && (
      <tr><td colSpan={7}><FacilityEditForm fac={fac} load={load} onClose={() => setEditing(false)} /></td></tr>
    )}
    </>
  );
}
