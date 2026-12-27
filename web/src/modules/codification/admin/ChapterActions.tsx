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


import React from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { syncLinkedPdfs } from '../linkedPdfSync.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter, EditingChapter } from '../types.js';
import type { Selection } from './useSelection.js';

export interface ChapterActionsProps {
  chapter: CodeChapter;
  selection: Selection;
  loadCode: () => Promise<unknown>;
  showToast: ShowToast;
  setEditingChapter: (chapter: EditingChapter) => void;
}

export default function ChapterActions({ chapter: c, selection, loadCode, showToast, setEditingChapter }: ChapterActionsProps) {
  const { bulkActionBusy, setBulkActionBusy, setBulkProblems } = selection;

  const handleSync = async () => {
    setBulkActionBusy(true);
    setBulkProblems(null);
    try {
      const res = await syncLinkedPdfs({
        chapter_id: c.id,
        only_empty: true,
        reformat_existing: true,
        split_children: true,
        enable_ocr: true,
        split_existing_monoliths: true,
      });
      setBulkProblems(res);
      const failNote = res.failed.length ? `, ${res.failed.length} failed` : '';
      showToast(`Synced ${c.code_prefix}: ${res.imported} imported, ${res.children_created} sub-sections${failNote}`, res.failed.length ? 'error' : 'ok');
      await loadCode();
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message || 'Linked PDF sync failed', 'error');
    } finally {
      setBulkActionBusy(false);
    }
  };

  return (
    <div className="actions">
      <BusyButton
        type="button"
        className="btn sm"
        aria-label={`Sync PDFs for chapter ${c.code_prefix}`}
        busy={bulkActionBusy}
        onClick={handleSync}
      >
        Sync PDFs
      </BusyButton>
      <button
        type="button"
        className="btn sm"
        aria-label={`Edit chapter ${c.code_prefix}`}
        onClick={() => {
          setEditingChapter({
            id: c.id,
            code_prefix: c.code_prefix || '',
            title: c.title || '',
          });
        }}
      >
        Edit Chapter
      </button>
      <button
        type="button"
        className="btn sm"
        aria-label={`${c.is_published !== false ? 'Hide' : 'Publish'} chapter ${c.code_prefix}`}
        onClick={async () => {
          if (c.is_published !== false && !(await confirmAction({
            title: `Hide chapter "${c.code_prefix} — ${c.title}"?`,
            message: 'Residents can no longer read it or its sections until you publish it again.',
            confirmLabel: 'Hide',
          }))) return;
          await api(`/api/codification/chapters/${c.id}`, {
            method: 'PATCH',
            body: JSON.stringify({ is_published: c.is_published === false }),
          });
          await loadCode();
        }}
      >
        {c.is_published !== false ? 'Hide' : 'Publish'}
      </button>
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Delete chapter ${c.code_prefix}`}
        onClick={async () => {
          if (!(await confirmAction({ title: `Delete chapter "${c.code_prefix} — ${c.title}" and all its sections?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true }))) return;
          await api(`/api/codification/chapters/${c.id}`, { method: 'DELETE' });
          showToast('Chapter deleted', 'ok');
          await loadCode();
        }}
      >
        Delete
      </button>
    </div>
  );
}
