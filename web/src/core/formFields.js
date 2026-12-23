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
 * Keep only the fields that differ from what the form was opened with, so that saving one
 * change does not overwrite what someone else changed in the meantime.
 * @param {Record<string, any>} payload
 * @param {Record<string, any>} original Built the same way as `payload`
 * @param {(value: any, originalValue: any) => boolean} [same] When two values count as unchanged
 * @returns {Record<string, any>}
 */
export function changedFields(payload, original, same = sameJson) {
  return Object.fromEntries(Object.entries(payload).filter(([key, value]) => !same(value, original?.[key])));
}

/**
 * @param {any} a
 * @param {any} b
 */
function sameJson(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

/**
 * Value for `<input type="datetime-local">` (the viewer's local time) from an ISO timestamp.
 * @param {string | null | undefined} iso
 * @returns {string}
 */
export function toDatetimeLocalValue(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/**
 * Values to save for a form: the fields of `empty` only, with text trimmed and numbers
 * converted. Server-managed fields of an opened record (id, dates) are left out.
 * @param {Record<string, any>} empty Blank form, which also gives each field its type
 * @param {Record<string, any>} values
 * @returns {Record<string, any>}
 */
export function formPayload(empty, values) {
  return Object.fromEntries(Object.entries(empty).map(([key, blank]) => {
    const value = values?.[key];
    if (typeof blank === 'number') return [key, Number(value) || 0];
    if (typeof blank === 'boolean') return [key, Boolean(value)];
    return [key, String(value ?? '').trim()];
  }));
}
