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
import Tag from '../../../core/Tag.jsx';
import { formatSize, formatDateOnly } from '../../../core/api.js';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { RepositoryRecord } from '../types.js';

export default function RecordCard({ me = null, r, updatingIds }: { me?: UserPayload | null; r: RepositoryRecord; updatingIds: Set<number> }) {
  return (
    <article
      className="card stack flush"
    >
      <div>
        <div className="cluster-center gap-below-sm">
          <Tag tone="info">{r.category}</Tag>
          {r.doc_number && <span className="muted small-text strong">{r.doc_number}</span>}
          {r.effective_date && <span className="muted small-text">· {formatDateOnly(r.effective_date)}</span>}
        </div>
        <h2 className="panel-title wrap-anywhere">{r.title}</h2>
        {r.counterparty && (
          <p className="muted small-text gap-below-sm flush-top">
            <strong>Counterparty:</strong> {r.counterparty}
          </p>
        )}
        {r.notes && (
          <p className="muted small-text flush">
            {r.notes}
          </p>
        )}
      </div>
      {(r.files || []).length === 0 ? (
        <p className="muted small-text flush">No file is available online. Contact City Hall for a copy.</p>
      ) : (
        <div className="link-list card-actions">
          {r.files!.map((f) => (
            <div key={f.id} className="cluster-center">
              {f.web_page_url && (
                <a href={f.web_page_url} target="_blank" rel="noreferrer" className="tap-link">
                  Read {f.filename.replace(/\.[a-z]{3,4}$/i, '')} as a web page
                  <span className="sr-only"> (opens in new tab)</span>
                </a>
              )}
              {/* A web-only file's PDF is retired: the web page is the public document. */}
              {!f.archived && !(f.web_only && f.web_page_url) && (
                <a href={`/api/records/public/files/${f.id}/download`} target="_blank" rel="noreferrer" className="tap-link">
                  {f.web_page_url ? 'Original file' : f.filename} ({formatSize(f.size_bytes)})
                  {f.web_page_url && <span className="sr-only"> of {f.filename}</span>}
                  <span className="sr-only"> (opens in new tab)</span>
                </a>
              )}
              {f.archived && (
                <a href={f.archive_url} target="_blank" rel="noreferrer" className="tap-link">
                  {f.filename} in the document archive
                  <span className="sr-only"> (opens in new tab)</span>
                </a>
              )}
              {!f.web_page_url && updatingIds.has(f.id) && (
                <span className="muted small-text">Accessible version being updated</span>
              )}
              <RequestAccessibleVersionButton
                documentTitle={f.filename}
                documentUrl={`/api/records/public/files/${f.id}/download`}
                sourceType="record"
                sourceId={f.id}
                me={me}
              />
            </div>
          ))}
        </div>
      )}
    </article>
  );
}
