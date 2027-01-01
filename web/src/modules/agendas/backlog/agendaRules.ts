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

import type { AgendaCategory, BacklogItem } from '../types.js';

export const MONTHS = [
  '', 'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const STARTING_CATEGORIES: AgendaCategory[] = [
  { name: 'In-Progress Agendas', warn_on_leave: false },
  { name: 'Finalized Agendas', warn_on_leave: true },
];

export function recurrenceLabel(item: Pick<BacklogItem, 'recurrence' | 'recurrence_month'>) {
  if (item.recurrence === 'every_agenda') return 'Every Agenda';
  if (item.recurrence === 'monthly') return 'Monthly';
  if (item.recurrence === 'quarterly') return 'Quarterly';
  if (item.recurrence === 'yearly') return 'Yearly';
  if (item.recurrence === 'first_agenda_month') {
    // A null month finds no name, the same as one out of range.
    const m = MONTHS[item.recurrence_month as number] || `Month ${item.recurrence_month}`;
    return `1st Agenda in ${m}`;
  }
  return 'One-time';
}

/** The categories a city has set up, or the two it starts with. */
export function categoriesOf(prefs: { categories?: AgendaCategory[] } | undefined): AgendaCategory[] {
  return prefs?.categories?.length ? prefs.categories : STARTING_CATEGORIES;
}

/** A category that means an agenda is final: by its name, or because the city marked it. As `means_final` on the server. */
export function isFinalCategory(name: string | null | undefined, categories: AgendaCategory[] = []) {
  const wanted = String(name || '').trim();
  return wanted.toLowerCase().startsWith('finalized')
    || (Array.isArray(categories) && categories.some((c) => c && c.warn_on_leave && c.name === wanted));
}

export function isAgendaFinalized(
  agenda: { finalized_at?: string | null; status?: string } | null | undefined,
  categories: AgendaCategory[] = [],
) {
  if (!agenda) return false;
  return Boolean(agenda.finalized_at) || isFinalCategory(agenda.status, categories);
}
