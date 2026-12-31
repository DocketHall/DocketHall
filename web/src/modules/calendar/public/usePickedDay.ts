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
import { todayIso } from '../../../core/cityTime.js';
import { isDay } from './months.js';

/** The day picked and the month on screen. `day` is the one in the address, or ''. */
export function usePickedDay(day: string) {
  const [month, setMonth] = useState(() => (isDay(day) ? day : todayIso()).slice(0, 7));
  const [date, setDate] = useState(isDay(day) ? day : '');

  // The next search hit opens another day on the page that is already there.
  const [openedDay, setOpenedDay] = useState(day);
  if (day !== openedDay) {
    setOpenedDay(day);
    if (isDay(day)) {
      setDate(day);
      setMonth(day.slice(0, 7));
    }
  }

  // A typed date turns the calendar to its month. Half-typed years, such as 0002, do not.
  function pick(iso: string) {
    setDate(iso);
    const year = Number(iso.slice(0, 4));
    const thisYear = Number(todayIso().slice(0, 4));
    if (iso.length === 10 && year >= thisYear && year <= thisYear + 2) setMonth(iso.slice(0, 7));
  }

  return { month, setMonth, date, pick };
}
