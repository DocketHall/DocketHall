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

/** The options shared by the import methods. */
export default function ImportOptions({ me, chapters, studioTab, options }) {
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
    overrideReason,
    setOverrideReason,
  } = options;
  return (
    <>
    {/* Shared Parsing & Publishing Options */}
    <div className="row u-items-flex-end u-mb-75">
      {studioTab !== 'sync' && (
        <div className="field u-grow u-minw-210px">
          <label htmlFor="codification-import-target">Target Chapter</label>
          <select id="codification-import-target" value={importTargetChapId} onChange={(e) => setImportTargetChapId(e.target.value)}>
            <option value="">Auto-detect chapters from PDFs / filenames</option>
            {chapters.map(c => (
              <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
            ))}
          </select>
        </div>
      )}
      <div className="u-display-flex u-gap-100 u-wrap-wrap u-items-center u-fs-85 u-pb-25">
        <label className="u-display-inline-flex u-items-center u-gap-25">
          <input type="checkbox" className="u-w-auto" checked={importSplitChildren} onChange={(e) => setImportSplitChildren(e.target.checked)} />
          <span>Auto-split sub-sections (101 → 101.010…)</span>
        </label>
        <label className="u-display-inline-flex u-items-center u-gap-25">
          <input type="checkbox" className="u-w-auto" checked={importEnableOcr} onChange={(e) => setImportEnableOcr(e.target.checked)} />
          <span>OCR fallback (scanned/corrupt fonts)</span>
        </label>
        {studioTab !== 'sync' && (
          <>
            <label className="u-display-inline-flex u-items-center u-gap-25">
              <input type="checkbox" className="u-w-auto" checked={importOverwrite} onChange={(e) => setImportOverwrite(e.target.checked)} />
              <span>Overwrite existing</span>
            </label>
            <label className="u-display-inline-flex u-items-center u-gap-25">
              <input type="checkbox" className="u-w-auto" checked={importPublishImmediately} onChange={(e) => setImportPublishImmediately(e.target.checked)} />
              <span>Publish immediately</span>
            </label>
          </>
        )}
      </div>
    </div>
    {studioTab !== 'sync' && !importPublishImmediately && (
      <p className="muted u-m-0-0-p75rem u-fs-85">
        New sections are saved as drafts. Sections that are already public are left unchanged and listed in the result.
      </p>
    )}

    {studioTab === 'upload' && me?.role === 'admin' && (
      <div className="field u-mb-75">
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
    </>
  );
}
