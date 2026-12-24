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
import { formatSize, formatDateOnly } from '../../../core/api.js';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';

/** @type {import('react').CSSProperties} */
const FILE_LINK_STYLE = { display: 'inline-block', padding: '2px 0', fontSize: '.88rem', overflowWrap: 'anywhere', wordBreak: 'break-word' };

export default function RecordCard({ r, updatingIds }) {
  return (
    <article
      className="u-border-1px-solid-border u-radius-12px u-p-1rem-1p1rem u-bg-white u-display-flex u-dir-column u-justify-space-between u-gap-65 u-minw-0"
    >
      <div>
        <div className="u-display-flex u-wrap-wrap u-gap-35 u-items-center u-mb-40">
          <span className="badge info">{r.category}</span>
          {r.doc_number && <span className="muted u-fs-82 u-fw-600">{r.doc_number}</span>}
          {r.effective_date && <span className="muted u-fs-80">· {formatDateOnly(r.effective_date)}</span>}
        </div>
        <h2 className="u-m-0-0-p3rem u-fs-102 u-overflow-wrap-anywhere">{r.title}</h2>
        {r.counterparty && (
          <p className="muted u-m-0-0-p3rem u-fs-85">
            <strong>Counterparty:</strong> {r.counterparty}
          </p>
        )}
        {r.notes && (
          <p className="muted u-m-0 u-fs-84 u-leading-1p45">
            {r.notes}
          </p>
        )}
      </div>
      {(r.files || []).length > 0 && (
        <div className="u-display-flex u-dir-column u-gap-35 u-pt-55 u-border-top-1px-solid-slate-100">
          {r.files.map((f) => (
            <div key={f.id} className="u-display-flex u-wrap-wrap u-items-center u-gap-50">
              {f.web_page_url && (
                <a href={f.web_page_url} target="_blank" rel="noreferrer" style={FILE_LINK_STYLE}>
                  {f.filename} (web page)
                  <span className="sr-only"> (opens in new tab)</span>
                </a>
              )}
              {/* A web-only file's PDF is retired: the web page is the public document. */}
              {!(f.web_only && f.web_page_url) && (
                <a href={`/api/records/public/files/${f.id}/download`} target="_blank" rel="noreferrer" style={FILE_LINK_STYLE}>
                  {f.web_page_url ? 'Original file' : f.filename} ({formatSize(f.size_bytes)})
                  {f.web_page_url && <span className="sr-only"> of {f.filename}</span>}
                  <span className="sr-only"> (opens in new tab)</span>
                </a>
              )}
              {f.archived && (
                <span className="badge neutral">Archived<span className="sr-only"> document: {f.filename}</span></span>
              )}
              {!f.web_page_url && updatingIds.has(f.id) && (
                <span className="muted u-fs-82">Accessible version being updated</span>
              )}
              <RequestAccessibleVersionButton
                documentTitle={f.filename}
                documentUrl={`/api/records/public/files/${f.id}/download`}
                sourceType="record"
                sourceId={f.id}
              />
            </div>
          ))}
        </div>
      )}
    </article>
  );
}
