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
import { addToSummary, chaptersFromBatch, emptySummary, mergePreviewTree, sectionClashes, summaryText } from './importHelpers.js';
import { saveSettings } from './importSettings.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { DiscoveredUrl, ImportPreview } from '../types.js';
import type { ImportSettings } from './importSettings.js';
import type { ImportRun } from './useImportRun.js';
import { counted } from '../../../core/words.js';
import type { CodeTreeImportOut, CodeUrlImportOut } from '../../../core/apiTypes/index.js';

const URLS_PER_REQUEST = 3;

interface UrlImportOptions {
  run: ImportRun;
  settings: ImportSettings;
  showToast: ShowToast;
}

/** Returns what reads the PDFs at these addresses, for a preview or, with `commit`, to save their sections. */
export function useUrlImport({ run, settings, showToast }: UrlImportOptions) {
  return async (items: DiscoveredUrl[], commit: boolean) => {
    if (!items.length) return;
    await run.perform(async () => {
      run.setSummary(null);
      const summary = emptySummary();
      let committed = false;
      const chunks: DiscoveredUrl[][] = [];
      for (let i = 0; i < items.length; i += URLS_PER_REQUEST) chunks.push(items.slice(i, i + URLS_PER_REQUEST));
      const saveOptions = saveSettings(settings);
      const showProgress = (verb: string, i: number) => run.setProgress({
        label: `${verb} ${Math.min((i + 1) * URLS_PER_REQUEST, items.length)}/${items.length} URLs…`,
        done: i * URLS_PER_REQUEST,
        total: items.length,
      });
      const send = (i: number, save: boolean) => {
        showProgress(save ? 'Importing' : 'Downloading & analyzing', i);
        return api<CodeUrlImportOut>('/api/codification/import-urls', {
          method: 'POST',
          body: JSON.stringify({
            items: chunks[i].map((it) => ({ url: it.url, title: it.title, link_text: it.link_text })),
            commit: save,
            split_children: settings.split_children,
            enable_ocr: settings.enable_ocr,
            ...saveOptions,
          }),
        });
      };
      const analyzeAll = async () => {
        const responses: Partial<ImportPreview>[] = [];
        for (const i of chunks.keys()) responses.push(await send(i, false));
        return mergePreviewTree(responses);
      };
      const saveAnalyzed = async (merged: ImportPreview) => {
        const answers = {};
        for (const i of chunks.keys()) {
          const chapters = chaptersFromBatch(merged.chapters, i);
          if (!chapters.length) continue;
          showProgress('Importing', i);
          addToSummary(summary, await api<CodeTreeImportOut>('/api/codification/import-tree', { method: 'POST', body: JSON.stringify({ chapters, ...saveOptions }), answers }));
          committed = true;
        }
        summary.files_processed = merged.files_processed;
        summary.ocr_files = merged.ocr_files;
        summary.failed.unshift(...merged.failed);
        summary.warnings.unshift(...merged.warnings);
      };
      try {
        if (!commit) {
          const tree = await analyzeAll();
          run.setPreview({ tree, batches: null });
          showToast(`Preview ready: ${counted(tree.files_processed, 'URL PDF')}, ${counted(tree.total_nodes, 'node')}`, 'ok');
          return;
        }
        if (chunks.length > 1) {
          const merged = await analyzeAll();
          // One request cannot see the sections of another, so all are compared before any is saved
          if (sectionClashes(merged.chapters, Boolean(settings.target_chapter_id)).length) {
            run.setPreview({ tree: merged, batches: null });
            throw new Error('Nothing was imported, because some sections have the same number. Correct them in the preview, then save it.');
          }
          await saveAnalyzed(merged);
        } else {
          addToSummary(summary, await send(0, true));
        }
        committed = true;
        showToast(`URL import complete: ${summaryText(summary)}`, summary.failed.length ? 'error' : 'ok');
      } finally {
        if (committed) {
          run.setSummary(summary);
          await refresh('/api/codification');
        }
      }
    });
  };
}
