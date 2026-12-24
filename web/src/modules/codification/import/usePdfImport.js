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
import { addToSummary, buildUploadBatches, emptySummary, mergePreviewTree, summaryText } from './importHelpers.js';

/** The files chosen for upload, and analyzing or importing them batch by batch. */
export function usePdfImport({ run, uploadForm, showToast, onRefresh }) {
  const { setImportPreview, setPreviewBatches, setImportBusy, setImportError, setProgressInfo, setImportSummary } = run;
  const [importFiles, setImportFiles] = useState([]);
  const [isDragging, setIsDragging] = useState(false);

  const queueFiles = useCallback((rawList) => {
    const valid = Array.from(rawList || []).filter((f) => {
      const lower = (f.name || '').toLowerCase();
      return (lower.endsWith('.pdf') || lower.endsWith('.zip')) && !f.name.startsWith('._');
    });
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
  const queueFromInput = (e) => {
    const picked = Array.from(e.target.files || []);
    e.target.value = '';
    if (picked.length) queueFiles(picked);
  };

  const runBatchedPdfImport = async (commit) => {
    if (!importFiles.length) return;
    const batches = buildUploadBatches(importFiles);
    setImportBusy(true);
    setImportError(null);
    setImportSummary(null);
    const previewResponses = [];
    const summary = emptySummary();
    let doneBatches = 0;
    let processedFiles = 0;
    try {
      for (const batch of batches) {
        setProgressInfo({
          label: `${commit ? 'Importing' : 'Analyzing'} batch ${doneBatches + 1}/${batches.length} (${batch.map(f => f.name).join(', ')})`,
          done: processedFiles,
          total: importFiles.length,
        });
        const res = await api('/api/codification/import-pdfs', { method: 'POST', body: uploadForm(batch, commit) });
        processedFiles += batch.length;
        doneBatches += 1;
        if (commit) addToSummary(summary, res);
        else previewResponses.push(res);
      }
      if (!commit) {
        const merged = mergePreviewTree(previewResponses);
        setImportPreview(merged);
        setPreviewBatches(batches);
        showToast(`Analyzed ${merged.files_processed} PDF(s) — ${merged.total_nodes || merged.total_sections} node(s)`, 'ok');
      } else {
        setImportPreview(null);
        showToast(`Imported ${summary.files_processed} PDF(s): ${summaryText(summary)}`, summary.failed.length ? 'error' : 'ok');
      }
    } catch (err) {
      setImportError(err);
    } finally {
      if (commit && doneBatches) {
        // Leave only what still has to be imported, so trying again does not repeat finished files
        setImportFiles(batches.slice(doneBatches).flat());
        setImportSummary(summary);
        await onRefresh();
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const totalSelectedMb = (importFiles.reduce((sum, f) => sum + (f.size || 0), 0) / (1024 * 1024)).toFixed(1);

  return {
    importFiles,
    setImportFiles,
    isDragging,
    setIsDragging,
    queueFiles,
    queueFromInput,
    runBatchedPdfImport,
    totalSelectedMb,
  };
}
