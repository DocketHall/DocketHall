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
import { addToSummary, emptySummary, mergePreviewTree, summaryText } from './importHelpers.js';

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
    const previewResponses = [];
    const summary = emptySummary();
    let committed = false;
    try {
      for (let i = 0; i < items.length; i += 3) {
        const chunk = items.slice(i, i + 3);
        setProgressInfo({
          label: `${commit ? 'Importing' : 'Downloading & analyzing'} ${Math.min(i + chunk.length, items.length)}/${items.length} URLs…`,
          done: i,
          total: items.length,
        });
        const res = await api('/api/codification/import-urls', {
          method: 'POST',
          body: JSON.stringify({
            items: chunk.map((it) => ({ url: it.url, title: it.title, link_text: it.link_text })),
            commit,
            target_chapter_id: importTargetChapId ? Number(importTargetChapId) : null,
            overwrite_existing: importOverwrite,
            split_children: importSplitChildren,
            enable_ocr: importEnableOcr,
            publish_immediately: importPublishImmediately,
          }),
        });
        if (commit) {
          addToSummary(summary, res);
          committed = true;
        } else {
          previewResponses.push(res);
        }
      }
      if (!commit) {
        const merged = mergePreviewTree(previewResponses);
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
