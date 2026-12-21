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

/** Fields of `form` that differ from the values it was opened with. */
export function changedFields(base, form) {
  return Object.fromEntries(Object.keys(base).filter((k) => form[k] !== base[k]).map((k) => [k, form[k]]));
}

/**
 * Take newer server values into an open form while keeping whatever the user has
 * typed and not saved yet.
 * @param {{ base: object, form: object }} edit
 * @param {object} nextBase
 */
export function rebaseEdit(edit, nextBase) {
  return { base: nextBase, form: { ...nextBase, ...changedFields(edit.base, edit.form) } };
}
