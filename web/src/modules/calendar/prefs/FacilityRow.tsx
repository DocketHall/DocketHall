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
import Tag from '../../../core/Tag.jsx';
import PageLinks from '../../../core/PageLinks.jsx';
import RowActions from '../../../core/RowActions.jsx';
import RowTextBox from '../../../core/RowTextBox.jsx';
import { openInstead, useEditAddress } from '../../../core/useEditAddress.js';
import { announce } from '../../../core/announce.js';
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { refresh } from '../../../core/loaded.js';
import { facilitySlug, reservePath } from '../../../core/reservePaths.js';
import FacilityEditForm from './FacilityEditForm.jsx';
import type useFacilityFees from './useFacilityFees.jsx';
import type { StaffFacility } from '../types.js';

type FeeTools = ReturnType<typeof useFacilityFees>;

export default function FacilityRow({ fac, feeErrorProps, feeError, saveFee }: FeeTools & { fac: StaffFacility }) {
  const [editing, setEditing] = useState(false);
  useEditAddress('facility', {
    rows: [fac], editingId: editing ? fac.id : null, open: () => setEditing(true), close: () => setEditing(false),
  });
  return (
    <>
    <tr>
      <td>
        <strong>{fac.name}</strong>
        {fac.description && <div className="muted small-text">{fac.description}</div>}
      </td>
      <td>
        <RowTextBox
          aria-label={`Daily fee for ${fac.name}`}
          {...feeErrorProps(fac, 'daily_fee')}
          className="input-xs"
          saved={fac.daily_fee}
          onSave={(fee, was) => fee && saveFee(fee, was, fac, 'daily_fee', 'daily fee')}
        />
        {feeError(fac, 'daily_fee')}
      </td>
      <td>
        <RowTextBox
          aria-label={`Hourly fee for ${fac.name}`}
          {...feeErrorProps(fac, 'hourly_fee')}
          className="input-xs"
          placeholder="None"
          saved={fac.hourly_fee}
          onSave={(fee, was) => saveFee(fee, was, fac, 'hourly_fee', 'hourly fee')}
        />
        {feeError(fac, 'hourly_fee')}
        {fac.hourly_examples && <div className="muted small-text">{fac.hourly_examples}</div>}
      </td>
      <td>
        <RowTextBox
          aria-label={`Deposit for ${fac.name}`}
          {...feeErrorProps(fac, 'deposit_amount')}
          className="input-xs"
          placeholder="None"
          saved={fac.deposit_amount}
          onSave={(fee, was) => saveFee(fee, was, fac, 'deposit_amount', 'deposit')}
        />
        {feeError(fac, 'deposit_amount')}
      </td>
      <td>{fac.capacity || '—'}</td>
      <td>
        <Tag tone={fac.is_active ? 'ok' : 'danger'}>
          {fac.is_active ? 'Active' : 'Hidden'}
        </Tag>
      </td>
      <td>
        <RowActions label={`More actions for facility ${fac.name}`} focusGroup="facility-remove">
          <button
            type="button"
            className="btn sm"
            aria-label={`Edit facility ${fac.name}`}
            aria-expanded={editing}
            onClick={() => (editing ? setEditing(false) : openInstead(() => setEditing(true)))}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn sm"
            aria-label={fac.is_active ? `Hide facility ${fac.name}` : `Enable facility ${fac.name}`}
            onClick={async () => {
              await api(`/api/calendar/facilities/${fac.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ is_active: !fac.is_active }),
              });
              await refresh('/api/calendar');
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
              await api(`/api/calendar/facilities/${fac.id}`, { method: 'DELETE' });
              await refresh('/api/calendar');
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
      <tr><td colSpan={7}><FacilityEditForm fac={fac} onClose={() => setEditing(false)} /></td></tr>
    )}
    </>
  );
}
