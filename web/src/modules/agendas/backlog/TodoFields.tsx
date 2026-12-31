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
import type { ReactNode } from 'react';
import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import { MONTHS } from './agendaRules.js';
import { todoField } from './useTodoForm.js';
import type { TodoForm } from './useTodoForm.js';

/** What is asked about every new to-do. `children` are the questions that one screen adds. */
export default function TodoFields({ form, bodies, children }: { form: TodoForm; bodies: string[]; children?: ReactNode }) {
  const repeats = useWatch({ control: form.control, name: 'recurrence' });
  return (
    <>
      <div className="row gap-below">
        <Field label="Title" className="field-main" required>
          <input placeholder="e.g. Review Water Rates Ordinance" {...todoField(form, 'title')} />
        </Field>
        <Field label="Assigned To (optional)" className="field-sm">
          <input placeholder="e.g. City Engineer" {...todoField(form, 'assigned_to')} />
        </Field>
        <Field label="Target Body" className="field-sm">
          <select {...todoField(form, 'target_body')}>
            <option value="">Any Body</option>
            {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
          </select>
        </Field>
        <Field label="Due / Pop-Up Date">
          <input type="date" {...todoField(form, 'target_date')} />
        </Field>
        <Field label="Recurrence" className="field-md">
          <select {...todoField(form, 'recurrence')}>
            <option value="none">One-time</option>
            <option value="every_agenda">Every Agenda</option>
            <option value="monthly">Monthly</option>
            <option value="quarterly">Quarterly</option>
            <option value="yearly">Yearly</option>
            <option value="first_agenda_month">1st Agenda of Month…</option>
          </select>
        </Field>
        {repeats === 'first_agenda_month' && (
          <Field label="Month">
            <select {...todoField(form, 'recurrence_month')}>
              {MONTHS.slice(1).map((m, idx) => <option key={m} value={idx + 1}>{m}</option>)}
            </select>
          </Field>
        )}
      </div>
      {children}
      <Field label="Description / Notes" className="gap-below">
        <textarea rows={2} placeholder="Details, follow-up notes, or context..." {...todoField(form, 'description')} />
      </Field>
    </>
  );
}
