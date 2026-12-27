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


import React from 'react';
import ImportProblems from '../ImportProblems.jsx';
import type { ImportSummary, SyncResult } from '../types.js';
import { counted } from '../../../core/words.js';

/** What the last import or linked PDF sync did. */
export default function ImportResults({ importSummary, bulkResult }: { importSummary: ImportSummary | null; bulkResult: SyncResult | null }) {
  return (
    <>
      {importSummary && (
        <div className="ok-msg gap-above" role="status">
          Bulk import completed: <strong>{counted(importSummary.files_processed, 'PDF')}</strong> processed,{' '}
          <strong>{counted(importSummary.chapters_created, 'chapter')}</strong> created,{' '}
          <strong>{counted(importSummary.sections_created + (importSummary.children_created || 0), 'section or sub-section', 'sections and sub-sections')}</strong> created,{' '}
          <strong>{importSummary.sections_updated + (importSummary.children_updated || 0)}</strong> updated
          {importSummary.published_skipped ? `, ${importSummary.published_skipped} left unchanged (already public)` : ''}
          {importSummary.sections_skipped ? `, ${importSummary.sections_skipped} skipped (already in the code)` : ''}
          {importSummary.ocr_files ? ` (OCR on ${counted(importSummary.ocr_files, 'file')})` : ''}
          {importSummary.failed.length ? `, ${importSummary.failed.length} failed` : ''}.
        </div>
      )}
      {importSummary && <ImportProblems failed={importSummary.failed} warnings={importSummary.warnings} />}
      {bulkResult && (
        <div className="ok-msg gap-above" role="status">
          Linked PDF sync finished: <strong>{bulkResult.imported}</strong> imported,{' '}
          <strong>{bulkResult.children_created}</strong> child sub-sections created,{' '}
          <strong>{bulkResult.ocr_used_count}</strong> OCR-recovered,{' '}
          <strong>{bulkResult.reformatted}</strong> reformatted, <strong>{bulkResult.skipped}</strong> unchanged
          {bulkResult.failed.length ? `, ${bulkResult.failed.length} failed` : ''}.
        </div>
      )}
      {bulkResult && <ImportProblems failed={bulkResult.failed} warnings={bulkResult.warnings} />}
    </>
  );
}
