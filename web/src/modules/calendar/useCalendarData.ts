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

import { listOf, together } from '../../core/loaded.js';
import { useRows } from '../../core/useApi.js';
import type { CalendarEventOut, ReservationOut } from '../../core/apiTypes/index.js';

const SAID = { fallback: 'The calendar could not be loaded' };

/** Reservations (for the chosen status) and city events. */
export function useCalendarData({ statusFilter, rentalsOn, eventsOn }: { statusFilter: string; rentalsOn: boolean; eventsOn: boolean }) {
  const reservations = useRows<ReservationOut>(rentalsOn ? `/api/calendar/reservations?status=${encodeURIComponent(statusFilter)}` : null, SAID);
  const events = useRows<CalendarEventOut>(eventsOn ? '/api/calendar/events' : null, SAID);
  return { reservations: listOf(reservations.data), events: listOf(events.data), ...together(reservations, events) };
}
