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

import { useCallback, useMemo, useState } from 'react';
import { listOf } from '../../../core/loaded.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import { useResultAnnouncement } from '../../../public/useResultAnnouncement.js';
import type { CalendarItem } from '../types.js';
import { todayIso } from '../../../core/cityTime.js';
import type { PublicCalendarOut } from '../../../core/apiTypes/index.js';

/** Whether an address names a day that exists, such as 2027-03-05. */
const isDay = (text: string) => /^\d{4}-\d\d-\d\d$/.test(text) && new Date(`${text}T00:00:00Z`).toJSON()?.slice(0, 10) === text;

/** The month on screen (or the one facility of a request page), its facilities, and the day picked. */
export function useCalendarData({ single, facilityId, day }: { single: boolean; facilityId: number | null; day: string }) {
  const [month, setMonth] = useState(() => (isDay(day) ? day : todayIso()).slice(0, 7));
  const [pickedFacility, setFacId] = useState(facilityId ? String(facilityId) : '');
  const [evDate, pickDate] = useState(isDay(day) ? day : '');

  // One facility's answer covers every month, so turning the page there loads nothing.
  const url = single ? '/api/calendar/facilities/public' : `/api/calendar/public?month=${encodeURIComponent(month)}`;
  const answer = usePublicApi<PublicCalendarOut>(url, { keep: true });
  // When a month fails, the facilities stay, so that a request in progress is not lost, but not the events of another month.
  const known = answer.data;
  const items = listOf(single || (answer.stale && !answer.asking) ? undefined : known?.items);
  const data = useMemo(() => ({
    items, booked_slots: listOf(known?.booked_slots), facilities: listOf(known?.facilities).filter((f) => !single || f.id === facilityId),
  }), [items, known, single, facilityId]);
  const loading = answer.loading || (answer.stale && answer.asking);
  const loadError = loading ? '' : answer.error;
  const { facilities } = data;
  const facId = !facilities.length || facilities.some((f) => String(f.id) === pickedFacility) ? pickedFacility : String(facilities[0].id);

  // A typed date turns the calendar to its month. Half-typed years, such as 0002, do not.
  const setEvDate = useCallback((iso: string) => {
    pickDate(iso);
    const year = Number(iso.slice(0, 4));
    const thisYear = Number(todayIso().slice(0, 4));
    if (iso.length === 10 && year >= thisYear && year <= thisYear + 2) setMonth(iso.slice(0, 7));
  }, []);

  // The next search hit opens another day on the page that is already there.
  const [openedDay, setOpenedDay] = useState(day);
  if (day !== openedDay) {
    setOpenedDay(day);
    if (isDay(day)) {
      pickDate(day);
      setMonth(day.slice(0, 7));
    }
  }

  function shiftMonth(delta: number) {
    const [y, m] = month.split('-').map(Number);
    const dt = new Date(y, m - 1 + delta, 1);
    setMonth(`${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`);
  }

  const [yr, mo] = month.split('-').map(Number);
  const firstDow = new Date(yr, mo - 1, 1).getDay();
  const daysInMonth = new Date(Date.UTC(yr, mo, 0)).getUTCDate();
  const monthLabel = new Date(yr, mo - 1, 1).toLocaleString(undefined, { month: 'long', year: 'numeric' });
  const cells: (number | null)[] = [...Array(firstDow).fill(null), ...Array.from({ length: daysInMonth }, (_, i) => i + 1)];
  while (cells.length % 7) cells.push(null);
  const weeks = Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
  useResultAnnouncement(month, single || loading || loadError ? null : `Showing ${monthLabel}`);
  const itemsByDay = useMemo(() => {
    const m: Record<string, CalendarItem[]> = {};
    for (const it of items) {
      if (!m[it.event_date]) m[it.event_date] = [];
      m[it.event_date].push(it);
    }
    return m;
  }, [items]);

  return { month, data, loading, loadError, loadMonth: answer.reload, shiftMonth, monthLabel, noSuchDay: Boolean(day) && !isDay(day), weeks, itemsByDay, facId, setFacId, evDate, setEvDate };
}
