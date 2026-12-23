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

/**
 * Format an ISO timestamp for local display.
 * @param {string | null | undefined} iso
 * @returns {string}
 */
export function formatDate(iso) {
  if (!iso) return 'Never';
  if (/^\d{4}-\d{2}-\d{2}$/.test(String(iso))) return formatDateOnly(iso);
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

/**
 * Format the local calendar day of a timestamp. `formatDateOnly` keeps the day as written, which for a
 * UTC timestamp is tomorrow during a US evening.
 * @param {string | null | undefined} iso
 * @param {string} [empty]
 * @returns {string}
 */
export function formatLocalDate(iso, empty = '') {
  const s = String(iso ?? '').trim();
  if (!s) return empty;
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return formatDateOnly(s);
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

/**
 * Format a calendar date (`YYYY-MM-DD`, optionally with a time) without time zone
 * conversion. `new Date('2026-12-21')` is UTC midnight, i.e. Dec 20 in the US.
 * Text that is not an ISO date is returned unchanged.
 * @param {string | null | undefined} value
 * @param {string} [empty]
 * @returns {string}
 */
export function formatDateOnly(value, empty = '') {
  const s = String(value ?? '').trim();
  if (!s) return empty;
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})(?:$|[T ])/);
  if (!m) return s;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
    .toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function toTimeInputValue(str) {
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

/**
 * Format 24-hour `HH:MM` time as 12-hour `h:MM AM/PM`.
 * @param {string | null | undefined} str
 * @returns {string}
 */
export function formatTime12h(str) {
  const s = (str || '').trim();
  const m = s.match(/^(\d{2}):(\d{2})$/);
  if (!m) return s;
  const h24 = parseInt(m[1], 10);
  const h12 = h24 % 12 || 12;
  return `${h12}:${m[2]} ${h24 < 12 ? 'AM' : 'PM'}`;
}

/**
 * Format a byte count into KB or MB.
 * @param {number} bytes
 * @returns {string}
 */
export function formatSize(bytes) {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function categoryBadgeClass(catName, configuredCategories = []) {
  const cfg = configuredCategories.find(c => c.name === catName);
  return (cfg?.warn_on_leave || String(catName || '').toLowerCase().startsWith('finalized'))
    ? 'badge active'
    : 'badge neutral';
}

/** Rewrites 2027-01-10 inside a sentence from the server as "Jan 10, 2027". */
export function readableDates(text) {
  return String(text ?? '').replace(/(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])/g, (d) => formatDateOnly(d));
}
