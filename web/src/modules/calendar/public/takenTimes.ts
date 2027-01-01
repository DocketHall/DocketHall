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

import { formatDateOnly, formatTime } from '../../../core/api.js';
import type { BookedSlot } from '../types.js';

/** The hours asked for. Without `hourly`, the whole day. */
export interface Hours {
  hourly: boolean;
  start: string;
  end: string;
}

const wholeDay = (b: BookedSlot) => (b.rental_mode || 'full_day') === 'full_day' || !b.start_time || !b.end_time;

/** Whether the hours meet one of the day's bookings. */
export function isTaken(slots: BookedSlot[], { hourly, start, end }: Hours) {
  return slots.some((b) => {
    if ((b.rental_mode || 'full_day') === 'full_day' || !hourly) return true;
    if (!start || !end || !b.start_time || !b.end_time) return false;
    return start < b.end_time && end > b.start_time;
  });
}

/** Why the chosen hours cannot be asked for, and what still can. */
export function takenText(name: string, day: string, slots: BookedSlot[], { hourly, hasHourly }: { hourly: boolean; hasHourly: boolean }) {
  const whole = slots.some(wholeDay);
  const date = formatDateOnly(day);
  if (whole && slots.every((b) => b.pending)) {
    return `${name} is held on ${date} for a request that staff have not answered yet. Please choose another date.`;
  }
  if (whole) return `${name} is taken all day on ${date}. Please choose another date.`;
  const hours = slots.map((b) => `${formatTime(b.start_time)}–${formatTime(b.end_time)}`).join(', ');
  if (hourly) return `${name} is taken ${hours} on ${date}. Choose other hours or another date.`;
  if (hasHourly) return `${name} is taken ${hours} on ${date}, so not for the full day. Set Rental Type to Hourly for other hours, or choose another date.`;
  return `${name} is taken for part of ${date}. Please choose another date.`;
}
