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


import { flattenTreeSections } from '../codeHelpers.jsx';
import type { BulkAction, CodeChapter } from '../types.js';

// The server's own limit is higher for most actions; reading PDFs is slow, so those go a few at a time
// The server's own limit is higher for most actions; reading PDFs is slow, so those go a few at a time
const BULK_BATCH = 500;
const REEXTRACT_BATCH = 10;

/** The section ids to send for a bulk action, in batches the server accepts. */
export function bulkBatches(action: BulkAction, selected: Set<number>, chapters: CodeChapter[]) {
  const all = chapters.flatMap((ch) => flattenTreeSections(ch.sections || [], ch));
  const covered = (s: (typeof all)[number]) => (s.ancestors || []).some((a) => selected.has(a.id));
  const reextract = action === 'reextract';
  // Every action includes the sub-sections of a selected section, so those need no id of their own.
  // Re-extracting is the exception: list each section that has a PDF, to keep requests short.
  const ids = all
    .filter((s) => (reextract
      ? (selected.has(s.id) || covered(s)) && (s.has_uploaded_pdf || s.source_pdf_url)
      : selected.has(s.id) && !covered(s)))
    .map((s) => s.id);
  const size = reextract ? REEXTRACT_BATCH : BULK_BATCH;
  const batches = [];
  for (let i = 0; i < ids.length; i += size) batches.push(ids.slice(i, i + size));
  return batches;
}

export function collectChapterSectionIds(chapter: CodeChapter | null | undefined) {
  // Only the ids are kept, so a missing chapter needs none of its fields.
  return flattenTreeSections(chapter?.sections || [], chapter || ({} as CodeChapter), []).map((s) => s.id);
}
