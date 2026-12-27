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
import type { UserPayload } from '../../../core/types.js';
import type { CodeChapter } from '../types.js';
import type { ImportSettings } from './useImportOptions.js';
import { isAdministrator } from '../../../core/roles.js';

/** The options shared by the import methods. */
interface ImportOptionsProps {
  me?: UserPayload | null;
  chapters: CodeChapter[];
  studioTab: string;
  options: ImportSettings;
}

export default function ImportOptions({ me, chapters, studioTab, options }: ImportOptionsProps) {
  const {
    importTargetChapId,
    setImportTargetChapId,
    importOverwrite,
    setImportOverwrite,
    importSplitChildren,
    setImportSplitChildren,
    importEnableOcr,
    setImportEnableOcr,
    importPublishImmediately,
    setImportPublishImmediately,
    failingPdfsReason,
    setFailingPdfsReason,
  } = options;
  return (
    <>
    {/* Shared Parsing & Publishing Options */}
    <div className="row row-end">
      {studioTab !== 'sync' && (
        <div className="field field-lg">
          <label htmlFor="codification-import-target">Target Chapter</label>
          <select id="codification-import-target" value={importTargetChapId} onChange={(e) => setImportTargetChapId(e.target.value)}>
            <option value="">Auto-detect chapters from PDFs / filenames</option>
            {chapters.map(c => (
              <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
            ))}
          </select>
        </div>
      )}
      <div className="cluster-tight small-text pad-below">
        <label className="icon-label">
          <input type="checkbox" className="fit-width" checked={importSplitChildren} onChange={(e) => setImportSplitChildren(e.target.checked)} />
          <span>Auto-split sub-sections (101 → 101.010…)</span>
        </label>
        <label className="icon-label">
          <input type="checkbox" className="fit-width" checked={importEnableOcr} onChange={(e) => setImportEnableOcr(e.target.checked)} />
          <span>OCR fallback (scanned/corrupt fonts)</span>
        </label>
        {studioTab !== 'sync' && (
          <>
            <label className="icon-label">
              <input type="checkbox" className="fit-width" checked={importOverwrite} onChange={(e) => setImportOverwrite(e.target.checked)} />
              <span>Overwrite existing</span>
            </label>
            <label className="icon-label">
              <input type="checkbox" className="fit-width" checked={importPublishImmediately} onChange={(e) => setImportPublishImmediately(e.target.checked)} />
              <span>Publish immediately</span>
            </label>
          </>
        )}
      </div>
    </div>
    {studioTab !== 'sync' && !importPublishImmediately && (
      <p className="muted small-text gap-below flush-top">
        New sections are saved as drafts. Sections that are already public are left unchanged and listed in the result.
      </p>
    )}

    {studioTab === 'upload' && isAdministrator(me) && (
      <div className="field gap-below">
        <label htmlFor="codification-failing-pdfs-reason">Reason for attaching PDFs that fail the accessibility policy (optional, at least 8 characters, kept in the audit log)</label>
        <input
          id="codification-failing-pdfs-reason"
          maxLength={500}
          value={failingPdfsReason}
          onChange={(e) => setFailingPdfsReason(e.target.value)}
          placeholder="Leave blank to import the text without attaching those PDFs"
        />
      </div>
    )}
    </>
  );
}
