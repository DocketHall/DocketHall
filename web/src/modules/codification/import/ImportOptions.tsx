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
import type { ChangeEvent } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { CodeChapter } from '../types.js';
import type { ImportSettings } from './importSettings.js';
import { isAdministrator } from '../../../core/roles.js';

/** The options shared by the import methods. */
interface ImportOptionsProps {
  me?: UserPayload | null;
  chapters: CodeChapter[];
  studioTab: string;
  settings: ImportSettings;
  onChange: (settings: ImportSettings) => void;
}

export default function ImportOptions({ me, chapters, studioTab, settings, onChange }: ImportOptionsProps) {
  const box = (name: 'split_children' | 'enable_ocr' | 'overwrite_existing' | 'publish_immediately') => ({
    type: 'checkbox',
    className: 'fit-width',
    checked: settings[name],
    onChange: (e: ChangeEvent<HTMLInputElement>) => onChange({ ...settings, [name]: e.target.checked }),
  });
  return (
    <>
    {/* Shared Parsing & Publishing Options */}
    <div className="row row-end">
      {studioTab !== 'sync' && (
        <div className="field field-lg">
          <label htmlFor="codification-import-target">Target Chapter</label>
          <select id="codification-import-target" value={settings.target_chapter_id} onChange={(e) => onChange({ ...settings, target_chapter_id: e.target.value })}>
            <option value="">Auto-detect chapters from PDFs / filenames</option>
            {chapters.map(c => (
              <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
            ))}
          </select>
        </div>
      )}
      <div className="cluster-tight small-text pad-below">
        <label className="icon-label">
          <input {...box('split_children')} />
          <span>Auto-split sub-sections (101 → 101.010…)</span>
        </label>
        <label className="icon-label">
          <input {...box('enable_ocr')} />
          <span>OCR fallback (scanned/corrupt fonts)</span>
        </label>
        {studioTab !== 'sync' && (
          <>
            <label className="icon-label">
              <input {...box('overwrite_existing')} />
              <span>Overwrite existing</span>
            </label>
            <label className="icon-label">
              <input {...box('publish_immediately')} />
              <span>Publish immediately</span>
            </label>
          </>
        )}
      </div>
    </div>
    {studioTab !== 'sync' && !settings.publish_immediately && (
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
          value={settings.failing_pdfs_reason}
          onChange={(e) => onChange({ ...settings, failing_pdfs_reason: e.target.value })}
          placeholder="Leave blank to import the text without attaching those PDFs"
        />
      </div>
    )}
    </>
  );
}
