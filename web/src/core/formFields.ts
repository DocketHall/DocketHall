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
 * @param original Built the same way as `payload`
 * @param same When two values count as unchanged
 */
export function changedFields<T extends object>(
  payload: T, original: Partial<T> | null | undefined, same: (value: unknown, originalValue: unknown) => boolean = sameJson,
): Partial<T> {
  return Object.fromEntries(Object.entries(payload).filter(([key, value]) => !same(value, original?.[key as keyof T]))) as Partial<T>;
}

function sameJson(a: unknown, b: unknown) {
  return JSON.stringify(a) === JSON.stringify(b);
}

/**
 * Values to save for a form: the fields of `empty` only, with text trimmed and numbers
 * converted. Server-managed fields of an opened record (id, dates) are left out.
 * @param empty Blank form, which also gives each field its type
 */
export function formPayload<T extends object>(empty: T, values: { [K in keyof T]?: unknown } | null | undefined): T {
  return Object.fromEntries(Object.entries(empty).map(([key, blank]) => {
    const value = values?.[key as keyof T];
    if (typeof blank === 'number') return [key, Number(value) || 0];
    if (typeof blank === 'boolean') return [key, Boolean(value)];
    return [key, String(value ?? '').trim()];
  })) as T; // the fields of `empty`, each of its type
}
