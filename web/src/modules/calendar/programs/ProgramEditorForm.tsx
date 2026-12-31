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
import Form from '../../../core/Form.jsx';
import ProgramBasicFields from './ProgramBasicFields.jsx';
import ProgramEnrollmentFields from './ProgramEnrollmentFields.jsx';
import { ApiError, api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import { EMPTY_FORM, PROGRAM_CATEGORIES, toForm, toPayload } from './programForm.js';
import type { Ref } from 'react';
import type { Program } from '../types.js';
import type { ReservationProgramOut } from '../../../core/apiTypes/index.js';

/** Creates a program, or changes the one in `editing`. */
export default function ProgramEditorForm({ headingRef, editing, onClose }: {
  headingRef: Ref<HTMLHeadingElement>;
  editing: Program | null;
  onClose: () => void;
}) {
  const showToast = useToast();
  const values = editing ? toForm(editing) : EMPTY_FORM;
  const form = useAppForm({
    values,
    record: editing?.id,
    blankAfter: !editing,
    send: async (typed, { opened }) => {
      if (!typed.no_limit && !(Number(typed.capacity) >= 1)) {
        throw new ApiError('Enter a capacity of at least 1, or choose "No limit"', 0, [{ loc: ['body', 'capacity'], msg: 'Required' }]);
      }
      const payload = toPayload(typed);
      if (!editing) return api<ReservationProgramOut>('/api/calendar/programs', { method: 'POST', body: JSON.stringify(payload) });
      const changes = changedFields(payload, toPayload(opened));
      if (!Object.keys(changes).length) return null;
      return api<ReservationProgramOut>(`/api/calendar/programs/${editing.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened: editing });
    },
    done: async (saved) => {
      const promoted = (editing && saved?.promoted_registration_numbers) || [];
      const said = editing ? 'Program updated' : 'Program created';
      showToast(promoted.length ? `${said}. Confirmed from the waitlist: ${promoted.join(', ')}` : said, 'ok');
      onClose();
      await refresh('/api/calendar');
    },
  });
  // A category that is not offered any more stays with the program that has it.
  const categories = PROGRAM_CATEGORIES.includes(values.category) ? PROGRAM_CATEGORIES : [values.category, ...PROGRAM_CATEGORIES];
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{editing ? 'Edit Program / Activity' : 'Create Program / Activity'}</h2>
      <Form of={form} className="stack">
        <div className="card-grid">
          <ProgramBasicFields form={form} categories={categories} />
          <ProgramEnrollmentFields form={form} />
        </div>
        <div>
          <label htmlFor="programsmanagetab-description" className="muted hint-label">Description</label>
          <textarea id="programsmanagetab-description" rows={2} placeholder="Details, equipment needed, etc." {...form.register('description')} />
        </div>
        <label className="check-label">
          <input type="checkbox" {...form.register('is_public')} />
          Visible on the recreation portal
        </label>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
            {form.busy ? 'Saving…' : (editing ? 'Save Changes' : 'Create Program')}
          </BusyButton>
          {editing && (
            <button type="button" className="btn sm" onClick={onClose}>
              Cancel
            </button>
          )}
        </div>
      </Form>
    </div>

  );
}
