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


// A batch is one request, and the web server refuses bodies over 100 MB
const MAX_BATCH_FILES = 3;
const MAX_BATCH_BYTES = 90 * 1024 * 1024;

const SUMMARY_COUNTS = [
  'files_processed', 'chapters_created', 'sections_created', 'sections_updated', 'sections_skipped', 'published_skipped',
  'children_created', 'children_updated', 'ocr_files',
];

/**
 * @typedef {object} ImportSummary
 * @property {number} files_processed
 * @property {number} chapters_created
 * @property {number} sections_created
 * @property {number} sections_updated
 * @property {number} sections_skipped
 * @property {number} published_skipped
 * @property {number} children_created
 * @property {number} children_updated
 * @property {number} ocr_files
 * @property {any[]} warnings
 * @property {any[]} failed
 */

/** @returns {ImportSummary} */
export function emptySummary() {
  const counts = /** @type {Omit<ImportSummary, 'warnings' | 'failed'>} */ (Object.fromEntries(SUMMARY_COUNTS.map((k) => [k, 0])));
  return { ...counts, warnings: [], failed: [] };
}

export function addToSummary(summary, res) {
  for (const k of SUMMARY_COUNTS) summary[k] += res[k] || 0;
  summary.warnings.push(...(res.warnings || []));
  summary.failed.push(...(res.failed || []));
}

export function summaryText(summary) {
  return `${summary.chapters_created} chapter(s), ${summary.sections_created + summary.children_created} created, `
    + `${summary.sections_updated + summary.children_updated} updated${summary.failed.length ? `, ${summary.failed.length} failed` : ''}`;
}

/** The part of an edited preview that came from one upload batch, without the batch markers. */
export function chaptersFromBatch(chapters, batchIndex) {
  return chapters
    .map((ch) => ({
      ...ch,
      sections: ch.sections.filter((s) => s._batch === batchIndex).map(({ _batch, ...sec }) => sec),
    }))
    .filter((ch) => ch.sections.length > 0);
}

/** A section's text followed by all of its sub-sections, at every level. */
export function flattenedText(node) {
  const parts = [node.body || ''];
  for (const c of node.children || []) {
    const text = flattenedText(c);
    parts.push(`${c.section_number}. ${c.title}${text ? `\n\n${text}` : ''}`);
  }
  return parts.filter(Boolean).join('\n\n');
}

export function mergePreviewTree(responses) {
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

export async function collectDroppedFiles(entry) {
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

export function buildUploadBatches(files) {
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
