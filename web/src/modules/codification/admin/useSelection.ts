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


import { useMemo, useState } from 'react';
import { collectChapterSectionIds } from './bulkBatches.js';
import type { CodeChapter, ImportFailure } from '../types.js';

export type Selection = ReturnType<typeof useSelection>;

/** The chapter that was chosen, or the first one when that is no longer in the code. */
export const chapterOrFirst = (chosen: string, chapters: CodeChapter[]) => (
  chapters.some((c) => String(c.id) === chosen) ? chosen : String(chapters[0]?.id ?? '')
);

/** Which sections are ticked, and what the last bulk action or sync reported. */
export function useSelection(allChapters: CodeChapter[]) {
  const [ticked, setSelectedIds] = useState(() => new Set<number>());
  // Without the sections that were deleted since
  const selectedIds = useMemo(() => new Set(allChapters.flatMap(collectChapterSectionIds).filter((id) => ticked.has(id))), [allChapters, ticked]);
  const [chosenChapId, setBulkMoveChapId] = useState('');
  const [bulkActionBusy, setBulkActionBusy] = useState(false);
  const [bulkProblems, setBulkProblems] = useState<{ failed: ImportFailure[]; warnings: string[] } | null>(null);

  const toggleSelectId = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectChapter = (chap: CodeChapter) => {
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
    bulkMoveChapId: chapterOrFirst(chosenChapId, allChapters),
    setBulkMoveChapId,
    bulkActionBusy,
    setBulkActionBusy,
    bulkProblems,
    setBulkProblems,
    toggleSelectId,
    toggleSelectChapter,
  };
}
