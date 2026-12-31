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
import { useUnsavedChanges } from './unsavedChanges.js';

/**
 * Fields of `form` that differ from the values it was opened with. Only fields present in `base`
 * count, and values are compared by identity.
 */
export function editedFields<F extends object>(base: F, form: F): Partial<F> {
  const held = Object.fromEntries(Object.keys(base).map((k) => [k, form[k as keyof F]])) as Partial<F>;
  return changedFields(held, base, Object.is);
}

/**
 * Take newer server values into an open form while keeping whatever the user has
 * typed and not saved yet. `opened` is for the request that saves: what those fields held before. `sent` is what was
 * just saved: from then on it is what the person had before them, also in a field they went on typing in.
 */
export function rebaseEdit<F extends object>(
  edit: { base: F; form: F; opened?: F }, nextBase: F, sent: Partial<F> = {},
): { base: F; form: F; opened: F } {
  const base = { ...edit.base, ...sent };
  const opened = { ...(edit.opened ?? edit.base), ...sent };
  const { form } = edit;
  return { base: nextBase, form: { ...nextBase, ...editedFields(base, form) }, opened: openedAfterRefresh(form, base, opened, nextBase) };
}

const sameTrimmed = (a: unknown, b: unknown) => (
  typeof a === 'string' && typeof b === 'string'
    ? a.trim() === b.trim()
    : JSON.stringify(a) === JSON.stringify(b)
);

/** The entries of `next` that differ from `original` (a missing value counts as blank), for a partial update. */
export const changedRecordFields = <T extends object>(next: T, original: Partial<T> | null | undefined) => (
  changedFields(next, original, (v, was) => sameTrimmed(v ?? '', was ?? ''))
);

/** What the fields count as opened with once `next` has come from the server: with unsaved typing, still the earlier text. */
export function openedAfterRefresh<T extends object>(form: T, base: T, opened: T, next: T): T {
  const typed = Object.keys(changedFields(form, base, sameTrimmed)) as (keyof T)[];
  const kept = typed.filter((name) => !sameTrimmed(form[name], next[name])).map((name) => [name, opened[name]]);
  return { ...next, ...Object.fromEntries(kept) };
}

/**
 * Edit form for a record that other actions on the page may also refresh. When the same
 * record comes back from the server, fields the user has edited are kept and the rest take
 * the new values; a different record starts a fresh form.
 *
 * `changes()` returns only the edited fields, `opened()` what they held before, `markSaved()` is called after a successful
 * save, and `reset()` discards edits.
 */
export function useRecordForm<T extends object>(
  recordId: string | number | null | undefined, values: T, { within = '' }: { within?: string } = {},
) {
  const valuesJson = JSON.stringify(values);
  const [form, setForm] = useState<T>(values);
  const baseRef = useRef({ recordId, values });
  // What each field held when the person opened it. For a field with typing in it, a refresh does not change that.
  const openedRef = useRef<T>(values);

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

  const changes = () => changedRecordFields(form, baseRef.current.values);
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

const sameEdit = (a: unknown, b: unknown) => (Array.isArray(a) || Array.isArray(b)
  ? JSON.stringify(a ?? []) === JSON.stringify(b ?? [])
  : (a ?? '') === (b ?? ''));

/**
 * Track what a person has typed separately from the saved record, so new data from the server
 * updates the untouched fields and never discards unsaved ones. Edits are kept per record id.
 * @param saved Current server values by field name
 */
export function useRecordEdits<T extends object>(recordId: string | number, saved: T, { within = '' }: { within?: string } = {}) {
  const [store, setStore] = useState<Record<string, Partial<T>>>({});
  // What each edited field held when it was first edited, so a save can tell that someone else changed it since.
  const [bases, setBases] = useState<Record<string, Partial<T>>>({});
  const edits: Partial<T> = store[recordId] ?? {};
  const changed = changedFields(edits, saved, sameEdit);
  const savedValue = (name: string) => saved[name as keyof T];
  const dirty = Object.keys(changed).length > 0 || Object.keys(store).some((id) => id !== String(recordId));
  useUnsavedChanges(dirty, { within, discard: () => setStore({}) });

  const update = (change: (edits: Partial<T>) => Partial<T>) => setStore((prev) => {
    const next = change({ ...prev[recordId] });
    const { [recordId]: _old, ...others } = prev;
    return Object.keys(next).length ? { ...others, [recordId]: next } : others;
  });

  const rebase = (next: Partial<T>) => setBases((prev) => ({ ...prev, [recordId]: { ...prev[recordId], ...next } }));

  return {
    values: { ...saved, ...edits },
    /** Only the fields that differ from the saved record. */
    changed,
    /** What each changed field held when the person began to change it, for `opened` of the request that saves. */
    opened: Object.fromEntries(Object.keys(changed).map((name) => [name, bases[recordId]?.[name as keyof T] ?? savedValue(name)])) as Partial<T>,
    /** Ids of all records with unsaved edits. */
    dirtyIds: Object.keys(store),
    setValues: (patch: Partial<T>) => {
      rebase(Object.fromEntries(Object.keys(patch).filter((name) => !(name in edits)).map((name) => [name, savedValue(name)])) as Partial<T>);
      update((next) => {
        for (const name of Object.keys(patch) as (keyof T)[]) {
          if (sameEdit(patch[name], saved[name])) delete next[name];
          else next[name] = patch[name];
        }
        return next;
      });
    },
    /** Forget edits that were saved, keeping anything typed while the request was running. */
    markSaved: (submitted: Partial<T>) => {
      // What was typed while the request ran now changes what was just saved.
      rebase(submitted);
      update((next) => {
        for (const name of Object.keys(submitted) as (keyof T)[]) {
          if (sameEdit(next[name], submitted[name])) delete next[name];
        }
        return next;
      });
    },
  };
}
