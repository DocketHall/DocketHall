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

export const MONTHS = [
  '', 'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

export function recurrenceLabel(item) {
  if (item.recurrence === 'every_agenda') return 'Every Agenda';
  if (item.recurrence === 'monthly') return 'Monthly';
  if (item.recurrence === 'quarterly') return 'Quarterly';
  if (item.recurrence === 'yearly') return 'Yearly';
  if (item.recurrence === 'first_agenda_month') {
    const m = MONTHS[item.recurrence_month] || `Month ${item.recurrence_month}`;
    return `1st Agenda in ${m}`;
  }
  return 'One-time';
}

export function isAgendaFinalized(agenda, categories = []) {
  if (!agenda) return false;
  if (agenda.finalized_at) return true;
  const st = String(agenda.status || '').trim();
  if (st.toLowerCase().startsWith('finalized')) return true;
  return Array.isArray(categories) && categories.some(c => c && (c.warn_on_leave || c.is_final) && c.name === st);
}
