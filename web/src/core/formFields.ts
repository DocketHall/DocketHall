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
import type { JsonAnswer } from './types.js';

/** A form's values by field name. */
export type FieldValues = Record<string, JsonAnswer>;

/**
 * Keep only the fields that differ from what the form was opened with, so that saving one
 * change does not overwrite what someone else changed in the meantime.
 * @param original Built the same way as `payload`
 * @param same When two values count as unchanged
 */
export function changedFields(
  payload: FieldValues, original: FieldValues | null | undefined,
  same: (value: JsonAnswer, originalValue: JsonAnswer) => boolean = sameJson,
): FieldValues {
  return Object.fromEntries(Object.entries(payload).filter(([key, value]) => !same(value, original?.[key])));
}

function sameJson(a: unknown, b: unknown) {
  return JSON.stringify(a) === JSON.stringify(b);
}

/**
 * Value for `<input type="datetime-local">` (the viewer's local time) from an ISO timestamp.
 */
export function toDatetimeLocalValue(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/**
 * Values to save for a form: the fields of `empty` only, with text trimmed and numbers
 * converted. Server-managed fields of an opened record (id, dates) are left out.
 * @param empty Blank form, which also gives each field its type
 */
export function formPayload(empty: FieldValues, values: FieldValues | null | undefined): FieldValues {
  return Object.fromEntries(Object.entries(empty).map(([key, blank]) => {
    const value = values?.[key];
    if (typeof blank === 'number') return [key, Number(value) || 0];
    if (typeof blank === 'boolean') return [key, Boolean(value)];
    return [key, String(value ?? '').trim()];
  }));
}
