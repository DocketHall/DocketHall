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

import { cityClock } from './cityTime.js';

const ONLY_A_DAY = /^\d{4}-\d{2}-\d{2}$/;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "6:00 PM" in the city, at this moment. */
export const shortTime = (at: Date): string => formatTime(cityClock(at).time);

/** A moment by the city's clock, such as "6 Jan 2027, 6:00 PM". */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return 'Never';
  const at = new Date(iso);
  if (ONLY_A_DAY.test(String(iso)) || Number.isNaN(at.getTime())) return formatDateOnly(iso);
  const { day, time } = cityClock(at);
  return `${formatDateOnly(day)}, ${formatTime(time)}`;
}

/** The day in the city of a moment. `formatDateOnly` keeps the day as written, which in UTC is tomorrow in a US evening. */
export function formatLocalDate(iso: string | null | undefined, empty = ''): string {
  const s = String(iso ?? '').trim();
  const at = new Date(s);
  return ONLY_A_DAY.test(s) || Number.isNaN(at.getTime()) ? formatDateOnly(s, empty) : formatDateOnly(cityClock(at).day);
}

/**
 * Format a calendar date (`YYYY-MM-DD`, optionally with a time) without time zone
 * conversion. `new Date('2026-12-21')` is UTC midnight, i.e. Dec 20 in the US.
 * Text that is not an ISO date is returned unchanged.
 */
export function formatDateOnly(value: string | null | undefined, empty = ''): string {
  const s = String(value ?? '').trim();
  if (!s) return empty;
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})(?:$|[T ])/);
  const day = m && new Date(`${m[0].slice(0, 10)}T00:00:00Z`);
  if (!day || day.getUTCDate() !== Number(m[3])) return s; // no such day, as 30 February
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}`;
}

// The same readings as `parse_clock` in api/app/civic_time.py; tests/fixtures/written_alike.json holds both to it.
const CLOCK_RE = /^(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*(?:([ap])\.?\s*m\b\.?)?/i;

/** The first time in free text ("10:30 PM", "19:00", "7 pm") as "22:30", the value of a time box. "" when there is none. */
export function toTimeInputValue(str: string | null | undefined): string {
  const [, hours, minutes, half] = (str || '').trim().match(CLOCK_RE) || [];
  if (!hours || (minutes === undefined && !half)) return '';
  let hour = Number(hours);
  if (half) {
    if (hour < 1 || hour > 12) return '';
    hour = (hour % 12) + (half.toLowerCase() === 'p' ? 12 : 0);
  }
  if (hour > 23 || Number(minutes || 0) > 59) return '';
  return `${String(hour).padStart(2, '0')}:${minutes || '00'}`;
}

/** A stored time as people read it, "6:00 PM". Text that is not a time is returned unchanged. */
export function formatTime(str: string | null | undefined): string {
  const [hour, minutes] = toTimeInputValue(str).split(':');
  return minutes ? `${Number(hour) % 12 || 12}:${minutes} ${Number(hour) < 12 ? 'AM' : 'PM'}` : (str || '').trim();
}

/**
 * Format a byte count into KB or MB.
 */
export function formatSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function meansFinalized(
  catName: string | null | undefined, configuredCategories: { name?: string; warn_on_leave?: boolean }[] = [],
) {
  const cfg = configuredCategories.find(c => c.name === catName);
  return Boolean(cfg?.warn_on_leave || String(catName || '').toLowerCase().startsWith('finalized'));
}

/** Rewrites 2027-01-10 inside a sentence from the server as "10 Jan 2027". */
export function readableDates(text: unknown) {
  return String(text ?? '').replace(/(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])/g, (d) => formatDateOnly(d));
}
