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
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { api } from '../../core/api.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { Ref } from 'react';
import type { WaitlistEntryOut } from '../../core/apiTypes/index.js';
import type { StaffSpotMap, StaffSpotPeriod } from './types.js';

const BASE = '/api/calendar/spots';
const NOBODY = { name: '', email: '', phone: '', note: '', staff_note: '', joined_on: '' };

/** Adds somebody to the list of a map, or changes `editing`. */
export function WaitingPersonForm({ headingRef, mapId, editing, onClose }: {
  headingRef: Ref<HTMLHeadingElement>;
  mapId: number;
  editing: WaitlistEntryOut | null;
  onClose: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: editing
      ? { name: editing.name, email: editing.email, phone: editing.phone, note: editing.note, staff_note: editing.staff_note, joined_on: editing.joined_on }
      : NOBODY,
    record: editing?.id,
    blankAfter: !editing,
    send: (body) => api<WaitlistEntryOut>(editing ? `${BASE}/waitlist/${editing.id}` : `${BASE}/maps/${mapId}/waitlist`, {
      method: editing ? 'PATCH' : 'POST', body, opened: editing,
    }),
    done: async () => {
      showToast(editing ? 'Saved' : 'Added to the list');
      await refresh(BASE);
      onClose();
    },
  });
  return (
    <div className="card">
      <h2 ref={headingRef}>{editing ? `Edit ${editing.name}` : 'Add somebody to the list'}</h2>
      <Form of={form} className="form-stack">
        <Field label="Name" required>
          <input maxLength={200} {...form.register('name')} />
        </Field>
        <div className="field-row">
          <Field label="Email" hint="An offer is emailed to this address.">
            <input type="email" autoComplete="off" maxLength={EMAIL_LENGTH} {...form.register('email')} />
          </Field>
          <Field label="Phone">
            <input type="tel" autoComplete="off" maxLength={PHONE_LENGTH} {...form.register('phone')} />
          </Field>
          <Field label="Waiting since" hint="Blank = today. An earlier date gives an earlier place.">
            <input type="date" {...form.register('joined_on')} />
          </Field>
        </div>
        <Field label="What they need, such as the size of the boat">
          <input maxLength={500} {...form.register('note')} />
        </Field>
        <Field label="Staff note, such as a deposit received">
          <input maxLength={500} {...form.register('staff_note')} />
        </Field>
        <div className="form-actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>{editing ? 'Save' : 'Add to the list'}</BusyButton>
          {editing && <button type="button" className="btn" onClick={onClose}>Cancel editing</button>}
        </div>
      </Form>
    </div>
  );
}

/** Keeps a spot for one person on the list until a day. */
export function SpotOfferForm({ headingRef, person, map, periods, onClose }: {
  headingRef: Ref<HTMLHeadingElement>;
  person: WaitlistEntryOut;
  map: StaffSpotMap;
  periods: StaffSpotPeriod[];
  onClose: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: { period_id: String(periods[0]?.id ?? ''), spot_id: '', until: '' },
    send: ({ period_id, spot_id, until }) => api<WaitlistEntryOut>(`${BASE}/waitlist/${person.id}/offer`, {
      method: 'POST', body: { period_id: Number(period_id), spot_id: Number(spot_id), until },
    }),
    done: async () => {
      showToast('Offer sent');
      await refresh(BASE);
      onClose();
    },
  });
  return (
    <div className="card">
      <h2 ref={headingRef}>Offer a spot to {person.name}</h2>
      {!periods.length ? <p>No season with this map is turned on. Add one under Seasons &amp; Sales first.</p> : (
        <Form of={form} className="form-stack">
          <div className="field-row">
            <Field label="Season or show" required>
              <select {...form.register('period_id')}>{periods.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
            </Field>
            <Field label="Spot" required>
              <select {...form.register('spot_id')}>
                <option value="">Choose a spot</option>
                {map.groups.flatMap((g) => g.spots).filter((s) => !s.is_blocked).map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
            </Field>
            <Field label="Kept for them until" required>
              <input type="datetime-local" {...form.register('until')} />
            </Field>
          </div>
          <div className="form-actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>Offer the spot</BusyButton>
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
          </div>
        </Form>
      )}
    </div>
  );
}
