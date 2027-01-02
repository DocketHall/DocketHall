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

import { api } from '../../../core/api.js';
import type { BacklogItemOut } from '../../../core/apiTypes/index.js';
import { useAppForm } from '../../../core/form.js';
import type { AppForm } from '../../../core/form.js';
import { holdFocus } from '../../../core/holdFocus.js';

/** What every new to-do can say. */
export const EMPTY_TODO = {
  title: '', assigned_to: '', target_body: '', target_date: '', recurrence: 'none', recurrence_month: '1', description: '',
};

/** What one screen or the other asks for besides. */
interface ItemValues {
  /** "council" shows it to council members too, beside the decision it comes from. */
  seen_by?: string;
  section?: string;
  presenter?: string;
  folder?: string;
  recommended_motion?: string;
  fiscal_impact?: string;
}

export type TodoValues = typeof EMPTY_TODO & ItemValues;

export type TodoForm = AppForm<TodoValues>;

/**
 * A new to-do, from what is typed to the item on the server.
 * @param start What the form starts with, by the names the server uses
 * @param options `source` is sent along, and `onSaved` runs once the form is empty again
 */
export function useTodoForm(
  start: TodoValues,
  { source, within, onSaved }: {
    source?: object; onSaved: () => unknown;
    /** The address under which the page keeps what was typed, when that is more than the form's own tab. */
    within?: string;
  },
) {
  return useAppForm({
    values: start,
    blankAfter: true,
    within,
    send: async ({ seen_by, ...values }) => {
      const restore = holdFocus();
      const typed = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value.trim()]));
      await api<BacklogItemOut[]>('/api/agendas/backlog', {
        method: 'POST',
        body: JSON.stringify({
          ...typed,
          target_date: values.target_date || null,
          recurrence_month: values.recurrence === 'first_agenda_month' ? Number(values.recurrence_month) : null,
          ...(seen_by === undefined ? {} : { council_sees: seen_by === 'council' }),
          ...source,
        }),
      });
      return restore;
    },
    done: async (restore) => {
      await onSaved();
      restore();
    },
  });
}

/** What the field called `name` needs. */
export const todoField = (form: TodoForm, name: keyof TodoValues) => ({ id: `todo-${name}`, ...form.register(name) });
