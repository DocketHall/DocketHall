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
import { saveSettings, uploadForm } from './importSettings.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { ImportSettings } from './importSettings.js';
import type { ImportRun } from './useImportRun.js';
import type { CodeTreeImportOut } from '../../../core/apiTypes/index.js';

interface CommitPreviewOptions {
  run: ImportRun;
  settings: ImportSettings;
  /** The uploads behind the preview are all saved. */
  onUploadsSaved: () => void;
  showToast: ShowToast;
}

/** Saves the reviewed preview tree into the City Code. */
export function useCommitPreview({ run, settings, onUploadsSaved, showToast }: CommitPreviewOptions) {
  return async () => {
    if (!run.preview) return;
    const { tree, batches } = run.preview;
    if (!tree.chapters?.length || sectionClashes(tree.chapters, Boolean(settings.target_chapter_id)).length) return;
    await run.perform(async () => {
      run.setSummary(null);
      const summary = emptySummary();
      let remaining = tree.chapters;
      let committed = false;
      try {
        if (batches) {
          await saveByBatch({
            batches,
            chapters: tree.chapters,
            uploadForm: (batch, save) => uploadForm(settings, batch, save),
            onStart: (i) => run.setProgress({ label: `Saving batch ${i + 1}/${batches.length}…`, done: i, total: batches.length }),
            onSaved: (i, res) => {
              addToSummary(summary, res);
              committed = true;
              remaining = remaining
                .map((ch) => ({ ...ch, sections: ch.sections.filter((s) => s._batch !== i) }))
                .filter((ch) => ch.sections.length > 0);
            },
          });
          onUploadsSaved();
        } else {
          addToSummary(summary, await api<CodeTreeImportOut>('/api/codification/import-tree', {
            method: 'POST',
            body: JSON.stringify({
              chapters: tree.chapters.map((ch) => ({ ...ch, sections: ch.sections.map(({ _batch, ...sec }) => sec) })),
              ...saveSettings(settings),
            }),
          }));
          summary.files_processed = tree.files_processed || 0;
          committed = true;
        }
        remaining = [];
        showToast(`Committed: ${summaryText(summary)}`, 'ok');
      } finally {
        if (committed) {
          summary.ocr_files = tree.ocr_files || 0;
          run.setPreview(remaining.length ? { tree: { ...tree, chapters: remaining }, batches } : null);
          run.setSummary(summary);
          await refresh('/api/codification');
        }
      }
    });
  };
}
