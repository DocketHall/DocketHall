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
 * How an open form keeps track of what to send and what a reload may replace. Every form saves
 * only what was changed (`changedFields`), and never loses unsaved typing to newer server data.
 * Pick by who holds the values:
 *
 * - `useRecordForm`: one record at a time; another record starts a fresh form.
 * - `useRecordEdits`: drafts are kept for each record while the screen moves between them.
 * - `editedFields` and `rebaseEdit`: the screen holds `{ base, form }` itself.
 *
 * Warnings before leaving with unsaved typing need nothing here: see `unsavedChanges.js`.
 */

import { useEffect, useRef, useState } from 'react';
import { changedFields } from './formFields.js';

/**
 * Fields of `form` that differ from the values it was opened with. Only fields present in `base`
 * count, and values are compared by identity.
 */
export function editedFields(base, form) {
  return changedFields(Object.fromEntries(Object.keys(base).map((k) => [k, form[k]])), base, Object.is);
}

/**
 * Take newer server values into an open form while keeping whatever the user has
 * typed and not saved yet.
 * @param {{ base: object, form: object }} edit
 * @param {object} nextBase
 */
export function rebaseEdit(edit, nextBase) {
  return { base: nextBase, form: { ...nextBase, ...editedFields(edit.base, edit.form) } };
}

const sameTrimmed = (a, b) => (
  typeof a === 'string' && typeof b === 'string'
    ? a.trim() === b.trim()
    : JSON.stringify(a) === JSON.stringify(b)
);

/** The entries of `next` that differ from `original` (a missing value counts as blank), for a partial update. */
export const changedRecordFields = (next, original) => changedFields(next, original, (v, was) => sameTrimmed(v, was ?? ''));

/**
 * Edit form for a record that other actions on the page may also refresh. When the same
 * record comes back from the server, fields the user has edited are kept and the rest take
 * the new values; a different record starts a fresh form.
 *
 * `changes()` returns only the edited fields, `markSaved()` is called after a successful
 * save, and `reset()` discards edits.
 */
export function useRecordForm(recordId, values) {
  const valuesJson = JSON.stringify(values);
  const [form, setForm] = useState(values);
  const baseRef = useRef({ recordId, values });

  useEffect(() => {
    const prev = baseRef.current;
    const next = JSON.parse(valuesJson);
    baseRef.current = { recordId, values: next };
    setForm((cur) => {
      if (prev.recordId !== recordId) return next;
      // Every field of the form counts, including any it had no value for when opened.
      return { ...next, ...changedFields(cur, prev.values, sameTrimmed) };
    });
  }, [recordId, valuesJson]);

  return {
    form,
    setForm,
    changes: () => changedRecordFields(form, baseRef.current.values),
    markSaved: () => { baseRef.current = { ...baseRef.current, values: form }; },
    reset: () => setForm(baseRef.current.values),
  };
}

const NO_EDITS = {};

const sameEdit = (a, b) => (Array.isArray(a) || Array.isArray(b)
  ? JSON.stringify(a ?? []) === JSON.stringify(b ?? [])
  : (a ?? '') === (b ?? ''));

/**
 * Track what a person has typed separately from the saved record, so new data from the server
 * updates the untouched fields and never discards unsaved ones. Edits are kept per record id.
 * @param {string | number} recordId
 * @param {Record<string, any>} saved Current server values by field name
 */
export function useRecordEdits(recordId, saved) {
  const [store, setStore] = useState(/** @type {Record<string, Record<string, any>>} */ ({}));
  const edits = store[recordId] || NO_EDITS;
  const changed = changedFields(edits, saved, sameEdit);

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
        if (sameEdit(value, saved[name])) delete next[name];
        else next[name] = value;
      }
      return next;
    }),
    /** Forget edits that were saved, keeping anything typed while the request was running. */
    markSaved: (submitted) => update((next) => {
      for (const [name, value] of Object.entries(submitted)) {
        if (sameEdit(next[name], value)) delete next[name];
      }
      return next;
    }),
  };
}
