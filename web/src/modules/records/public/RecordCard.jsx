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
      style={{
        border: '1px solid var(--cd-border)',
        borderRadius: 12,
        padding: '1rem 1.1rem',
        background: 'var(--cd-white)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        gap: '.65rem',
        minWidth: 0,
      }}
    >
      <div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.35rem', alignItems: 'center', marginBottom: '.4rem' }}>
          <span className="badge info">{r.category}</span>
          {r.doc_number && <span className="muted" style={{ fontSize: '.82rem', fontWeight: 600 }}>{r.doc_number}</span>}
          {r.effective_date && <span className="muted" style={{ fontSize: '.8rem' }}>· {formatDateOnly(r.effective_date)}</span>}
        </div>
        <h2 style={{ margin: '0 0 .3rem', fontSize: '1.02rem', overflowWrap: 'anywhere' }}>{r.title}</h2>
        {r.counterparty && (
          <p className="muted" style={{ margin: '0 0 .3rem', fontSize: '.85rem' }}>
            <strong>Counterparty:</strong> {r.counterparty}
          </p>
        )}
        {r.notes && (
          <p className="muted" style={{ margin: 0, fontSize: '.84rem', lineHeight: 1.45 }}>
            {r.notes}
          </p>
        )}
      </div>
      {(r.files || []).length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '.35rem', paddingTop: '.55rem', borderTop: '1px solid var(--cd-slate-100)' }}>
          {r.files.map((f) => (
            <div key={f.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '.5rem' }}>
              {f.web_page_url && (
                <a href={f.web_page_url} target="_blank" rel="noreferrer" style={FILE_LINK_STYLE}>
                  Read {f.filename.replace(/\.[a-z]{3,4}$/i, '')} as a web page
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
                <span className="muted" style={{ fontSize: '.82rem' }}>Accessible version being updated</span>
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
