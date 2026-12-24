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
import { flattenTreeSections } from '../codeHelpers.jsx';
import { bulkBatches } from './bulkBatches.js';

/** Adds what one batch did to the running total. */
function addResult(total, res) {
  total.affected += res.affected || 0;
  total.children_created += res.children_created || 0;
  total.ocr_used_count += res.ocr_used_count || 0;
  total.failed.push(...(res.failed || []));
  total.warnings.push(...(res.warnings || []));
}

/** What is ticked, by name when that is one section. */
function selectionName(selectedIds, allChapters) {
  if (selectedIds.size > 1) return `${selectedIds.size} selected sections`;
  const [id] = selectedIds;
  const only = allChapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch)).find((s) => s.id === id);
  return only ? `section ${only.section_number} (${only.title})` : '1 selected section';
}

const KEPT_IN_HISTORY = 'The text before the change stays in each section’s revision history, but putting it back is done by hand, one section at a time.';

/** What to ask before an action, naming the sections and what will happen to them. */
function bulkQuestion(action, what, chapter) {
  const nested = 'This includes every sub-section nested underneath.';
  return {
    publish: { title: `Publish ${what}?`, message: `The text becomes public on the city website, wherever the chapter and parent section are published too. ${nested}`, confirmLabel: 'Publish' },
    unpublish: { title: `Set ${what} to draft?`, message: `Residents will no longer be able to read the text on the city website. ${nested}`, confirmLabel: 'Set to Draft', danger: true },
    split: { title: `Split ${what} into sub-sections?`, message: `Numbered parts of the text become sections of their own, and there is no single step to join them again. ${nested}`, confirmLabel: 'Split', danger: true },
    reformat: { title: `Clean and format ${what}?`, message: `The saved text is rewritten. ${KEPT_IN_HISTORY} ${nested}`, confirmLabel: 'Clean & Format', danger: true },
    reextract: { title: `Read ${what} from PDF again?`, message: `The text in each PDF replaces the saved text, including corrections made here. Sections without a PDF are left alone. ${KEPT_IN_HISTORY} ${nested}`, confirmLabel: 'Replace Text', danger: true },
    move_chapter: { title: `Move ${what} to ${chapter ? `${chapter.code_prefix} — ${chapter.title}` : 'another chapter'}?`, message: `The text leaves the chapter it is in now. ${nested}`, confirmLabel: 'Move' },
    delete: { title: `Delete ${what}?`, message: `The text, PDFs, images and revision history are deleted. This cannot be undone. ${nested}`, confirmLabel: 'Delete', danger: true },
  }[action];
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
    if (action === 'move_chapter' && !bulkMoveChapId) {
      showToast('Select a destination chapter', 'error');
      return;
    }
    const chapter = allChapters.find((c) => String(c.id) === String(bulkMoveChapId));
    if (!(await confirmAction(bulkQuestion(action, selectionName(selectedIds, allChapters), chapter)))) return;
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
