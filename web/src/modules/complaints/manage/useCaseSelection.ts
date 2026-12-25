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
import { rebaseEdit } from '../../../core/recordForm.js';
import { caseToForm } from './caseForms.js';
import type { CaseEditForm } from './caseForms.js';
import type { Complaint, Edit } from '../types.js';

/** The open case and its form. */
export function useCaseSelection() {
  const [selected, setSelected] = useState<Complaint | null>(null);
  // The open case's form plus the values it was opened with, so a save sends only edits.
  const [edit, setEdit] = useState<Edit<CaseEditForm> | null>(null);
  const editForm = edit?.form;
  // Only the open case's panel calls this, so there is an edit to add to.
  const setEditForm = (form: CaseEditForm) => setEdit((prev) => ({ ...prev!, form }));
  const selectedIdRef = useRef<number | null>(null);

  /** Show newer server data for the open case without losing unsaved edits. */
  const applyCase = useCallback((updated: Complaint, sent: Partial<CaseEditForm> = {}) => {
    if (!updated?.id || selectedIdRef.current !== updated.id) return;
    setSelected(updated);
    setEdit((prev) => (prev
      // rebaseEdit is JavaScript and says only `object`; it returns the same fields it was given.
      ? rebaseEdit({ base: { ...prev.base, ...sent }, form: prev.form }, caseToForm(updated)) as Edit<CaseEditForm>
      : prev));
  }, []);

  return { selected, setSelected, edit, setEdit, editForm, setEditForm, selectedIdRef, applyCase };
}
