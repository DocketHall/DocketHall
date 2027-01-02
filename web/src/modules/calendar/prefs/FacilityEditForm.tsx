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
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { announce } from '../../../core/announce.js';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import { AgreementField, HourRoundingOptions } from './FacilityAddForm.jsx';
import type { StaffFacility } from '../types.js';
import type { ReservationFacilityOut } from '../../../core/apiTypes/index.js';

/** What can be changed here; the fees are edited in the table itself. */
export default function FacilityEditForm({ fac, onClose }: { fac: StaffFacility; onClose: () => void }) {
  const form = useAppForm({
    values: { name: fac.name, description: fac.description || '', capacity: fac.capacity || '', rules: fac.rules || '', agreement: fac.agreement || '', hour_rounding: fac.hour_rounding },
    send: async (_, { changes, opened }) => {
      if (!Object.keys(changes).length) return;
      await api<ReservationFacilityOut>(`/api/calendar/facilities/${fac.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
    },
    done: async (_, { name }) => {
      await refresh('/api/calendar');
      announce(`${name} saved`);
      onClose();
    },
  });
  const field = (name: 'name' | 'capacity' | 'description' | 'rules', label: string, required = false) => (
    <Field label={label} required={required} className="field-lg">
      <input {...form.register(name)} />
    </Field>
  );

  return (
    <Form of={form} className="stack" aria-label={`Edit facility ${fac.name}`}>
      <div className="row">
        {field('name', 'Facility Name', true)}
        {field('capacity', 'Capacity (optional)')}
        <Field label="Part of an Hour">
          <select {...form.register('hour_rounding')}>
            <HourRoundingOptions />
          </select>
        </Field>
      </div>
      <div className="row">
        {field('description', 'Description')}
        {field('rules', 'Rental Rules / Notes')}
      </div>
      <AgreementField input={form.register('agreement')} />
      <div className="cluster">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save Facility</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}
