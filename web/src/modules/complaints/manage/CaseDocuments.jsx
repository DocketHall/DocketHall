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

import { formatSize } from '../../../core/api.js';

function DocStatusBadges({ doc }) {
  const badge = (label, background, color) => (
    <span className="badge" style={{ background, color, marginLeft: 6 }}>{label}</span>
  );
  return (
    <>
      {doc.pending_review && badge('Awaiting review', 'var(--cd-amber-100)', 'var(--cd-amber-800)')}
      {doc.is_confidential && badge('Confidential', 'var(--cd-red-100)', 'var(--cd-red-800)')}
      {!doc.pending_review && !doc.is_confidential && badge('Public', 'var(--cd-green-100)', 'var(--cd-green-800)')}
    </>
  );
}

export default function CaseDocuments({ selected, docCategory, setDocCategory, docConfidential, setDocConfidential, actions }) {
  const { uploading, handleUploadDoc, handleDocVisibility, handleDeleteDoc } = actions;
  return (
    <details open={(selected.documents || []).length > 0} style={{ borderTop: '1px solid var(--cd-gray-200)', paddingTop: 10 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '.8125rem', marginBottom: 8 }}>
        Attachments ({(selected.documents || []).length})
      </summary>
      <div style={{ display: 'grid', gap: 8 }}>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
        <select aria-label="Document category"
          className="input"
          style={{ width: 'auto' }}
          value={docCategory}
          onChange={(e) => setDocCategory(e.target.value)}
        >
          <option value="investigation_report">Investigation Report</option>
          <option value="notice_of_violation">Notice of Violation</option>
          <option value="evidence">Evidence / Photo</option>
          <option value="correspondence">Correspondence</option>
          <option value="other">Other</option>
        </select>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '.8125rem', cursor: 'pointer' }}>
          <input
            type="checkbox"
            style={{ width: 'auto', flexShrink: 0 }}
            checked={docConfidential}
            onChange={(e) => setDocConfidential(e.target.checked)}
          />
          <span>Confidential (exclude from public log)</span>
        </label>
        <input aria-label="Upload complaint supporting documents"
          type="file"
          multiple
          aria-disabled={uploading || undefined}
          onClick={(e) => { if (uploading) e.preventDefault(); }}
          onChange={(e) => {
            handleUploadDoc(e.target.files);
            e.target.value = '';
          }}
        />
      </div>
      {selected.restricted_document_count > 0 && (
        <p className="muted" style={{ margin: 0, fontSize: '.8125rem' }}>
          {selected.restricted_document_count} confidential attachment(s) are hidden. Opening them requires
          permission to view confidential complainant data.
        </p>
      )}
      {(selected.documents || []).map((d) => (
        <div key={d.id} style={{ fontSize: '.8125rem' }}>
          <a href={`/api/complaints/documents/${d.id}/download`} target="_blank" rel="noreferrer">
            {d.filename}
          <span className="sr-only"> (opens in new tab)</span></a>{' '}
          <span className="muted">
            ({d.doc_category}, {formatSize(d.size_bytes)})
          </span>
          <DocStatusBadges doc={d} />
          <span className="actions" style={{ display: 'inline-flex', marginLeft: 6 }}>
            {(d.is_confidential || d.pending_review) && (
              <button type="button" className="btn sm" aria-label={`Make public: ${d.filename}`} onClick={() => handleDocVisibility(d, false)}>
                Make Public
              </button>
            )}
            {(!d.is_confidential || d.pending_review) && (
              <button type="button" className="btn sm" aria-label={`Make confidential: ${d.filename}`} onClick={() => handleDocVisibility(d, true)}>
                Make Confidential
              </button>
            )}
            <button type="button" className="btn sm danger" aria-label={`Delete document ${d.filename}`} data-focus-group="complaint-doc" onClick={() => handleDeleteDoc(d)}>
              Delete
            </button>
          </span>
        </div>
      ))}
      </div>
    </details>
  );
}
