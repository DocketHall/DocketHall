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
import { refresh } from '../../../core/loaded.js';
import { emptySyncResult, syncLinkedPdfs } from '../linkedPdfSync.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CodeChapter, SyncResult } from '../types.js';
import type { ImportSettings } from './useImportOptions.js';
import type { ImportRun } from './useImportRun.js';

/** Importing the PDFs that sections already link to. */
interface LinkedSyncOptions {
  chapters: CodeChapter[];
  run: ImportRun;
  options: ImportSettings;
  showToast: ShowToast;
}

export type LinkedSync = ReturnType<typeof useLinkedSync>;

export function useLinkedSync({ chapters, run, options, showToast }: LinkedSyncOptions) {
  const { setImportBusy, setImportError, setProgressInfo } = run;
  const { importSplitChildren, importEnableOcr } = options;
  // Linked-PDF sync state
  const [bulkOnlyEmpty, setBulkOnlyEmpty] = useState(true);
  const [bulkReformat, setBulkReformat] = useState(true);
  const [bulkResult, setBulkResult] = useState<SyncResult | null>(null);

  const runBulkLinkedImport = async (onlyChapter: CodeChapter | null = null) => {
    const targets = onlyChapter ? [onlyChapter] : chapters;
    if (!targets.length) return;
    setImportBusy(true);
    setImportError(null);
    setBulkResult(null);
    const agg = emptySyncResult();
    const answers = {};
    try {
      for (let i = 0; i < targets.length; i += 1) {
        const ch = targets[i];
        const showProgress = (done = 0, total = 0) => setProgressInfo({
          label: `Syncing ${ch.code_prefix} (${i + 1}/${targets.length})${total ? `, ${done} of ${total} sections` : ''}…`,
          done: i,
          total: targets.length,
        });
        showProgress();
        await syncLinkedPdfs({
          chapter_id: ch.id,
          only_empty: bulkOnlyEmpty,
          reformat_existing: bulkReformat,
          split_children: importSplitChildren,
          enable_ocr: importEnableOcr,
          split_existing_monoliths: importSplitChildren,
        }, agg, showProgress, answers);
      }
      const failNote = agg.failed.length ? `, ${agg.failed.length} failed` : '';
      showToast(`Imported ${agg.imported}, created ${agg.children_created} sub-sections (OCR on ${agg.ocr_used_count} files)${failNote}`, agg.failed.length ? 'error' : 'ok');
    } catch (err) {
      setImportError(err);
    } finally {
      setBulkResult(agg);
      await refresh('/api/codification');
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  return { bulkOnlyEmpty, setBulkOnlyEmpty, bulkReformat, setBulkReformat, bulkResult, runBulkLinkedImport };
}
