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

const NO_EDITS = {};

const same = (a, b) => (Array.isArray(a) || Array.isArray(b)
  ? JSON.stringify(a ?? []) === JSON.stringify(b ?? [])
  : (a ?? '') === (b ?? ''));

/**
 * Track what a person has typed separately from the saved record, so new data from the server
 * updates the untouched fields and never discards unsaved ones. Edits are kept per record id.
 * @param {string | number} recordId
 * @param {Record<string, any>} saved Current server values by field name
 */
export function useRecordEdits(recordId, saved) {
  const [store, setStore] = useState({});
  const edits = store[recordId] || NO_EDITS;
  const changed = Object.fromEntries(Object.entries(edits).filter(([name, value]) => !same(value, saved[name])));

  const update = (change) => setStore((prev) => {
    const next = change({ ...prev[recordId] });
    const { [recordId]: _old, ...others } = prev;
    return Object.keys(next).length ? { ...others, [recordId]: next } : others;
  });

  return {
    values: { ...saved, ...edits },
    /** Only the fields that differ from the saved record. */
    changed,
    /** Ids of all records with unsaved edits. */
    dirtyIds: Object.keys(store),
    setValues: (patch) => update((next) => {
      for (const [name, value] of Object.entries(patch)) {
        if (same(value, saved[name])) delete next[name];
        else next[name] = value;
      }
      return next;
    }),
    /** Forget edits that were saved, keeping anything typed while the request was running. */
    markSaved: (submitted) => update((next) => {
      for (const [name, value] of Object.entries(submitted)) {
        if (same(next[name], value)) delete next[name];
      }
      return next;
    }),
  };
}
