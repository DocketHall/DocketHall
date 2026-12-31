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

import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import type { CalendarEvent, Reservation } from './types.js';
import type { CalendarEventOut, ReservationOut } from '../../core/apiTypes/index.js';

/** Reservations (for the chosen status) and city events. */
export function useCalendarData({ statusFilter, rentalsOn, eventsOn }: { statusFilter: string; rentalsOn: boolean; eventsOn: boolean }) {
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const loadSeqRef = useRef(0);

  const loadAll = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    try {
      const [resList, evList] = await Promise.all([
        rentalsOn ? fetchAllPages<ReservationOut>(`/api/calendar/reservations?status=${encodeURIComponent(statusFilter)}`) : Promise.resolve([]),
        eventsOn ? fetchAllPages<CalendarEventOut>('/api/calendar/events') : Promise.resolve([]),
      ]);
      if (seq !== loadSeqRef.current) return;
      setReservations(resList);
      setEvents(evList);
      setLoadError('');
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      setLoadError((err as Error).message || 'The calendar could not be loaded');
    } finally {
      if (seq === loadSeqRef.current) setLoading(false);
    }
  }, [statusFilter, rentalsOn, eventsOn]);

  useEffect(() => {
    // Rows of the previous status filter must not stay under the new one.
    setReservations([]);
    setLoading(true);
    void loadAll();
  }, [loadAll]);

  return { reservations, events, loading, loadError, loadAll };
}
