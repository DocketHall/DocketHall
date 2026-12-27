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
 * The two hooks tell `unsavedChanges.js` about their edits, so leaving with some asks first. Pass
 * `within` when the page keeps the form while moving between addresses under it. A screen that
 * holds `{ base, form }` itself calls `useUnsavedChanges`.
 */

import { useEffect, useRef, useState } from 'react';
import { changedFields } from './formFields.js';
import type { FieldValues } from './formFields.js';
import type { JsonAnswer } from './types.js';
import { useUnsavedChanges } from './unsavedChanges.js';

/**
 * Fields of `form` that differ from the values it was opened with. Only fields present in `base`
 * count, and values are compared by identity.
 */
export function editedFields(base: FieldValues, form: FieldValues) {
  return changedFields(Object.fromEntries(Object.keys(base).map((k) => [k, form[k]])), base, Object.is);
}

/**
 * Take newer server values into an open form while keeping whatever the user has
 * typed and not saved yet. `opened` is for the request that saves: what those fields held before. `sent` is what was
 * just saved: from then on it is what the person had before them, also in a field they went on typing in.
 */
export function rebaseEdit<F extends FieldValues>(
  edit: { base: F; form: F; opened?: F }, nextBase: F, sent: Partial<F> = {},
): { base: F; form: F; opened: F } {
  const base = { ...edit.base, ...sent };
  const opened = { ...(edit.opened ?? edit.base), ...sent };
  const { form } = edit;
  // `openedAfterRefresh` gives a value for each field of `nextBase`.
  return { base: nextBase, form: { ...nextBase, ...editedFields(base, form) }, opened: openedAfterRefresh(form, base, opened, nextBase) as F };
}

const sameTrimmed = (a: unknown, b: unknown) => (
  typeof a === 'string' && typeof b === 'string'
    ? a.trim() === b.trim()
    : JSON.stringify(a) === JSON.stringify(b)
);

/** The entries of `next` that differ from `original` (a missing value counts as blank), for a partial update. */
export const changedRecordFields = (next: FieldValues, original: FieldValues | null | undefined) => (
  changedFields(next, original, (v, was) => sameTrimmed(v, was ?? ''))
);

/** What the fields count as opened with once `next` has come from the server: with unsaved typing, still the earlier text. */
export function openedAfterRefresh(form: FieldValues, base: FieldValues, opened: FieldValues, next: FieldValues): FieldValues {
  const typed = Object.keys(changedFields(form, base, sameTrimmed)).filter((name) => !sameTrimmed(form[name], next[name]));
  return { ...next, ...Object.fromEntries(typed.map((name) => [name, opened[name]])) };
}

/**
 * Edit form for a record that other actions on the page may also refresh. When the same
 * record comes back from the server, fields the user has edited are kept and the rest take
 * the new values; a different record starts a fresh form.
 *
 * `changes()` returns only the edited fields, `opened()` what they held before, `markSaved()` is called after a successful
 * save, and `reset()` discards edits.
 */
export function useRecordForm<T extends FieldValues>(
  recordId: string | number | null | undefined, values: T, { within = '' }: { within?: string } = {},
) {
  const valuesJson = JSON.stringify(values);
  const [form, setForm] = useState<T>(values);
  const baseRef = useRef({ recordId, values });
  // What each field held when the person opened it. For a field with typing in it, a refresh does not change that.
  const openedRef = useRef<FieldValues>(values);

  useEffect(() => {
    const prev = baseRef.current;
    const next = JSON.parse(valuesJson);
    baseRef.current = { recordId, values: next };
    if (prev.recordId !== recordId) openedRef.current = next;
    setForm((cur) => {
      if (prev.recordId !== recordId) return next;
      openedRef.current = openedAfterRefresh(cur, prev.values, openedRef.current, next);
      // Every field of the form counts, including any it had no value for when opened.
      return { ...next, ...changedFields(cur, prev.values, sameTrimmed) };
    });
  }, [recordId, valuesJson]);

  // Only fields of the form are compared, so what differs is part of one.
  const changes = () => changedRecordFields(form, baseRef.current.values) as Partial<T>;
  const reset = () => setForm(baseRef.current.values);
  useUnsavedChanges(() => Object.keys(changes()).length > 0, { within, discard: reset });

  return {
    form,
    setForm,
    changes,
    /** For `opened` of the request that saves. */
    opened: () => openedRef.current,
    markSaved: () => {
      baseRef.current = { ...baseRef.current, values: form };
      openedRef.current = form;
    },
    reset,
  };
}

const NO_EDITS: FieldValues = {};

const sameEdit = (a: unknown, b: unknown) => (Array.isArray(a) || Array.isArray(b)
  ? JSON.stringify(a ?? []) === JSON.stringify(b ?? [])
  : (a ?? '') === (b ?? ''));

/**
 * Track what a person has typed separately from the saved record, so new data from the server
 * updates the untouched fields and never discards unsaved ones. Edits are kept per record id.
 * @param saved Current server values by field name
 */
export function useRecordEdits(recordId: string | number, saved: FieldValues, { within = '' }: { within?: string } = {}) {
  const [store, setStore] = useState<Record<string, FieldValues>>({});
  // What each edited field held when it was first edited, so a save can tell that someone else changed it since.
  const [bases, setBases] = useState<Record<string, FieldValues>>({});
  const edits = store[recordId] || NO_EDITS;
  const changed = changedFields(edits, saved, sameEdit);
  const dirty = Object.keys(changed).length > 0 || Object.keys(store).some((id) => id !== String(recordId));
  useUnsavedChanges(dirty, { within, discard: () => setStore({}) });

  const update = (change: (edits: FieldValues) => FieldValues) => setStore((prev) => {
    const next = change({ ...prev[recordId] });
    const { [recordId]: _old, ...others } = prev;
    return Object.keys(next).length ? { ...others, [recordId]: next } : others;
  });

  const rebase = (next: FieldValues) => setBases((prev) => ({ ...prev, [recordId]: { ...prev[recordId], ...next } }));

  return {
    values: { ...saved, ...edits },
    /** Only the fields that differ from the saved record. */
    changed,
    /** What each changed field held when the person began to change it, for `opened` of the request that saves. */
    opened: Object.fromEntries(Object.keys(changed).map((name) => [name, (bases[recordId] || NO_EDITS)[name] ?? saved[name]])),
    /** Ids of all records with unsaved edits. */
    dirtyIds: Object.keys(store),
    setValues: (patch: FieldValues) => {
      rebase(Object.fromEntries(Object.keys(patch).filter((name) => !(name in edits)).map((name) => [name, saved[name]])));
      update((next) => {
        for (const [name, value] of Object.entries(patch)) {
          if (sameEdit(value, saved[name])) delete next[name];
          else next[name] = value;
        }
        return next;
      });
    },
    /** Forget edits that were saved, keeping anything typed while the request was running. */
    markSaved: (submitted: Record<string, JsonAnswer>) => {
      // What was typed while the request ran now changes what was just saved.
      rebase(submitted);
      update((next) => {
        for (const [name, value] of Object.entries(submitted)) {
          if (sameEdit(next[name], value)) delete next[name];
        }
        return next;
      });
    },
  };
}
