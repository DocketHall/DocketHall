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

import { useState } from 'react';
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import { useSubmit } from '../../../core/useSubmit.js';

/** What every new to-do can say. A screen that asks for more adds the names to `start`. */
export const EMPTY_TODO = {
  title: '', assigned_to: '', target_body: '', target_date: '', recurrence: 'none', recurrence_month: '1', description: '',
};

export type TodoForm = ReturnType<typeof useTodoForm>;

/**
 * A new to-do, from what is typed to the item on the server.
 * @param start What the form starts with, by the names the server uses
 * @param options `source` is sent along, and `onSaved` runs before the form is emptied
 */
export function useTodoForm(
  start: typeof EMPTY_TODO & Record<string, string>,
  { source, within, onSaved }: {
    source?: object; onSaved: () => unknown;
    /** The address under which the page keeps what was typed, when that is more than the form's own tab. */
    within?: string;
  },
) {
  const [values, setValues] = useState<typeof start>(start);
  const [error, setError] = useState<Error | null>(null);

  const [busy, onSubmit] = useSubmit(async () => {
    setError(null);
    const restore = holdFocus();
    try {
      const typed = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value.trim()]));
      await api('/api/agendas/backlog', {
        method: 'POST',
        body: JSON.stringify({
          ...typed,
          target_date: values.target_date || null,
          recurrence_month: values.recurrence === 'first_agenda_month' ? Number(values.recurrence_month) : null,
          ...source,
        }),
      });
      setValues(start);
      await onSaved();
      restore();
    } catch (err) {
      setError(err as Error); // what a failed request throws is an Error
    }
  });

  useUnsavedChanges(Boolean(within) && Object.keys(start).some((name) => values[name] !== start[name]), { within, discard: () => setValues(start) });

  /** What the field called `name` needs. */
  const field = (name: string) => ({
    id: `todo-${name}`,
    value: values[name],
    onChange: (e: { target: { value: string } }) => { const { value } = e.target; setValues((all) => ({ ...all, [name]: value })); },
  });

  return { field, repeats: values.recurrence, names: Object.keys(start), error, busy, onSubmit };
}
