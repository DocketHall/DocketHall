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

import { useCallback, useRef, useState } from 'react';
import { rebaseEdit } from '../../records/shared/editDiff.js';
import { caseToForm } from './caseForms.js';

/** The open case and its form. */
export function useCaseSelection() {
  const [selected, setSelected] = useState(null);
  // The open case's form plus the values it was opened with, so a save sends only edits.
  const [edit, setEdit] = useState(null);
  const editForm = edit?.form;
  const setEditForm = (form) => setEdit((prev) => ({ ...prev, form }));
  const selectedIdRef = useRef(null);

  /** Show newer server data for the open case without losing unsaved edits. */
  const applyCase = useCallback((updated, sent = {}) => {
    if (!updated?.id || selectedIdRef.current !== updated.id) return;
    setSelected(updated);
    setEdit((prev) => (prev
      ? rebaseEdit({ base: { ...prev.base, ...sent }, form: prev.form }, caseToForm(updated))
      : prev));
  }, []);

  return { selected, setSelected, edit, setEdit, editForm, setEditForm, selectedIdRef, applyCase };
}
