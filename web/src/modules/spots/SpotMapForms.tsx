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
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { SpotMapOut } from '../../core/apiTypes/index.js';

const MAPS = '/api/calendar/spots/maps';

export function NewMapForm({ onAdded }: { onAdded: (id: number) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { name: '' },
    blankAfter: true,
    send: (body) => api<SpotMapOut>(MAPS, { method: 'POST', body }),
    done: async (made) => {
      showToast('Map added');
      await refresh('/api/calendar/spots');
      onAdded(made.id);
    },
  });
  return (
    <Form of={form} className="form-stack">
      <Field label="New map name" required>
        <input maxLength={200} {...form.register('name')} />
      </Field>
      <div className="form-actions"><BusyButton type="submit" className="btn primary" busy={form.busy}>Add map</BusyButton></div>
    </Form>
  );
}

const NUMBERS = ['rows', 'cols', 'first_number', 'pos_row', 'pos_col'] as const;
type NumberKey = typeof NUMBERS[number];
/** A new group as the form holds it: numbers are text once typed. */
type GroupForm = Record<NumberKey, number | string> & { label: string; prefix: string };

const EMPTY_GROUP: GroupForm = { label: '', rows: 4, cols: 2, first_number: 1, prefix: '', pos_row: 1, pos_col: 1 };

export function NewGroupForm({ mapId }: { mapId: number }) {
  const showToast = useToast();
  const form = useAppForm({
    values: EMPTY_GROUP,
    // The next group is often the same, and its numbers go on from this one.
    blankAfter: (sent) => ({ ...sent, label: '', first_number: Number(sent.first_number) + Number(sent.rows) * Number(sent.cols) }),
    send: (values) => {
      const body = { ...values };
      for (const key of NUMBERS) body[key] = Number(body[key]);
      return api<SpotMapOut>(`${MAPS}/${mapId}/groups`, { method: 'POST', body });
    },
    done: async () => {
      showToast('Spots added');
      await refresh('/api/calendar/spots');
    },
  });
  const number = (key: NumberKey, label: string, min: number, max: number) => (
    <Field label={label} required>
      <input type="number" min={min} max={max} {...form.register(key)} />
    </Field>
  );
  return (
    <Form of={form} className="form-stack">
      <Field label="Name (rack, section, area)">
        <input maxLength={128} {...form.register('label')} />
      </Field>
      <div className="field-row short">
        {number('rows', 'Rows', 1, 100)}
        {number('cols', 'Spots per row', 1, 100)}
        {number('first_number', 'First number', 0, 1000000)}
        <Field label="Number prefix">
          <input maxLength={12} {...form.register('prefix')} />
        </Field>
        {number('pos_row', 'Diagram row', 1, 50)}
        {number('pos_col', 'Diagram column', 1, 12)}
      </div>
      <div className="form-actions"><BusyButton type="submit" className="btn primary" busy={form.busy}>Add spots</BusyButton></div>
    </Form>
  );
}
