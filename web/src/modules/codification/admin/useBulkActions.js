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


import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { bulkBatches } from './bulkBatches.js';

/** Adds what one batch did to the running total. */
function addResult(total, res) {
  total.affected += res.affected || 0;
  total.children_created += res.children_created || 0;
  total.ocr_used_count += res.ocr_used_count || 0;
  total.failed.push(...(res.failed || []));
  total.warnings.push(...(res.warnings || []));
}

/** Runs one action over the ticked sections, a batch at a time. */
export function useBulkActions({ selection, allChapters, loadCode, showToast }) {
  const { selectedIds, setSelectedIds, bulkMoveChapId, setBulkActionBusy, setBulkProblems } = selection;

  const runBulkTableAction = async (action) => {
    const batches = bulkBatches(action, selectedIds, allChapters);
    if (!selectedIds.size) return;
    if (!batches.length) {
      showToast('None of the selected sections has a PDF to read', 'error');
      return;
    }
    if (action === 'delete' && !(await confirmAction(`Delete ${selectedIds.size} selected section(s) and their nested sub-sections?`))) {
      return;
    }
    if (action === 'move_chapter' && !bulkMoveChapId) {
      showToast('Select a destination chapter', 'error');
      return;
    }
    setBulkActionBusy(true);
    setBulkProblems(null);
    const total = { affected: 0, children_created: 0, ocr_used_count: 0, failed: [], warnings: [] };
    try {
      for (const ids of batches) {
        const res = await api('/api/codification/sections/bulk-action', {
          method: 'POST',
          body: JSON.stringify({
            section_ids: ids,
            action,
            include_descendants: action !== 'reextract',
            target_chapter_id: action === 'move_chapter' ? Number(bulkMoveChapId) : null,
            enable_ocr: true,
            split_children: true,
          }),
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
      showToast(err.message || `Bulk ${action} failed`, 'error');
    } finally {
      // Earlier batches may have gone through even when a later one failed
      setBulkProblems(total);
      await loadCode();
      setBulkActionBusy(false);
    }
  };

  return runBulkTableAction;
}
