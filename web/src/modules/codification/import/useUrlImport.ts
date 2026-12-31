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
import { addToSummary, chaptersFromBatch, emptySummary, mergePreviewTree, sectionClashes, summaryText } from './importHelpers.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { DiscoveredUrl, ImportPreview } from '../types.js';
import type { ImportSettings } from './useImportOptions.js';
import type { ImportRun } from './useImportRun.js';
import { counted } from '../../../core/words.js';
import { hasEveryWord } from '../../../core/searchWords.js';
import type { CodeTreeImportOut, CodeUrlImportOut, DiscoveredPdfsOut } from '../../../core/apiTypes/index.js';

const URLS_PER_REQUEST = 3;

/** Finding PDF links on a web page or in a list, and importing the chosen ones. */
interface UrlImportOptions {
  run: ImportRun;
  options: ImportSettings;
  showToast: ShowToast;
}

export type UrlImport = ReturnType<typeof useUrlImport>;

export function useUrlImport({ run, options, showToast }: UrlImportOptions) {
  const { setImportPreview, setPreviewBatches, setImportBusy, setImportError, setProgressInfo, setImportSummary } = run;
  const {
    importTargetChapId,
    importOverwrite,
    importSplitChildren,
    importEnableOcr,
    importPublishImmediately,
  } = options;
  // URL crawler tab state
  const [crawlPageUrl, setCrawlPageUrl] = useState('');
  const [crawlUrlsText, setCrawlUrlsText] = useState('');
  const [discoveredUrls, setDiscoveredUrls] = useState<DiscoveredUrl[]>([]);
  const [selectedUrls, setSelectedUrls] = useState(() => new Set<string>());
  const [urlFilter, setUrlFilter] = useState('');
  const [discoverPageTitle, setDiscoverPageTitle] = useState('');
  const [discoverWarnings, setDiscoverWarnings] = useState<string[]>([]);

  const runDiscoverUrls = async (mode: 'page' | 'list') => {
    setImportBusy(true);
    setImportError(null);
    try {
      const payload = mode === 'page'
        ? { page_url: crawlPageUrl.trim(), urls_text: '' }
        : { page_url: '', urls_text: crawlUrlsText.trim() };
      const res = await api<DiscoveredPdfsOut>('/api/codification/discover-urls', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      const items: DiscoveredUrl[] = Array.isArray(res.items) ? res.items : [];
      setDiscoverPageTitle(res.page_title || '');
      setDiscoveredUrls(items);
      setSelectedUrls(new Set(items.map((it) => it.url)));
      setDiscoverWarnings(res.warnings || []);
      showToast(`Found ${counted(items.length, 'PDF link')}`, items.length ? 'ok' : 'error');
    } catch (err) {
      setImportError(err);
    } finally {
      setImportBusy(false);
    }
  };

  const runBatchedUrlImport = async (commit: boolean) => {
    const items = discoveredUrls.filter((it) => selectedUrls.has(it.url));
    if (!items.length) return;
    setImportBusy(true);
    setImportError(null);
    setImportSummary(null);
    const summary = emptySummary();
    let committed = false;
    const chunks: DiscoveredUrl[][] = [];
    for (let i = 0; i < items.length; i += URLS_PER_REQUEST) chunks.push(items.slice(i, i + URLS_PER_REQUEST));
    const saveOptions = {
      target_chapter_id: importTargetChapId ? Number(importTargetChapId) : null,
      overwrite_existing: importOverwrite,
      publish_immediately: importPublishImmediately,
    };
    const showProgress = (verb: string, i: number) => setProgressInfo({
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
          split_children: importSplitChildren,
          enable_ocr: importEnableOcr,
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
      let merged: ImportPreview | null = null;
      if (!commit || chunks.length > 1) merged = await analyzeAll();
      // One request cannot see the sections of another, so all are compared before any is saved
      if (commit && merged && sectionClashes(merged.chapters, Boolean(importTargetChapId)).length) {
        setImportPreview(merged);
        setPreviewBatches(null);
        setImportError({ message: 'Nothing was imported, because some sections have the same number. Correct them in the preview, then save it.' });
        return;
      }
      if (commit && merged) {
        await saveAnalyzed(merged);
        committed = true;
      } else if (commit) {
        addToSummary(summary, await send(0, true));
        committed = true;
      }
      if (!commit) {
        setImportPreview(merged);
        setPreviewBatches(null);
        // Without commit, the URLs were analyzed above.
        showToast(`Preview ready: ${counted(merged!.files_processed, 'URL PDF')}, ${counted(merged!.total_nodes, 'node')}`, 'ok');
      } else {
        showToast(`URL import complete: ${summaryText(summary)}`, summary.failed.length ? 'error' : 'ok');
      }
    } catch (err) {
      setImportError(err);
    } finally {
      if (committed) {
        setImportSummary(summary);
        await refresh('/api/codification');
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const filteredUrls = discoveredUrls.filter((it) => hasEveryWord(urlFilter, it.section_number, it.title, it.link_text, it.filename, it.url));

  return {
    crawlPageUrl,
    setCrawlPageUrl,
    crawlUrlsText,
    setCrawlUrlsText,
    discoveredUrls,
    selectedUrls,
    setSelectedUrls,
    urlFilter,
    setUrlFilter,
    discoverPageTitle,
    discoverWarnings,
    filteredUrls,
    runDiscoverUrls,
    runBatchedUrlImport,
  };
}
