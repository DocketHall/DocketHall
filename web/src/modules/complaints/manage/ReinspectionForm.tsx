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

import { useWatch } from 'react-hook-form';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { withTold } from '../../../core/mailStatus.js';
import { useToast } from '../../../core/toast.jsx';
import { emptyReinspection } from './caseForms.js';
import type { ApplyCase } from './useCaseSelection.js';
import type { UserPayload } from '../../../core/types.js';
import type { Complaint } from '../types.js';
import { formatDateOnly } from '../../../core/format.js';
import WordOptions from '../../../core/WordOptions.jsx';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

export default function ReinspectionForm({ selected, applyCase, me }: { selected: Complaint; applyCase: ApplyCase; me?: UserPayload | null }) {
  const showToast = useToast();
  const form = useAppForm({
    values: emptyReinspection(me),
    blankAfter: true,
    send: (values) => api<StaffComplaintOut>(`/api/complaints/${selected.id}/reinspections`, { method: 'POST', body: JSON.stringify(values) }),
    done: async (updated) => {
      applyCase(updated);
      showToast(withTold('Reinspection recorded', updated), 'ok');
      await refresh('/api/complaints');
    },
  });
  const outcome = useWatch({ control: form.control, name: 'outcome' });
  const extended = outcome === 'extended';
  return (
    <Form of={form} className="cluster-center">
      <Field label={extended ? 'New compliance deadline' : 'Inspect date'} required={extended}>
        <input type="date" className="input fit-width" {...form.register('inspect_date')} />
      </Field>
      <select aria-label="Outcome" className="input fit-width" {...form.register('outcome')}>
        <WordOptions kind="reinspection_outcome" />
      </select>
      <label className="labelled-field">
        <span>Field observations / notes</span>
        <input aria-label="Field observations / notes"
          className="input"
          placeholder="Field observations / notes..."
          {...form.register('notes')}
        />
      </label>
      {outcome === 'in_compliance' && (
        <label className="icon-label small-text">
          <input type="checkbox" {...form.register('resolve_if_compliant')} />
          <span>Resolve case</span>
        </label>
      )}
      {extended && (
        <span className="muted small-text">
          The date is the new deadline (current: {formatDateOnly(selected.nov_compliance_deadline || selected.reinspection_date, 'none')}).
        </span>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Log</BusyButton>
    </Form>
  );
}
