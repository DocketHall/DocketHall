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
import type { ImportFailure, ImportPreview, ImportSummary, PreviewChapter, PreviewNode } from '../types.js';
import { counted } from '../../../core/words.js';
import type { CodePdfImportOut } from '../../../core/apiTypes/index.js';

// A batch is one request, and the web server refuses bodies over 100 MB
const MAX_BATCH_FILES = 3;
const MAX_BATCH_BYTES = 90 * 1024 * 1024;

const SUMMARY_COUNTS = [
  'files_processed', 'chapters_created', 'sections_created', 'sections_updated', 'sections_skipped', 'published_skipped',
  'children_created', 'children_updated', 'ocr_files',
] as const;

export function emptySummary(): ImportSummary {
  // fromEntries cannot say which keys it made; SUMMARY_COUNTS lists exactly these.
  const counts = Object.fromEntries(SUMMARY_COUNTS.map((k) => [k, 0])) as Record<typeof SUMMARY_COUNTS[number], number>;
  return { ...counts, warnings: [], failed: [] };
}

export function addToSummary(summary: ImportSummary, res: Partial<ImportSummary>) {
  for (const k of SUMMARY_COUNTS) summary[k] += res[k] || 0;
  summary.warnings.push(...(res.warnings || []));
  summary.failed.push(...(res.failed || []));
}

export function summaryText(summary: ImportSummary) {
  return `${counted(summary.chapters_created, 'chapter')} and ${counted(summary.sections_created + summary.children_created, 'section')} created, `
    + `${summary.sections_updated + summary.children_updated} updated${summary.failed.length ? `, ${summary.failed.length} failed` : ''}`;
}

/** The part of an edited preview that came from one upload batch, without the batch markers. */
export function chaptersFromBatch(chapters: PreviewChapter[], batchIndex: number) {
  return chapters
    .map((ch) => ({
      ...ch,
      sections: ch.sections.filter((s) => s._batch === batchIndex).map(({ _batch, ...sec }) => sec),
    }))
    .filter((ch) => ch.sections.length > 0);
}

/** Save a reviewed tree, sending each batch's files with its part, so every PDF stays with its sections. */
interface SaveByBatchOptions {
  batches: File[][];
  chapters: PreviewChapter[];
  uploadForm: (files: File[], commit: boolean) => FormData;
  onStart: (batch: number) => void;
  onSaved: (batch: number, res: Partial<ImportSummary>) => void;
}

export async function saveByBatch({ batches, chapters, uploadForm, onStart, onSaved }: SaveByBatchOptions) {
  const answers = {};
  for (const [i, files] of batches.entries()) {
    const part = chaptersFromBatch(chapters, i);
    if (!part.length) continue;
    onStart(i);
    const fd = uploadForm(files, true);
    fd.append('override_tree', new Blob([JSON.stringify(part)], { type: 'application/json' }), 'tree.json');
    onSaved(i, await api<CodePdfImportOut>('/api/codification/import-pdfs', { method: 'POST', body: fd, answers }));
  }
}

/**
 * The section numbers used more than once in a chapter, where one section would replace the other.
 * @param oneChapter true when everything goes into one chosen chapter
 */
export function sectionClashes(chapters: PreviewChapter[], oneChapter: boolean) {
  const found = new Map<string, { number: string; files: string[]; paths: string[] }>();
  const visit = (nodes: PreviewNode[], chapter: string, path: number[], parentNumber: string, parentFile: string): void => nodes.forEach((node, i) => {
    let number = String(node.section_number || '').trim();
    if (!number) return;
    // The server saves a part with the number of its own section as "…-sub"
    if (number.toLowerCase() === parentNumber.toLowerCase()) number = `${number}-sub`;
    const key = JSON.stringify([chapter, number.toLowerCase()]);
    const file = node.source_filename || parentFile;
    const entry = found.get(key) || { number, files: [], paths: [] };
    if (file && !entry.files.includes(file)) entry.files.push(file);
    entry.paths.push([...path, i].join('.'));
    found.set(key, entry);
    visit(node.children || [], chapter, [...path, i], number, file);
  });
  chapters.forEach((ch, i) => {
    visit(ch.sections || [], oneChapter ? '' : String(ch.code_prefix || 'General').trim().toLowerCase(), [i], '', '');
  });
  return [...found.values()].filter((entry) => entry.paths.length > 1);
}

/** A section's text followed by all of its sub-sections, at every level. */
export function flattenedText(node: PreviewNode): string {
  const parts = [node.body || ''];
  for (const c of node.children || []) {
    const text = flattenedText(c);
    parts.push(`${c.section_number}. ${c.title}${text ? `\n\n${text}` : ''}`);
  }
  return parts.filter(Boolean).join('\n\n');
}

export function mergePreviewTree(responses: Partial<ImportPreview>[]): ImportPreview {
  const chapters: PreviewChapter[] = [];
  const chapMap = new Map<string, PreviewChapter>();
  const warnings: string[] = [];
  const failed: ImportFailure[] = [];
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

export async function collectDroppedFiles(entry: FileSystemEntry | null): Promise<File[]> {
  if (!entry) return [];
  if (entry.isFile) {
    // isFile and isDirectory say which kind of entry this is; the DOM types cannot narrow on them.
    return new Promise((resolve) => (entry as FileSystemFileEntry).file((f) => resolve([f]), () => resolve([])));
  }
  if (entry.isDirectory) {
    const reader = (entry as FileSystemDirectoryEntry).createReader();
    const entries: FileSystemEntry[] = [];
    const readMore = (): Promise<FileSystemEntry[]> => new Promise((resolve) => {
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

const canImport = (file: File) => /\.(pdf|zip)$/i.test(file.name || '');

/** The files that can be imported and the names of the others. Hidden system files count as neither. */
export function sortChosenFiles(files: File[]) {
  const chosen = files.filter((f) => !(f.name || '').startsWith('.'));
  return { valid: chosen.filter(canImport), skipped: chosen.filter((f) => !canImport(f)).map((f) => f.name) };
}

export function buildUploadBatches(files: File[]) {
  const batches: File[][] = [];
  let cur: File[] = [];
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
