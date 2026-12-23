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

import { useEffect, useRef, useState } from 'react';
import { changedFields } from '../../core/formFields.js';

const same = (a, b) => (
  typeof a === 'string' && typeof b === 'string'
    ? a.trim() === b.trim()
    : JSON.stringify(a) === JSON.stringify(b)
);

/** The entries of `next` that differ from `original` (a missing value counts as blank), for a partial update. */
export const changedRecordFields = (next, original) => changedFields(next, original, (v, was) => same(v, was ?? ''));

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
      const edited = Object.entries(cur).filter(([k, v]) => !same(v, prev.values[k]));
      return { ...next, ...Object.fromEntries(edited) };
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
