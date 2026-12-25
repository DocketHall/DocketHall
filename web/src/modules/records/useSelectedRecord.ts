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

import { useCallback, useEffect, useRef, useState } from 'react';
import { rebaseEdit } from '../../core/recordForm.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { recordToForm } from './recordFields.js';
import type { RecordForm } from './recordFields.js';
import type { RepositoryRecord } from './types.js';

/** The open record, its unsaved edits, and how newer server data is merged into them. */
export function useSelectedRecord() {
  const [editError, setEditError] = useState<unknown>(null);
  const [selected, setSelected] = useState<RepositoryRecord | null>(null);
  const recordHeadingRef = useViewFocus(selected?.id);
  useEffect(() => { setEditError(null); }, [selected?.id]);
  // The open record's form plus the values it was opened with, so a save sends only edits.
  const [edit, setEdit] = useState<{ base: RecordForm; form: RecordForm } | null>(null);
  const editForm = edit?.form;
  // Only the open record's panel calls this, so there is an edit to add to.
  const setEditForm = (form: RecordForm) => setEdit((prev) => ({ ...prev!, form }));
  const selectedIdRef = useRef<number | null>(null);

  /** Show newer server data for the open record without losing unsaved edits. */
  const applyRecord = useCallback((updated: RepositoryRecord, sent: Partial<RecordForm> = {}) => {
    if (!updated?.id || selectedIdRef.current !== updated.id) return;
    setSelected(updated);
    setEdit((prev) => (prev
      // rebaseEdit is JavaScript and says only `object`; it returns the same fields it was given.
      ? rebaseEdit({ base: { ...prev.base, ...sent }, form: prev.form }, recordToForm(updated)) as { base: RecordForm; form: RecordForm }
      : prev));
  }, []);

  return {
    selected, setSelected, recordHeadingRef, edit, setEdit, editForm, setEditForm,
    editError, setEditError, selectedIdRef, applyRecord,
  };
}
