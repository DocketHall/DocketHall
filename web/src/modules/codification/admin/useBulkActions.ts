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


import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { bulkBatches } from './bulkBatches.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { BulkAction, CodeChapter, ImportFailure } from '../types.js';
import type { Selection } from './useSelection.js';
import type { BulkSectionResultOut } from '../../../core/apiTypes/index.js';

/** Adds what one batch did to the running total. */
interface BulkTotal {
  affected: number;
  children_created: number;
  ocr_used_count: number;
  failed: ImportFailure[];
  warnings: string[];
}

function addResult(total: BulkTotal, res: Partial<BulkTotal>) {
  total.affected += res.affected || 0;
  total.children_created += res.children_created || 0;
  total.ocr_used_count += res.ocr_used_count || 0;
  total.failed.push(...(res.failed || []));
  total.warnings.push(...(res.warnings || []));
}

/** Runs one action over the ticked sections, a batch at a time. */
interface BulkActionsOptions {
  selection: Selection;
  allChapters: CodeChapter[];
  showToast: ShowToast;
}

export function useBulkActions({ selection, allChapters, showToast }: BulkActionsOptions) {
  const { selectedIds, setSelectedIds, bulkMoveChapId, setBulkActionBusy, setBulkProblems } = selection;

  const runBulkTableAction = async (action: BulkAction) => {
    const batches = bulkBatches(action, selectedIds, allChapters);
    if (!selectedIds.size) return;
    if (!batches.length) {
      showToast('None of the selected sections has a PDF to read', 'error');
      return;
    }
    if (action === 'move_chapter' && !bulkMoveChapId) {
      showToast('Select a destination chapter', 'error');
      return;
    }
    setBulkActionBusy(true);
    setBulkProblems(null);
    const total: BulkTotal = { affected: 0, children_created: 0, ocr_used_count: 0, failed: [], warnings: [] };
    const answers = {};
    try {
      for (const ids of batches) {
        const res = await api<BulkSectionResultOut>('/api/codification/sections/bulk-action', {
          method: 'POST',
          body: JSON.stringify({
            section_ids: ids,
            action,
            include_descendants: action !== 'reextract',
            target_chapter_id: action === 'move_chapter' ? Number(bulkMoveChapId) : null,
            enable_ocr: true,
            split_children: true,
          }),
          answers,
        });
        addResult(total, res);
      }
      const extra = total.children_created ? `, ${total.children_created} sub-sections created` : '';
      const ocrNote = total.ocr_used_count ? `, OCR on ${total.ocr_used_count}` : '';
      const failNote = total.failed.length ? ` (${total.failed.length} failed)` : '';
      showToast(`Bulk ${action}: ${total.affected} affected${extra}${ocrNote}${failNote}`, total.failed.length ? 'error' : 'ok');
      if (action === 'delete' || action === 'move_chapter') {
        setSelectedIds(new Set());
      }
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message || `Bulk ${action} failed`, 'error');
    } finally {
      // Earlier batches may have gone through even when a later one failed
      setBulkProblems(total);
      await refresh('/api/codification');
      setBulkActionBusy(false);
    }
  };

  return runBulkTableAction;
}
