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


import React, { useCallback, useState } from 'react';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import ImportProblems from './ImportProblems.jsx';
import { emptySyncResult, syncLinkedPdfs } from './linkedPdfSync.js';
import { PreviewTreeNode } from './SectionEditor.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';

// A batch is one request, and the web server refuses bodies over 100 MB
const MAX_BATCH_FILES = 3;
const MAX_BATCH_BYTES = 90 * 1024 * 1024;

const SUMMARY_COUNTS = [
  'files_processed', 'chapters_created', 'sections_created', 'sections_updated', 'sections_skipped', 'published_skipped',
  'children_created', 'children_updated', 'ocr_files',
];

function emptySummary() {
  return { ...Object.fromEntries(SUMMARY_COUNTS.map((k) => [k, 0])), warnings: [], failed: [] };
}

function addToSummary(summary, res) {
  for (const k of SUMMARY_COUNTS) summary[k] += res[k] || 0;
  summary.warnings.push(...(res.warnings || []));
  summary.failed.push(...(res.failed || []));
}

function summaryText(summary) {
  return `${summary.chapters_created} chapter(s), ${summary.sections_created + summary.children_created} created, `
    + `${summary.sections_updated + summary.children_updated} updated${summary.failed.length ? `, ${summary.failed.length} failed` : ''}`;
}

/** The part of an edited preview that came from one upload batch, without the batch markers. */
function chaptersFromBatch(chapters, batchIndex) {
  return chapters
    .map((ch) => ({
      ...ch,
      sections: ch.sections.filter((s) => s._batch === batchIndex).map(({ _batch, ...sec }) => sec),
    }))
    .filter((ch) => ch.sections.length > 0);
}

/** A section's text followed by all of its sub-sections, at every level. */
function flattenedText(node) {
  const parts = [node.body || ''];
  for (const c of node.children || []) {
    const text = flattenedText(c);
    parts.push(`${c.section_number}. ${c.title}${text ? `\n\n${text}` : ''}`);
  }
  return parts.filter(Boolean).join('\n\n');
}

function mergePreviewTree(responses) {
  const chapters = [];
  const chapMap = new Map();
  const warnings = [];
  const failed = [];
  let filesProcessed = 0;
  let ocrFiles = 0;
  let ocrPages = 0;
  let totalNodes = 0;
  let totalSections = 0;

  for (const [batchIndex, res] of responses.entries()) {
    filesProcessed += res.files_processed || 0;
    ocrFiles += res.ocr_files || 0;
    ocrPages += res.ocr_pages || 0;
    totalNodes += res.total_nodes || 0;
    totalSections += res.total_sections || 0;
    if (Array.isArray(res.warnings)) warnings.push(...res.warnings);
    if (Array.isArray(res.failed)) failed.push(...res.failed);
    for (const ch of res.chapters || []) {
      const key = String(ch.code_prefix || 'General').toLowerCase();
      let bucket = chapMap.get(key);
      if (!bucket) {
        bucket = { code_prefix: ch.code_prefix, title: ch.title, sections: [] };
        chapMap.set(key, bucket);
        chapters.push(bucket);
      }
      bucket.sections.push(...(ch.sections || []).map((sec) => ({ ...sec, _batch: batchIndex })));
    }
  }
  return {
    mode: 'preview',
    files_processed: filesProcessed,
    total_sections: totalSections,
    total_nodes: totalNodes,
    ocr_files: ocrFiles,
    ocr_pages: ocrPages,
    chapters,
    warnings,
    failed,
  };
}

async function collectDroppedFiles(entry) {
  if (!entry) return [];
  if (entry.isFile) {
    return new Promise((resolve) => entry.file((f) => resolve([f]), () => resolve([])));
  }
  if (entry.isDirectory) {
    const reader = entry.createReader();
    const entries = [];
    const readMore = () => new Promise((resolve) => {
      reader.readEntries((batch) => {
        if (!batch.length) resolve(entries);
        else {
          entries.push(...batch);
          resolve(readMore());
        }
      }, () => resolve(entries));
    });
    const dirEntries = await readMore();
    const nested = await Promise.all(dirEntries.map((ent) => collectDroppedFiles(ent)));
    return nested.flat();
  }
  return [];
}

function buildUploadBatches(files) {
  const batches = [];
  let cur = [];
  let curBytes = 0;
  const flush = () => {
    if (cur.length) batches.push(cur);
    cur = [];
    curBytes = 0;
  };
  for (const f of files) {
    const lower = (f.name || '').toLowerCase();
    if (lower.endsWith('.zip')) {
      flush();
      batches.push([f]);
    } else if (lower.endsWith('.pdf')) {
      if (cur.length >= MAX_BATCH_FILES || curBytes + (f.size || 0) > MAX_BATCH_BYTES) flush();
      cur.push(f);
      curBytes += f.size || 0;
    }
  }
  flush();
  return batches;
}


const STUDIO_TABS = ['upload', 'urls', 'sync'];
export default function CodificationImportStudio({ me, chapters, onRefresh }) {
  const showToast = useToast();
  const [studioTab, setStudioTab] = useUrlTab('codification-admin/import', STUDIO_TABS, 'upload', '', { guard: false });
  const [importFiles, setImportFiles] = useState([]);
  const [isDragging, setIsDragging] = useState(false);
  const [importTargetChapId, setImportTargetChapId] = useState('');
  const [importOverwrite, setImportOverwrite] = useState(true);
  const [importSplitChildren, setImportSplitChildren] = useState(true);
  const [importEnableOcr, setImportEnableOcr] = useState(true);
  const [importPublishImmediately, setImportPublishImmediately] = useState(true);
  const [importPreview, setImportPreview] = useState(null);
  // The uploads behind the preview, one entry per batch; null when the preview came from URLs
  const [previewBatches, setPreviewBatches] = useState(null);
  const [overrideReason, setOverrideReason] = useState('');
  const [importBusy, setImportBusy] = useState(false);
  const [progressInfo, setProgressInfo] = useState(null); // { label, done, total }
  const [importSummary, setImportSummary] = useState(null);

  // URL crawler tab state
  const [crawlPageUrl, setCrawlPageUrl] = useState('');
  const [crawlUrlsText, setCrawlUrlsText] = useState('');
  const [discoveredUrls, setDiscoveredUrls] = useState([]);
  const [selectedUrls, setSelectedUrls] = useState(() => new Set());
  const [urlFilter, setUrlFilter] = useState('');
  const [discoverPageTitle, setDiscoverPageTitle] = useState('');
  const [discoverWarnings, setDiscoverWarnings] = useState([]);

  // Linked-PDF sync state
  const [bulkOnlyEmpty, setBulkOnlyEmpty] = useState(true);
  const [bulkReformat, setBulkReformat] = useState(true);
  const [bulkResult, setBulkResult] = useState(null);


  const queueFiles = useCallback((rawList) => {
    const valid = Array.from(rawList || []).filter((f) => {
      const lower = (f.name || '').toLowerCase();
      return (lower.endsWith('.pdf') || lower.endsWith('.zip')) && !f.name.startsWith('._');
    });
    if (!valid.length) {
      showToast('No .pdf or .zip files found in selection', 'error');
      return;
    }
    setImportFiles(valid);
    setImportPreview(null);
    setImportSummary(null);
  }, [showToast]);

  const updatePreviewNodeField = (path, field, val) => {
    setImportPreview((prev) => {
      if (!prev) return prev;
      const next = structuredClone(prev);
      let ref = next.chapters[path[0]].sections[path[1]];
      for (let i = 2; i < path.length; i += 1) ref = ref.children[path[i]];
      ref[field] = val;
      return next;
    });
  };

  const flattenPreviewNode = (path) => {
    setImportPreview((prev) => {
      if (!prev) return prev;
      const next = structuredClone(prev);
      let ref = next.chapters[path[0]].sections[path[1]];
      for (let i = 2; i < path.length; i += 1) ref = ref.children[path[i]];
      ref.body = flattenedText(ref);
      ref.body_preview = ref.body.slice(0, 360);
      ref.node_type = 'section';
      ref.children = [];
      return next;
    });
  };

  // Clear the input so choosing the same files again still counts as a change
  const queueFromInput = (e) => {
    const picked = Array.from(e.target.files || []);
    e.target.value = '';
    if (picked.length) queueFiles(picked);
  };

  const removePreviewChild = (path) => {
    if (path.length < 3) return;
    setImportPreview((prev) => {
      if (!prev) return prev;
      const next = structuredClone(prev);
      let parent = next.chapters[path[0]].sections[path[1]];
      for (let i = 2; i < path.length - 1; i += 1) parent = parent.children[path[i]];
      parent.children.splice(path[path.length - 1], 1);
      return next;
    });
  };

  const uploadForm = (files, commit) => {
    const fd = new FormData();
    for (const f of files) fd.append('files', f);
    fd.append('commit', String(commit));
    fd.append('overwrite_existing', String(importOverwrite));
    fd.append('split_children', String(importSplitChildren));
    fd.append('enable_ocr', String(importEnableOcr));
    fd.append('publish_immediately', String(importPublishImmediately));
    if (importTargetChapId) fd.append('target_chapter_id', importTargetChapId);
    if (overrideReason.trim()) fd.append('override_reason', overrideReason.trim());
    return fd;
  };

  const runBatchedPdfImport = async (commit) => {
    if (!importFiles.length) return;
    const batches = buildUploadBatches(importFiles);
    setImportBusy(true);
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
      showToast(err.message || 'Bulk PDF import failed', 'error');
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

  const commitEditedPreview = async () => {
    if (!importPreview?.chapters?.length) return;
    setImportBusy(true);
    setImportSummary(null);
    const summary = emptySummary();
    let remaining = importPreview.chapters;
    let committed = false;
    try {
      if (previewBatches) {
        // Send each batch's files with its part of the reviewed tree, so every PDF stays with its sections
        for (const [i, files] of previewBatches.entries()) {
          const part = chaptersFromBatch(importPreview.chapters, i);
          if (!part.length) continue;
          setProgressInfo({ label: `Saving batch ${i + 1}/${previewBatches.length}…`, done: i, total: previewBatches.length });
          const fd = uploadForm(files, true);
          fd.append('override_tree', new Blob([JSON.stringify(part)], { type: 'application/json' }), 'tree.json');
          addToSummary(summary, await api('/api/codification/import-pdfs', { method: 'POST', body: fd }));
          committed = true;
          remaining = remaining
            .map((ch) => ({ ...ch, sections: ch.sections.filter((s) => s._batch !== i) }))
            .filter((ch) => ch.sections.length > 0);
        }
        setImportFiles([]);
      } else {
        addToSummary(summary, await api('/api/codification/import-tree', {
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
      showToast(err.message || 'Failed to commit preview tree', 'error');
    } finally {
      if (committed) {
        summary.ocr_files = importPreview.ocr_files || 0;
        setImportPreview(remaining.length ? { ...importPreview, chapters: remaining } : null);
        setImportSummary(summary);
        await onRefresh();
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const runDiscoverUrls = async (mode) => {
    setImportBusy(true);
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
      showToast(err.message || 'URL scan failed', 'error');
    } finally {
      setImportBusy(false);
    }
  };

  const runBatchedUrlImport = async (commit) => {
    const items = discoveredUrls.filter((it) => selectedUrls.has(it.url));
    if (!items.length) return;
    setImportBusy(true);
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
      showToast(err.message || 'URL import failed', 'error');
    } finally {
      if (committed) {
        setImportSummary(summary);
        await onRefresh();
      }
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const runBulkLinkedImport = async (onlyChapter = null) => {
    const targets = onlyChapter ? [onlyChapter] : chapters;
    if (!targets.length) return;
    setImportBusy(true);
    setBulkResult(null);
    const agg = emptySyncResult();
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
        }, agg, showProgress);
      }
      const failNote = agg.failed.length ? `, ${agg.failed.length} failed` : '';
      showToast(`Imported ${agg.imported}, created ${agg.children_created} sub-sections (OCR on ${agg.ocr_used_count} files)${failNote}`, agg.failed.length ? 'error' : 'ok');
    } catch (err) {
      showToast(err.message || 'Linked PDF sync failed', 'error');
    } finally {
      setBulkResult(agg);
      await onRefresh();
      setProgressInfo(null);
      setImportBusy(false);
    }
  };

  const totalSelectedMb = (importFiles.reduce((sum, f) => sum + (f.size || 0), 0) / (1024 * 1024)).toFixed(1);
  const filteredUrls = discoveredUrls.filter((it) => {
    const term = urlFilter.trim().toLowerCase();
    if (!term) return true;
    return `${it.section_number} ${it.title} ${it.link_text} ${it.filename} ${it.url}`.toLowerCase().includes(term);
  });

  return (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Bulk Import &amp; Codify Studio</h2>

        <div className="code-import-tabs" role="tablist" aria-label="Bulk import methods" onKeyDown={handleTabListKeyDown}>
          <button
            type="button"
            role="tab"
            aria-selected={studioTab === 'upload'}
            tabIndex={studioTab === 'upload' ? 0 : -1}
            className={`btn sm${studioTab === 'upload' ? ' primary' : ''}`}
            onClick={() => setStudioTab('upload')}
          >
            Upload PDFs / Folder / .zip
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={studioTab === 'urls'}
            tabIndex={studioTab === 'urls' ? 0 : -1}
            className={`btn sm${studioTab === 'urls' ? ' primary' : ''}`}
            onClick={() => setStudioTab('urls')}
          >
            Crawl Website / Bulk URLs
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={studioTab === 'sync'}
            tabIndex={studioTab === 'sync' ? 0 : -1}
            className={`btn sm${studioTab === 'sync' ? ' primary' : ''}`}
            onClick={() => setStudioTab('sync')}
          >
            Sync Existing Linked PDFs
          </button>
        </div>

        {/* Shared Parsing & Publishing Options */}
        <div className="row" style={{ alignItems: 'flex-end', marginBottom: '.65rem' }}>
          {studioTab !== 'sync' && (
            <div className="field" style={{ flex: 1, minWidth: '210px' }}>
              <label htmlFor="codification-import-target">Target Chapter</label>
              <select id="codification-import-target" value={importTargetChapId} onChange={(e) => setImportTargetChapId(e.target.value)}>
                <option value="">Auto-detect chapters from PDFs / filenames</option>
                {chapters.map(c => (
                  <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
                ))}
              </select>
            </div>
          )}
          <div style={{ display: 'flex', gap: '.95rem', flexWrap: 'wrap', alignItems: 'center', fontSize: '.85rem', paddingBottom: '.3rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
              <input type="checkbox" style={{ width: 'auto' }} checked={importSplitChildren} onChange={(e) => setImportSplitChildren(e.target.checked)} />
              <span>Auto-split sub-sections (101 → 101.010…)</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
              <input type="checkbox" style={{ width: 'auto' }} checked={importEnableOcr} onChange={(e) => setImportEnableOcr(e.target.checked)} />
              <span>OCR fallback (scanned/corrupt fonts)</span>
            </label>
            {studioTab !== 'sync' && (
              <>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                  <input type="checkbox" style={{ width: 'auto' }} checked={importOverwrite} onChange={(e) => setImportOverwrite(e.target.checked)} />
                  <span>Overwrite existing</span>
                </label>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                  <input type="checkbox" style={{ width: 'auto' }} checked={importPublishImmediately} onChange={(e) => setImportPublishImmediately(e.target.checked)} />
                  <span>Publish immediately</span>
                </label>
              </>
            )}
          </div>
        </div>
        {studioTab !== 'sync' && !importPublishImmediately && (
          <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.85rem' }}>
            New sections are saved as drafts. Sections that are already public are left unchanged and listed in the result.
          </p>
        )}

        {studioTab === 'upload' && me?.role === 'admin' && (
          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="codification-override-reason">Reason for attaching PDFs that fail the accessibility policy (optional, kept in the audit log)</label>
            <input
              id="codification-override-reason"
              maxLength={500}
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Leave blank to import the text without attaching those PDFs"
            />
          </div>
        )}

        {/* TAB 1: DRAG-AND-DROP FOLDER / ZIP / PDFs */}
        {studioTab === 'upload' && (
          <div>
            <div
              className={`code-dropzone${isDragging ? ' dragging' : ''}`}
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={async (e) => {
                e.preventDefault();
                setIsDragging(false);
                const items = Array.from(e.dataTransfer?.items || []);
                if (items.some((it) => typeof it.webkitGetAsEntry === 'function')) {
                  const nested = await Promise.all(items.map((it) => collectDroppedFiles(it.webkitGetAsEntry())));
                  queueFiles(nested.flat());
                } else {
                  queueFiles(e.dataTransfer?.files || []);
                }
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: '.25rem' }}>
                Drag &amp; drop a folder of PDFs, a <code>.zip</code> archive, or an entire Code Book PDF here
              </div>
              <div className="muted" style={{ fontSize: '.84rem', marginBottom: '.65rem' }}>
                Processes in streamed batches with live progress — ideal for migrating an entire municipality at once.
              </div>
              <input
                id="codification-bulk-files"
                type="file"
                multiple
                accept=".pdf,.zip,application/pdf,application/zip"
                hidden
                onChange={queueFromInput}
              />
              <input
                id="codification-bulk-folder"
                type="file"
                multiple
                webkitdirectory=""
                directory=""
                hidden
                onChange={queueFromInput}
              />
              <div className="actions" style={{ justifyContent: 'center' }}>
                <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => document.getElementById('codification-bulk-files')?.click()}>
                  Select PDF / .zip Files
                </BusyButton>
                <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => document.getElementById('codification-bulk-folder')?.click()}>
                  Select Folder
                </BusyButton>
              </div>
            </div>

            {importFiles.length > 0 && (
              <div className="between" style={{ marginBottom: '.75rem', padding: '.5rem .75rem', background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6 }}>
                <span style={{ fontSize: '.88rem' }}>
                  Ready: <strong>{importFiles.length}</strong> file(s) ({totalSelectedMb} MB)
                  {importFiles.slice(0, 3).map((f) => ` · ${f.name}`).join('')}
                  {importFiles.length > 3 ? ` + ${importFiles.length - 3} more` : ''}
                </span>
                <div className="actions">
                  <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => { setImportFiles([]); setImportPreview(null); }}>
                    Clear
                  </BusyButton>
                  <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => runBatchedPdfImport(false)}>
                    Analyze &amp; Preview Tree
                  </BusyButton>
                  <BusyButton type="button" className="btn sm primary" busy={importBusy} onClick={() => runBatchedPdfImport(true)}>
                    Bulk Import &amp; Codify Now
                  </BusyButton>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: WEBSITE CRAWLER & BULK URL IMPORT */}
        {studioTab === 'urls' && (
          <div>
            <div className="row" style={{ alignItems: 'flex-end', marginBottom: '.65rem' }}>
              <div className="field" style={{ flex: 2, minWidth: '240px' }}>
                <label htmlFor="crawl-page-url">Existing City Code Webpage URL</label>
                <input
                  id="crawl-page-url"
                  type="url"
                  placeholder="https://www.cityofexample.gov/city-code/"
                  value={crawlPageUrl}
                  onChange={(e) => setCrawlPageUrl(e.target.value)}
                />
              </div>
              <BusyButton
                type="button"
                className="btn sm primary"
                busy={importBusy || !crawlPageUrl.trim()}
                onClick={() => runDiscoverUrls('page')}
              >
                Scan Webpage for PDFs
              </BusyButton>
            </div>

            <details style={{ marginBottom: '.75rem' }}>
              <summary style={{ cursor: 'pointer', fontSize: '.86rem', color: 'var(--cd-primary)', fontWeight: 600 }}>
                Or paste a list of direct PDF URLs (one per line)
              </summary>
              <div style={{ marginTop: '.45rem' }}>
                <textarea aria-label="Crawl Urls Text"
                  rows={4}
                  placeholder={'https://example.gov/code/Section-101.pdf\nhttps://example.gov/code/Section-102.pdf'}
                  value={crawlUrlsText}
                  onChange={(e) => setCrawlUrlsText(e.target.value)}
                />
                <div style={{ marginTop: '.35rem' }}>
                  <BusyButton
                    type="button"
                    className="btn sm"
                    busy={importBusy || !crawlUrlsText.trim()}
                    onClick={() => runDiscoverUrls('list')}
                  >
                    Load URL List
                  </BusyButton>
                </div>
              </div>
            </details>

            <ImportProblems warnings={discoverWarnings} />

            {discoveredUrls.length > 0 && (
              <div style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 8, padding: '.75rem', background: 'var(--cd-slate-50)', marginBottom: '.75rem' }}>
                <div className="between" style={{ marginBottom: '.5rem', gap: '.5rem', flexWrap: 'wrap' }}>
                  <div>
                    <strong>{discoveredUrls.length} PDF Link(s) Discovered</strong>
                    {discoverPageTitle && <span className="muted" style={{ fontSize: '.82rem', marginLeft: 8 }}>({discoverPageTitle})</span>}
                  </div>
                  <div className="actions">
                    <input
                      type="search"
                      aria-label="Filter discovered URLs"
                      placeholder="Filter PDFs…"
                      style={{ width: '160px', padding: '.25rem .45rem', fontSize: '.82rem' }}
                      value={urlFilter}
                      onChange={(e) => setUrlFilter(e.target.value)}
                    />
                    <button type="button" className="btn sm" onClick={() => setSelectedUrls(new Set(discoveredUrls.map((i) => i.url)))}>
                      Select All
                    </button>
                    <button type="button" className="btn sm" onClick={() => setSelectedUrls(new Set())}>
                      None
                    </button>
                    <BusyButton type="button" className="btn sm" busy={importBusy || !selectedUrls.size} onClick={() => runBatchedUrlImport(false)}>
                      Analyze Selected ({selectedUrls.size})
                    </BusyButton>
                    <BusyButton type="button" className="btn sm primary" busy={importBusy || !selectedUrls.size} onClick={() => runBatchedUrlImport(true)}>
                      Import &amp; Codify Selected ({selectedUrls.size})
                    </BusyButton>
                  </div>
                </div>
                <div role="region" tabIndex={0} aria-label="City Code import preview" style={{ maxHeight: 260, overflowY: 'auto', overflowX: 'auto', background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6 }}>
                  <table aria-label="City Code import preview">
                    <thead>
                      <tr><th scope="col" style={{ width: 32 }}><span className="sr-only">Select</span></th><th scope="col">Ch.</th><th scope="col">Sec.</th><th scope="col">Title / Link Label</th><th scope="col">Filename</th></tr>
                    </thead>
                    <tbody>
                      {filteredUrls.map((it) => (
                        <tr key={it.url}>
                          <td>
                            <input aria-label="Select city code import option"
                              type="checkbox"
                              style={{ width: 'auto' }}
                              checked={selectedUrls.has(it.url)}
                              onChange={() => {
                                setSelectedUrls((prev) => {
                                  const next = new Set(prev);
                                  if (next.has(it.url)) next.delete(it.url);
                                  else next.add(it.url);
                                  return next;
                                });
                              }}
                            />
                          </td>
                          <td><span className="badge active">{it.chapter_prefix}</span></td>
                          <td><strong>{it.section_number || '—'}</strong></td>
                          <td>{it.title || it.link_text || '—'}</td>
                          <td className="muted" style={{ fontSize: '.78rem' }}>{it.filename}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 3: SYNC EXISTING LINKED PDFS */}
        {studioTab === 'sync' && (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.6rem', padding: '.4rem 0' }}>
            <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', alignItems: 'center', fontSize: '.86rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input type="checkbox" style={{ width: 'auto' }} checked={bulkOnlyEmpty} onChange={(e) => setBulkOnlyEmpty(e.target.checked)} />
                <span>Only import sections missing body text</span>
              </label>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                <input type="checkbox" style={{ width: 'auto' }} checked={bulkReformat} onChange={(e) => setBulkReformat(e.target.checked)} />
                <span>Split &amp; reformat existing sections</span>
              </label>
            </div>
            <BusyButton type="button" className="btn sm primary" busy={importBusy || !chapters.length} onClick={() => runBulkLinkedImport(null)}>
              Auto-Import All Linked PDFs &amp; Split Sections
            </BusyButton>
          </div>
        )}

        {/* PROGRESS BAR */}
        {progressInfo && (
          <div className="code-progress-wrap" role="status">
            <div className="between" style={{ fontSize: '.84rem' }}>
              <strong>{progressInfo.label}</strong>
              <span className="muted">{progressInfo.done} / {progressInfo.total}</span>
            </div>
            <div className="code-progress-bar">
              <div
                className="code-progress-fill"
                style={{ width: `${Math.max(6, Math.round((progressInfo.done / Math.max(1, progressInfo.total)) * 100))}%` }}
              />
            </div>
          </div>
        )}

        {/* INTERACTIVE EDITABLE PREVIEW PANEL */}
        {importPreview && (
          <div style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 8, padding: '.85rem', background: 'var(--cd-slate-50)', marginTop: '.75rem' }}>
            <div className="between" style={{ marginBottom: '.5rem', flexWrap: 'wrap', gap: '.5rem' }}>
              <strong>
                Interactive Tree Preview: {importPreview.files_processed} PDF(s), {importPreview.total_nodes || importPreview.total_sections} node(s)
                {importPreview.ocr_files ? ` · OCR used on ${importPreview.ocr_files} PDF(s) (${importPreview.ocr_pages} pages)` : ''}
              </strong>
              <div className="actions">
                <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => setImportPreview(null)}>Dismiss</BusyButton>
                <BusyButton type="button" className="btn sm primary" busy={importBusy} onClick={commitEditedPreview}>
                  {importBusy ? 'Saving…' : 'Commit Preview Into City Code'}
                </BusyButton>
              </div>
            </div>
            <ImportProblems failed={importPreview.failed} warnings={importPreview.warnings} />
            <div style={{ display: 'grid', gap: '.65rem', maxHeight: 400, overflowY: 'auto' }}>
              {importPreview.chapters.map((ch, cIdx) => (
                <div key={cIdx} style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.65rem .8rem' }}>
                  <div style={{ fontWeight: 700, marginBottom: '.4rem' }}>
                    <span className="badge active" style={{ marginRight: 6 }}>{ch.code_prefix}</span>
                    {ch.title}
                  </div>
                  <div style={{ display: 'grid', gap: '.5rem' }}>
                    {ch.sections.map((sec, sIdx) => (
                      <PreviewTreeNode
                        key={sIdx}
                        node={sec}
                        path={[cIdx, sIdx]}
                        onUpdateNode={updatePreviewNodeField}
                        onFlattenChildren={flattenPreviewNode}
                        onRemoveChild={removePreviewChild}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SUMMARY BANNERS */}
        {importSummary && (
          <div className="ok-msg" role="status" style={{ marginTop: '.65rem' }}>
            Bulk import completed: <strong>{importSummary.files_processed}</strong> PDF(s) processed,{' '}
            <strong>{importSummary.chapters_created}</strong> chapter(s) created,{' '}
            <strong>{importSummary.sections_created + (importSummary.children_created || 0)}</strong> section/sub-section(s) created,{' '}
            <strong>{importSummary.sections_updated + (importSummary.children_updated || 0)}</strong> updated
            {importSummary.published_skipped ? `, ${importSummary.published_skipped} left unchanged (already public)` : ''}
            {importSummary.sections_skipped ? `, ${importSummary.sections_skipped} skipped (already in the code)` : ''}
            {importSummary.ocr_files ? ` (OCR on ${importSummary.ocr_files} files)` : ''}
            {importSummary.failed.length ? `, ${importSummary.failed.length} failed` : ''}.
          </div>
        )}
        {importSummary && <ImportProblems failed={importSummary.failed} warnings={importSummary.warnings} />}
        {bulkResult && (
          <div className="ok-msg" role="status" style={{ marginTop: '.65rem' }}>
            Linked PDF sync finished: <strong>{bulkResult.imported}</strong> imported,{' '}
            <strong>{bulkResult.children_created}</strong> child sub-sections created,{' '}
            <strong>{bulkResult.ocr_used_count}</strong> OCR-recovered,{' '}
            <strong>{bulkResult.reformatted}</strong> reformatted, <strong>{bulkResult.skipped}</strong> unchanged
            {bulkResult.failed.length ? `, ${bulkResult.failed.length} failed` : ''}.
          </div>
        )}
        {bulkResult && <ImportProblems failed={bulkResult.failed} warnings={bulkResult.warnings} />}
      </div>
  );
}
