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
import { useViewFocus } from '../../core/useViewFocus.js';
import type { RepositoryRecord } from './types.js';

/** The open record. What is typed about it is kept by RecordEditForm. */
export function useSelectedRecord() {
  const [selected, setSelected] = useState<RepositoryRecord | null>(null);
  const recordHeadingRef = useViewFocus(selected?.id);
  const selectedIdRef = useRef<number | null>(null);

  const show = (rec: RepositoryRecord | null) => {
    if (rec && selectedIdRef.current === rec.id) return;
    selectedIdRef.current = rec?.id ?? null;
    setSelected(rec);
  };

  /** Whether this record is still the open one, for what comes after an answer. */
  const isOpen = useCallback((id: number) => selectedIdRef.current === id, []);

  /** Take newer server data for the open record. */
  const applyRecord = useCallback((updated: RepositoryRecord) => {
    if (updated?.id && isOpen(updated.id)) setSelected(updated);
  }, [isOpen]);

  return { selected, recordHeadingRef, show, isOpen, applyRecord };
}
