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

import { changedFields } from '../../../core/formFields.js';
import React, { useState } from 'react';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { announce } from '../../../core/announce.js';
import { api } from '../../../core/api.js';
import { HourRoundingOptions } from './FacilityFields.jsx';
import type { FormEvent } from 'react';
import type { Facility } from '../types.js';

/** What can be changed here; the fees are edited in the table itself. */
export default function FacilityEditForm({ fac, onClose, load }: { fac: Facility; onClose: () => void; load: () => Promise<void> }) {
  const [opened] = useState({
    name: fac.name, description: fac.description || '', capacity: fac.capacity || '', rules: fac.rules || '', hour_rounding: fac.hour_rounding as string,
  });
  const [form, setForm] = useState(opened);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const id = (field: string) => `facility-${fac.id}-${field}`;
  const field = (name: keyof typeof form, label: string, required = false) => (
    <Field label={label} required={required} className="field-lg">
      <input id={id(name)} value={form[name]} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, [name]: value })); }} />
    </Field>
  );

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const changes = changedFields(form, opened);
      if (Object.keys(changes).length) {
        await api(`/api/calendar/facilities/${fac.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
      }
      await load();
      announce(`${form.name} saved`);
      onClose();
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="stack" aria-label={`Edit facility ${fac.name}`}>
      <div className="row">
        {field('name', 'Facility Name', true)}
        {field('capacity', 'Capacity (optional)')}
        <Field label="Part of an Hour">
          <select id={id('hour_rounding')} value={form.hour_rounding} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, hour_rounding: value })); }}>
            <HourRoundingOptions />
          </select>
        </Field>
      </div>
      <div className="row">
        {field('description', 'Description')}
        {field('rules', 'Rental Rules / Notes')}
      </div>
      <FormError error={error} fields={{ name: id('name'), capacity: id('capacity'), description: id('description'), rules: id('rules'), hour_rounding: id('hour_rounding') }} />
      <div className="cluster">
        <BusyButton type="submit" className="btn sm primary" busy={saving}>Save Facility</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </form>
  );
}
