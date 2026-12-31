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

import Field from '../../../core/Field.jsx';
import { api } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { PermitDetail, StaffUser } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** Adds a review step to the permit. */
export default function WorkflowStepForm({ permit, staffUsers, onUpdated }: {
  permit: PermitDetail; staffUsers: StaffUser[]; onUpdated: (permit: PermitDetail) => void;
}) {
  const form = useAppForm({
    values: { step_name: '', assigned_to: '' },
    record: permit.id,
    blankAfter: true,
    send: ({ step_name, assigned_to }) => api<PermitDetailOut>(`/api/permits/${permit.id}/workflow`, {
      method: 'POST',
      body: JSON.stringify({
        step_name: step_name.trim(),
        department: staffUsers.find((u) => u.username === assigned_to)?.title || '',
        assigned_to,
      }),
    }),
    done: (updated) => onUpdated(updated),
  });

  return (
    <Form of={form} className="row entry-form">
      <Field label="Review Step" className="field-wide" required>
        <input id="permitworkflowtab-review-step" placeholder="e.g. Zoning Review, Plan Check, Engineering" {...form.register('step_name')} />
      </Field>
      <div className="field field-grow">
        <label htmlFor="permitworkflowtab-assignee">Assignee</label>
        <select id="permitworkflowtab-assignee" {...form.register('assigned_to')}>
          <option value="">Unassigned</option>
          {staffUsers.map((u) => (
            <option key={u.id} value={u.username}>
              {u.title ? `${u.title} (${u.username})` : u.username}
            </option>
          ))}
        </select>
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Add Step</BusyButton>
    </Form>
  );
}
