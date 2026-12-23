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
import { collectChapterSectionIds } from './bulkBatches.js';

/** Which sections are ticked, and what the last bulk action or sync reported. */
export function useSelection() {
  const [selectedIds, setSelectedIds] = useState(() => new Set());
  const [bulkMoveChapId, setBulkMoveChapId] = useState('');
  const [bulkActionBusy, setBulkActionBusy] = useState(false);
  const [bulkProblems, setBulkProblems] = useState(null); // { failed, warnings }

  const toggleSelectId = (id) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectChapter = (chap) => {
    const chapIds = collectChapterSectionIds(chap);
    if (!chapIds.length) return;
    setSelectedIds((prev) => {
      const next = new Set(prev);
      const allSelected = chapIds.every((id) => next.has(id));
      for (const id of chapIds) {
        if (allSelected) next.delete(id);
        else next.add(id);
      }
      return next;
    });
  };

  return {
    selectedIds,
    setSelectedIds,
    bulkMoveChapId,
    setBulkMoveChapId,
    bulkActionBusy,
    setBulkActionBusy,
    bulkProblems,
    setBulkProblems,
    toggleSelectId,
    toggleSelectChapter,
  };
}
