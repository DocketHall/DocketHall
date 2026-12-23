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
import BusyButton from '../BusyButton.jsx';
import { savedPreview } from './previewContent.js';

const COMPANION_BADGES = { approved: 'active', stale: 'disabled' };

function Heading({ htmlPreview, companion, previewTarget }) {
  return (
    <div>
      <h2 id="pdf-html-preview-title" style={{ margin: 0 }}>{htmlPreview.title}</h2>
      <div className="muted" style={{ fontSize: '.8rem', display: 'flex', gap: '.45rem', alignItems: 'center', flexWrap: 'wrap' }}>
        <span>{htmlPreview.page_count} page(s){htmlPreview.used_ocr ? ' · OCR text extracted' : ''}</span>
        {companion && (
          <span className={`badge ${COMPANION_BADGES[companion.status] || 'draft'}`}>
            Companion: {companion.status}
          </span>
        )}
        {previewTarget && companion?.status === 'approved' && (
          <a
            href={`/api/pdf/public/companions/${previewTarget.source_type}/${previewTarget.source_id}`}
            target="_blank"
            rel="noreferrer"
          >
            Public link (opens in new tab)
          </a>
        )}
      </div>
    </div>
  );
}

/** What can be done with a stored file's preview: edit, convert again or save it. */
function StoredActions({ htmlPreview, setHtmlPreview, companion, companionBusy, previewTarget, convertStoredPdf, saveCompanionDraft }) {
  return (
    <>
      {htmlPreview.saved && (
        <button
          type="button"
          className="btn sm"
          onClick={() => setHtmlPreview({
            ...htmlPreview, saved: false, editing: true,
            language: companion?.language, source_sha256: companion?.source_sha256, gaps: companion?.gaps,
          })}
        >
          Edit
        </button>
      )}
      {htmlPreview.saved && (
        <BusyButton className="btn sm" busy={companionBusy} onClick={() => convertStoredPdf(previewTarget)}>
          {companionBusy ? 'Working…' : 'Convert the PDF Again'}
        </BusyButton>
      )}
      {!htmlPreview.saved && (
        <>
          {companion && (
            <BusyButton className="btn sm" busy={companionBusy} onClick={() => setHtmlPreview(savedPreview(companion))}>
              Back to Saved Version
            </BusyButton>
          )}
          <BusyButton className="btn sm primary" busy={companionBusy} onClick={saveCompanionDraft}>
            {companion ? 'Replace Saved Version' : 'Save Companion Draft'}
          </BusyButton>
        </>
      )}
    </>
  );
}

export default function PreviewHeader(props) {
  const { uploadBlobUrl, previewTarget, splitView, setSplitView, sourceUrl, showSource, setHtmlPreview } = props;
  return (
    <div className="between" style={{ marginBottom: '.65rem', gap: '.5rem', flexWrap: 'wrap' }}>
      <Heading {...props} />
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
        {uploadBlobUrl && !previewTarget && (
          <button type="button" className="btn sm" onClick={() => setSplitView((v) => !v)}>
            {splitView ? 'Single View' : 'Side-by-Side PDF'}
          </button>
        )}
        {previewTarget && !sourceUrl && (
          <button type="button" className="btn sm" onClick={() => showSource(previewTarget)}>Show the PDF Beside It</button>
        )}
        {previewTarget && <StoredActions {...props} />}
          <button type="button" className="btn sm" onClick={() => setHtmlPreview(null)}>Close</button>
        </div>
      </div>
  );
}
