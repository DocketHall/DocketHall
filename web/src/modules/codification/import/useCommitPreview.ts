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
import { addToSummary, emptySummary, saveByBatch, sectionClashes, summaryText } from './importHelpers.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { ImportSettings } from './useImportOptions.js';
import type { ImportRun } from './useImportRun.js';
import type { CodeTreeImportOut } from '../../../core/apiTypes/index.js';

/** Saves the reviewed preview tree into the City Code. */
interface CommitPreviewOptions {
  run: ImportRun;
  options: ImportSettings;
  setImportFiles: (files: File[]) => void;
  showToast: ShowToast;
}

export function useCommitPreview({ run, options, setImportFiles, showToast }: CommitPreviewOptions) {
  const { importPreview, previewBatches, setImportPreview, setImportBusy, setImportError, setProgressInfo, setImportSummary } = run;
  const { importTargetChapId, importOverwrite, importPublishImmediately, uploadForm } = options;

  const commitEditedPreview = async () => {
    if (!importPreview?.chapters?.length || sectionClashes(importPreview.chapters, Boolean(importTargetChapId)).length) return;
    setImportBusy(true);
    setImportError(null);
    setImportSummary(null);
    const summary = emptySummary();
    let remaining = importPreview.chapters;
    let committed = false;
    try {
      if (previewBatches) {
        await saveByBatch({
          batches: previewBatches,
          chapters: importPreview.chapters,
          uploadForm,
          onStart: (i) => setProgressInfo({ label: `Saving batch ${i + 1}/${previewBatches.length}…`, done: i, total: previewBatches.length }),
          onSaved: (i, res) => {
            addToSummary(summary, res);
            committed = true;
            remaining = remaining
              .map((ch) => ({ ...ch, sections: ch.sections.filter((s) => s._batch !== i) }))
              .filter((ch) => ch.sections.length > 0);
          },
        });
        setImportFiles([]);
      } else {
        addToSummary(summary, await api<CodeTreeImportOut>('/api/codification/import-tree', {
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
      setImportError(err);
    } finally {
      if (committed) {
        summary.ocr_files = importPreview.ocr_files || 0;
        setImportPreview(remaining.length ? { ...importPreview, chapters: remaining } : null);
        setImportSummary(summary);
        await refresh('/api/codification');
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  return commitEditedPreview;
}
