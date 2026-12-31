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


import { useCallback, useState } from 'react';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { addToSummary, buildUploadBatches, emptySummary, mergePreviewTree, saveByBatch, sectionClashes, sortChosenFiles, summaryText } from './importHelpers.js';
import type { ChangeEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { ImportPreview } from '../types.js';
import type { ImportSettings } from './useImportOptions.js';
import type { ImportRun } from './useImportRun.js';
import { counted } from '../../../core/words.js';
import type { CodePdfImportOut } from '../../../core/apiTypes/index.js';

/** The files chosen for upload, and analyzing or importing them batch by batch. */
interface PdfImportOptions {
  run: ImportRun;
  options: ImportSettings;
  showToast: ShowToast;
}

export type PdfImport = ReturnType<typeof usePdfImport>;

export function usePdfImport({ run, options, showToast }: PdfImportOptions) {
  const { setImportPreview, setPreviewBatches, setImportBusy, setImportError, setProgressInfo, setImportSummary } = run;
  const { uploadForm, importTargetChapId } = options;
  const [importFiles, setImportFiles] = useState<File[]>([]);
  const [skippedFiles, setSkippedFiles] = useState<string[]>([]);
  const [isDragging, setIsDragging] = useState(false);

  const queueFiles = useCallback((rawList: ArrayLike<File> | null | undefined) => {
    const { valid, skipped } = sortChosenFiles(Array.from(rawList || []));
    setSkippedFiles(skipped);
    if (!valid.length) {
      setImportError({ message: 'No .pdf or .zip files were found in what you chose.' });
      return;
    }
    setImportError(null);
    setImportFiles(valid);
    setImportPreview(null);
    setImportSummary(null);
  }, [setImportError, setImportPreview, setImportSummary]);

  // Clear the input so choosing the same files again still counts as a change
  const queueFromInput = (e: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(e.target.files || []);
    e.target.value = '';
    if (picked.length) queueFiles(picked);
  };

  const runBatchedPdfImport = async (commit: boolean) => {
    if (!importFiles.length) return;
    const batches = buildUploadBatches(importFiles);
    setImportBusy(true);
    setImportError(null);
    setImportSummary(null);
    const summary = emptySummary();
    let doneBatches = 0;
    const showProgress = (verb: string, i: number) => setProgressInfo({
      label: `${verb} batch ${i + 1}/${batches.length} (${batches[i].map((f) => f.name).join(', ')})`,
      done: batches.slice(0, i).flat().length,
      total: importFiles.length,
    });
    const send = (i: number, save: boolean) => {
      showProgress(save ? 'Importing' : 'Analyzing', i);
      return api<CodePdfImportOut>('/api/codification/import-pdfs', { method: 'POST', body: uploadForm(batches[i], save) });
    };
    const analyzeAll = async () => {
      const responses: Partial<ImportPreview>[] = [];
      for (const i of batches.keys()) responses.push(await send(i, false));
      return mergePreviewTree(responses);
    };
    try {
      let merged: ImportPreview | null = null;
      if (!commit || batches.length > 1) merged = await analyzeAll();
      // One request cannot see the sections of another, so batches are compared before any is saved
      const clashes = commit && merged ? sectionClashes(merged.chapters, Boolean(importTargetChapId)) : [];
      if (clashes.length) {
        setImportPreview(merged);
        setPreviewBatches(batches);
        setImportError({ message: 'Nothing was imported, because some sections have the same number. Correct them in the preview, then save it.' });
        return;
      }
      if (commit && merged) {
        await saveByBatch({
          batches,
          chapters: merged.chapters,
          uploadForm,
          onStart: (i) => showProgress('Importing', i),
          onSaved: (i, res) => {
            addToSummary(summary, res);
            doneBatches = i + 1;
          },
        });
        doneBatches = batches.length;
        summary.files_processed = merged.files_processed;
        summary.ocr_files = merged.ocr_files;
        summary.failed.unshift(...merged.failed);
        summary.warnings = [...new Set([...merged.warnings, ...summary.warnings])];
      } else if (commit) {
        addToSummary(summary, await send(0, true));
        doneBatches = 1;
      }
      if (!commit) {
        setImportPreview(merged);
        setPreviewBatches(batches);
        // Without commit, the files were analyzed above.
        showToast(`Analyzed ${counted(merged!.files_processed, 'PDF')} — ${counted(merged!.total_nodes || merged!.total_sections, 'node')}`, 'ok');
      } else {
        setImportPreview(null);
        showToast(`Imported ${counted(summary.files_processed, 'PDF')}: ${summaryText(summary)}`, summary.failed.length ? 'error' : 'ok');
      }
    } catch (err) {
      setImportError(err);
    } finally {
      if (commit && doneBatches) {
        // Leave only what still has to be imported, so trying again does not repeat finished files
        setImportFiles(batches.slice(doneBatches).flat());
        setImportSummary(summary);
        await refresh('/api/codification');
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const totalSelectedMb = (importFiles.reduce((sum, f) => sum + (f.size || 0), 0) / (1024 * 1024)).toFixed(1);

  return {
    importFiles,
    setImportFiles,
    skippedFiles,
    isDragging,
    setIsDragging,
    queueFiles,
    queueFromInput,
    runBatchedPdfImport,
    totalSelectedMb,
  };
}
