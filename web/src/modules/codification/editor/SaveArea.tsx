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
import FormError from '../../../core/FormError.jsx';
import type { SaveStatus } from './useSaveStatus.js';
import type { SectionForm } from './useSectionFields.js';

/** The change summary, the published box, and what the last save or PDF read reported. */
interface SaveAreaProps {
  form: SectionForm;
  status: SaveStatus;
  onReload?: () => unknown;
  reloadSection: () => void;
}

export default function SaveArea({ form, status, onReload, reloadSection }: SaveAreaProps) {
  const { published, setPublished } = form;
  const { changeSummary, setChangeSummary, emailSubscribers, setEmailSubscribers, notices, saveWarnings, fieldError, saveErr } = status;
  return (
    <>
      <div className="row row-end">
        <div className="field field-main">
          <label htmlFor="sectioneditor-amendment-change-summary-for">Amendment / Change Summary (for revision log)</label>
          <input id="sectioneditor-amendment-change-summary-for" placeholder="e.g. Updated setback table per Ord. 2026-01" name="change_summary" value={changeSummary} onChange={(e) => setChangeSummary(e.target.value)} />
        </div>
        <label className="check-option">
          <input type="checkbox" className="fit-width" checked={published} onChange={(e) => setPublished(e.target.checked)} />
          <span>Published in Public City Code</span>
        </label>
        {published && (
          <label className="check-option">
            <input type="checkbox" className="fit-width" checked={emailSubscribers} onChange={(e) => setEmailSubscribers(e.target.checked)} />
            <span>Email City Code subscribers about this change</span>
          </label>
        )}
      </div>

      {notices.length > 0 && (
        <div role="status" className="box-pad box-warn gap-below">
          <strong>Check the text against the PDF:</strong>
          <ul className="sublist">
            {notices.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </div>
      )}
      {saveWarnings.length > 0 && (
        <div role="status" className="box-pad box-warn gap-below">
          <strong>Saved, but check these:</strong>
          <ul className="sublist">
            {saveWarnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        </div>
      )}
      <FormError error={fieldError} />
      {saveErr && (
        <div className="error-msg gap-below" role="alert">
          {saveErr.message}
          {saveErr.stale && onReload && (
            <div className="gap-above-sm">
              <button type="button" className="btn sm" onClick={reloadSection}>Reload Section</button>
            </div>
          )}
        </div>
      )}
    </>
  );
}
