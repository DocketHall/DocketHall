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

import { viewerTime } from '../../core/cityTime.js';
import { formatDateOnly, formatTime } from '../../core/format.js';

/** "1 Mar 2027, 8:00 AM" from a city-local "YYYY-MM-DDTHH:MM", without shifting time zones. */
export function wallTime(value: string) {
  const [day, time = '00:00'] = String(value).split('T');
  return `${formatDateOnly(day)}, ${formatTime(time)}`;
}

/** Dates alone when a period covers whole days. */
export function span(period: { starts_at: string; ends_at: string }) {
  const wholeDays = period.starts_at.endsWith('T00:00') && period.ends_at.endsWith('T23:59');
  if (!wholeDays) return `${wallTime(period.starts_at)} to ${wallTime(period.ends_at)}`;
  return `${formatDateOnly(period.starts_at)} to ${formatDateOnly(period.ends_at)}`;
}

/** "3:45 PM", in the buyer's own time zone, from a moment. */
export const clockTime = (moment: number | string | Date) => viewerTime(new Date(moment));
