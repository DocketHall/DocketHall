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

/** The change summary, the published box, and what the last save or PDF read reported. */
export default function SaveArea({ form, status, onReload, reloadSection }) {
  const { published, setPublished } = form;
  const { changeSummary, setChangeSummary, notices, saveWarnings, fieldError, saveErr } = status;
  return (
    <>
      <div className="row" style={{ marginBottom: '.85rem', alignItems: 'center' }}>
        <div className="field" style={{ flex: 2, minWidth: '220px' }}>
          <label htmlFor="sectioneditor-amendment-change-summary-for">Amendment / Change Summary (for revision log)</label>
          <input id="sectioneditor-amendment-change-summary-for" placeholder="e.g. Updated setback table per Ord. 2026-01" name="change_summary" value={changeSummary} onChange={(e) => setChangeSummary(e.target.value)} />
        </div>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={published} onChange={(e) => setPublished(e.target.checked)} />
          <span>Published in Public City Code</span>
        </label>
      </div>

      {notices.length > 0 && (
        <div role="status" className="code-lib-notice" style={{ marginBottom: '.75rem' }}>
          <strong>Check the text against the PDF:</strong>
          <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
            {notices.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </div>
      )}
      {saveWarnings.length > 0 && (
        <div role="status" className="code-lib-notice" style={{ marginBottom: '.75rem' }}>
          <strong>Saved, but check these:</strong>
          <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
            {saveWarnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        </div>
      )}
      <FormError error={fieldError} />
      {saveErr && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          {saveErr.message}
          {saveErr.stale && onReload && (
            <div style={{ marginTop: '.4rem' }}>
              <button type="button" className="btn sm" onClick={reloadSection}>Reload Section</button>
            </div>
          )}
        </div>
      )}
    </>
  );
}
