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

import { api } from '../../core/api.js';
import type { Answers } from '../../core/http.js';
import type { SyncPage, SyncResult } from './types.js';
import type { LinkedPdfSyncOut } from '../../core/apiTypes/index.js';

const COUNTS = ['imported', 'children_created', 'children_updated', 'ocr_used_count', 'reformatted', 'skipped'] as const;

export function emptySyncResult(): SyncResult {
  // fromEntries cannot say which keys it made; COUNTS lists exactly these.
  const counts = Object.fromEntries(COUNTS.map((k) => [k, 0])) as Record<typeof COUNTS[number], number>;
  return { ...counts, failed: [], warnings: [] };
}

/**
 * Import every linked PDF in one chapter. The server handles a limited number per request,
 * so this follows `next_offset` to the end, adding each page's counts to `result`.
 */
export async function syncLinkedPdfs(
  options: Record<string, unknown>,
  result: SyncResult = emptySyncResult(),
  onProgress: (done: number, total: number) => void = () => {},
  answers: Answers = {},
) {
  let offset: number | null = 0;
  while (offset !== null) {
    // Annotated because `offset` comes from it and goes into the request.
    const res: SyncPage = await api<LinkedPdfSyncOut>('/api/codification/import-linked-pdfs', {
      method: 'POST',
      body: JSON.stringify({ ...options, offset }),
      answers,
    });
    for (const k of COUNTS) result[k] += res[k] || 0;
    result.failed.push(...(res.failed || []));
    result.warnings.push(...(res.warnings || []));
    const next = Number(res.next_offset);
    offset = Number.isFinite(next) && next > offset ? next : null;
    onProgress(offset ?? res.total ?? 0, res.total ?? 0);
  }
  return result;
}
