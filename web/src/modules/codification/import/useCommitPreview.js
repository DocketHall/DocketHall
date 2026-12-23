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
import { addToSummary, chaptersFromBatch, emptySummary, summaryText } from './importHelpers.js';

/** Saves the reviewed preview tree into the City Code. */
export function useCommitPreview({ run, options, setImportFiles, showToast, onRefresh }) {
  const { importPreview, previewBatches, setImportPreview, setImportBusy, setProgressInfo, setImportSummary } = run;
  const { importTargetChapId, importOverwrite, importPublishImmediately, uploadForm } = options;

  /** Send each batch's files with its part of the reviewed tree, so every PDF stays with its sections. */
  const commitByBatch = async (summary, onBatchSaved) => {
    for (const [i, files] of previewBatches.entries()) {
      const part = chaptersFromBatch(importPreview.chapters, i);
      if (!part.length) continue;
      setProgressInfo({ label: `Saving batch ${i + 1}/${previewBatches.length}…`, done: i, total: previewBatches.length });
      const fd = uploadForm(files, true);
      fd.append('override_tree', new Blob([JSON.stringify(part)], { type: 'application/json' }), 'tree.json');
      addToSummary(summary, await api('/api/codification/import-pdfs', { method: 'POST', body: fd }));
      onBatchSaved(i);
    }
    setImportFiles([]);
  };

  const commitEditedPreview = async () => {
    if (!importPreview?.chapters?.length) return;
    setImportBusy(true);
    setImportSummary(null);
    const summary = emptySummary();
    let remaining = importPreview.chapters;
    let committed = false;
    try {
      if (previewBatches) {
        await commitByBatch(summary, (i) => {
          committed = true;
          remaining = remaining
            .map((ch) => ({ ...ch, sections: ch.sections.filter((s) => s._batch !== i) }))
            .filter((ch) => ch.sections.length > 0);
        });
      } else {
        addToSummary(summary, await api('/api/codification/import-tree', {
          method: 'POST',
          body: JSON.stringify({
            chapters: importPreview.chapters.map((ch) => ({ ...ch, sections: ch.sections.map(({ _batch, ...sec }) => sec) })),
            target_chapter_id: importTargetChapId ? Number(importTargetChapId) : null,
            overwrite_existing: importOverwrite,
            publish_immediately: importPublishImmediately,
          }),
        }));
        summary.files_processed = importPreview.files_processed || 0;
        committed = true;
      }
      remaining = [];
      showToast(`Committed: ${summaryText(summary)}`, 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to commit preview tree', 'error');
    } finally {
      if (committed) {
        summary.ocr_files = importPreview.ocr_files || 0;
        setImportPreview(remaining.length ? { ...importPreview, chapters: remaining } : null);
        setImportSummary(summary);
        await onRefresh();
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  return commitEditedPreview;
}
