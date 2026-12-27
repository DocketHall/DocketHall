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
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import { MONTHS } from './agendaRules.js';
import type { TodoForm } from './useTodoForm.js';

/** What is asked about every new to-do. `children` are the questions that one screen adds. */
export default function TodoFields({ todo, bodies, children }: { todo: TodoForm; bodies: string[]; children?: ReactNode }) {
  const { field, repeats, names, error } = todo;
  return (
    <>
      <div className="row gap-below">
        <Field label="Title" className="field-main" required>
          <input placeholder="e.g. Review Water Rates Ordinance" {...field('title')} />
        </Field>
        <Field label="Assigned To (optional)" className="field-sm">
          <input placeholder="e.g. City Engineer" {...field('assigned_to')} />
        </Field>
        <Field label="Target Body" className="field-sm">
          <select {...field('target_body')}>
            <option value="">Any Body</option>
            {bodies.map((b) => <option key={b} value={b}>{b}</option>)}
          </select>
        </Field>
        <Field label="Due / Pop-Up Date">
          <input type="date" {...field('target_date')} />
        </Field>
        <Field label="Recurrence" className="field-md">
          <select {...field('recurrence')}>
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
            <select {...field('recurrence_month')}>
              {MONTHS.slice(1).map((m, idx) => <option key={m} value={idx + 1}>{m}</option>)}
            </select>
          </Field>
        )}
      </div>
      {children}
      <Field label="Description / Notes" className="gap-below">
        <textarea rows={2} placeholder="Details, follow-up notes, or context..." {...field('description')} />
      </Field>
      <FormError error={error} fields={Object.fromEntries(names.map((name) => [name, `todo-${name}`]))} />
    </>
  );
}
