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

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "6 Jan 2027", by the clock of this browser. The server writes dates the same way (dates.py). */
export function shortDay(d: Date): string {
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}

/** "18:00", by the clock of this browser. */
export function shortTime(d: Date): string {
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

/** Format an ISO timestamp for local display, such as "6 Jan 2027, 18:00". */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return 'Never';
  if (/^\d{4}-\d{2}-\d{2}$/.test(String(iso))) return formatDateOnly(iso);
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return `${shortDay(d)}, ${shortTime(d)}`;
}

/**
 * Format the local calendar day of a timestamp. `formatDateOnly` keeps the day as written, which for a
 * UTC timestamp is tomorrow during a US evening.
 */
export function formatLocalDate(iso: string | null | undefined, empty = ''): string {
  const s = String(iso ?? '').trim();
  if (!s) return empty;
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return formatDateOnly(s);
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return shortDay(d);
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
  if (!m) return s;
  return shortDay(new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
}

export function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function toTimeInputValue(str: string | null | undefined) {
  const s = (str || '').trim();
  if (/^\d{2}:\d{2}$/.test(s)) return s;
  const m = s.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (!m) return '';
  let h = parseInt(m[1], 10);
  const ap = m[3].toUpperCase();
  if (ap === 'PM' && h < 12) h += 12;
  if (ap === 'AM' && h === 12) h = 0;
  return `${String(h).padStart(2, '0')}:${m[2]}`;
}

/** A stored time as people read it, "18:00". Text that is not a time is returned unchanged. */
export function formatTime(str: string | null | undefined): string {
  return toTimeInputValue(str) || (str || '').trim();
}

/**
 * Format a byte count into KB or MB.
 */
export function formatSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function categoryBadgeClass(
  catName: string | null | undefined, configuredCategories: { name?: string; warn_on_leave?: boolean }[] = [],
) {
  const cfg = configuredCategories.find(c => c.name === catName);
  return (cfg?.warn_on_leave || String(catName || '').toLowerCase().startsWith('finalized'))
    ? 'badge active'
    : 'badge neutral';
}

/** Rewrites 2027-01-10 inside a sentence from the server as "10 Jan 2027". */
export function readableDates(text: unknown) {
  return String(text ?? '').replace(/(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])/g, (d) => formatDateOnly(d));
}
