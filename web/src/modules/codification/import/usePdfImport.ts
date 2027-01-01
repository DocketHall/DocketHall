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
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { addToSummary, buildUploadBatches, emptySummary, mergePreviewTree, saveByBatch, sectionClashes, sortChosenFiles, summaryText } from './importHelpers.js';
import { uploadForm } from './importSettings.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { ImportPreview } from '../types.js';
import type { ImportSettings } from './importSettings.js';
import type { ImportRun } from './useImportRun.js';
import { counted } from '../../../core/words.js';
import type { CodePdfImportOut } from '../../../core/apiTypes/index.js';

/** The files chosen for upload, and analyzing or importing them batch by batch. */
interface PdfImportOptions {
  run: ImportRun;
  settings: ImportSettings;
  showToast: ShowToast;
}

export type PdfImport = ReturnType<typeof usePdfImport>;

export function usePdfImport({ run, settings, showToast }: PdfImportOptions) {
  const [files, setFiles] = useState<File[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);

  const queueFiles = (chosen: File[]) => {
    const sorted = sortChosenFiles(chosen);
    setSkipped(sorted.skipped);
    if (!sorted.valid.length) {
      run.setError(new Error('No .pdf or .zip files were found in what you chose.'));
      return;
    }
    run.setError(null);
    setFiles(sorted.valid);
    run.setPreview(null);
    run.setSummary(null);
  };

  const importFiles = async (commit: boolean) => {
    if (!files.length) return;
    await run.perform(async () => {
      run.setSummary(null);
      const batches = buildUploadBatches(files);
      const summary = emptySummary();
      let doneBatches = 0;
      const showProgress = (verb: string, i: number) => run.setProgress({
        label: `${verb} batch ${i + 1}/${batches.length} (${batches[i].map((f) => f.name).join(', ')})`,
        done: batches.slice(0, i).flat().length,
        total: files.length,
      });
      const send = (i: number, save: boolean) => {
        showProgress(save ? 'Importing' : 'Analyzing', i);
        return api<CodePdfImportOut>('/api/codification/import-pdfs', { method: 'POST', body: uploadForm(settings, batches[i], save) });
      };
      const analyzeAll = async () => {
        const responses: Partial<ImportPreview>[] = [];
        for (const i of batches.keys()) responses.push(await send(i, false));
        return mergePreviewTree(responses);
      };
      try {
        if (!commit) {
          const tree = await analyzeAll();
          run.setPreview({ tree, batches });
          showToast(`Analyzed ${counted(tree.files_processed, 'PDF')} — ${counted(tree.total_nodes || tree.total_sections, 'node')}`, 'ok');
          return;
        }
        if (batches.length > 1) {
          const merged = await analyzeAll();
          // One request cannot see the sections of another, so batches are compared before any is saved
          if (sectionClashes(merged.chapters, Boolean(settings.target_chapter_id)).length) {
            run.setPreview({ tree: merged, batches });
            throw new Error('Nothing was imported, because some sections have the same number. Correct them in the preview, then save it.');
          }
          await saveByBatch({
            batches,
            chapters: merged.chapters,
            uploadForm: (batch, save) => uploadForm(settings, batch, save),
            onStart: (i) => showProgress('Importing', i),
            onSaved: (i, res) => {
              addToSummary(summary, res);
              doneBatches = i + 1;
            },
          });
          summary.files_processed = merged.files_processed;
          summary.ocr_files = merged.ocr_files;
          summary.failed.unshift(...merged.failed);
          summary.warnings = [...new Set([...merged.warnings, ...summary.warnings])];
        } else {
          addToSummary(summary, await send(0, true));
        }
        doneBatches = batches.length;
        run.setPreview(null);
        showToast(`Imported ${counted(summary.files_processed, 'PDF')}: ${summaryText(summary)}`, summary.failed.length ? 'error' : 'ok');
      } finally {
        if (doneBatches) {
          // Leave only what still has to be imported, so trying again does not repeat finished files
          setFiles(batches.slice(doneBatches).flat());
          run.setSummary(summary);
          await refresh('/api/codification');
        }
      }
    });
  };

  return { files, setFiles, skipped, queueFiles, importFiles };
}
