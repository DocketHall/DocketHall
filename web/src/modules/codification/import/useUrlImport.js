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
import { addToSummary, chaptersFromBatch, emptySummary, mergePreviewTree, sectionClashes, summaryText } from './importHelpers.js';

const URLS_PER_REQUEST = 3;

/** Finding PDF links on a web page or in a list, and importing the chosen ones. */
export function useUrlImport({ run, options, showToast, onRefresh }) {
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
  const [discoveredUrls, setDiscoveredUrls] = useState([]);
  const [selectedUrls, setSelectedUrls] = useState(() => new Set());
  const [urlFilter, setUrlFilter] = useState('');
  const [discoverPageTitle, setDiscoverPageTitle] = useState('');
  const [discoverWarnings, setDiscoverWarnings] = useState([]);

  const runDiscoverUrls = async (mode) => {
    setImportBusy(true);
    setImportError(null);
    try {
      const payload = mode === 'page'
        ? { page_url: crawlPageUrl.trim(), urls_text: '' }
        : { page_url: '', urls_text: crawlUrlsText.trim() };
      const res = await api('/api/codification/discover-urls', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      const items = Array.isArray(res.items) ? res.items : [];
      setDiscoverPageTitle(res.page_title || '');
      setDiscoveredUrls(items);
      setSelectedUrls(new Set(items.map((it) => it.url)));
      setDiscoverWarnings(res.warnings || []);
      showToast(`Found ${items.length} PDF link(s)`, items.length ? 'ok' : 'error');
    } catch (err) {
      setImportError(err);
    } finally {
      setImportBusy(false);
    }
  };

  const runBatchedUrlImport = async (commit) => {
    const items = discoveredUrls.filter((it) => selectedUrls.has(it.url));
    if (!items.length) return;
    setImportBusy(true);
    setImportError(null);
    setImportSummary(null);
    const summary = emptySummary();
    let committed = false;
    const chunks = [];
    for (let i = 0; i < items.length; i += URLS_PER_REQUEST) chunks.push(items.slice(i, i + URLS_PER_REQUEST));
    const saveOptions = {
      target_chapter_id: importTargetChapId ? Number(importTargetChapId) : null,
      overwrite_existing: importOverwrite,
      publish_immediately: importPublishImmediately,
    };
    const showProgress = (verb, i) => setProgressInfo({
      label: `${verb} ${Math.min((i + 1) * URLS_PER_REQUEST, items.length)}/${items.length} URLs…`,
      done: i * URLS_PER_REQUEST,
      total: items.length,
    });
    const send = (i, save) => {
      showProgress(save ? 'Importing' : 'Downloading & analyzing', i);
      return api('/api/codification/import-urls', {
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
      const responses = [];
      for (const i of chunks.keys()) responses.push(await send(i, false));
      return mergePreviewTree(responses);
    };
    const saveAnalyzed = async (merged) => {
      for (const i of chunks.keys()) {
        const chapters = chaptersFromBatch(merged.chapters, i);
        if (!chapters.length) continue;
        showProgress('Importing', i);
        addToSummary(summary, await api('/api/codification/import-tree', { method: 'POST', body: JSON.stringify({ chapters, ...saveOptions }) }));
        committed = true;
      }
      summary.files_processed = merged.files_processed;
      summary.ocr_files = merged.ocr_files;
      summary.failed.unshift(...merged.failed);
      summary.warnings.unshift(...merged.warnings);
    };
    try {
      let merged = null;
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
        showToast(`Preview ready: ${merged.files_processed} URL PDF(s), ${merged.total_nodes} node(s)`, 'ok');
      } else {
        showToast(`URL import complete: ${summaryText(summary)}`, summary.failed.length ? 'error' : 'ok');
      }
    } catch (err) {
      setImportError(err);
    } finally {
      if (committed) {
        setImportSummary(summary);
        await onRefresh();
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const filteredUrls = discoveredUrls.filter((it) => {
    const term = urlFilter.trim().toLowerCase();
    if (!term) return true;
    return `${it.section_number} ${it.title} ${it.link_text} ${it.filename} ${it.url}`.toLowerCase().includes(term);
  });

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
