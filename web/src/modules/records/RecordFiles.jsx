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

import EmptyState from '../../core/EmptyState.jsx';
import PdfComplianceButton from '../../core/PdfComplianceButton.jsx';
import { formatDate, formatSize } from '../../core/api.js';

/** Files attached to the open record: drop zone and list. */
export default function RecordFiles({ me, selected, canManage, dragOver, setDragOver, uploading, uploadFiles, handleDeleteFile }) {
  return (
    <div className="u-border-top-1px-solid-gray-200 u-pt-12px">
      <h3 className="u-m-0-0-8px">Attached Files</h3>
      {canManage && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            uploadFiles(e.dataTransfer.files);
          }}
          style={{
            border: `2px dashed ${dragOver ? 'var(--cd-blue-600)' : 'var(--cd-slate-300)'}`,
            borderRadius: 8,
            padding: 12,
            textAlign: 'center',
            marginBottom: 10,
            background: dragOver ? 'var(--cd-blue-50)' : 'var(--cd-slate-50)',
          }}
        >
          <div className="u-fs-p8125rem u-mb-6px">
            {uploading ? 'Uploading...' : 'Drag & drop files here or choose a file'}
          </div>
          <input
            type="file"
            aria-label="Upload record files"
            multiple
            aria-disabled={uploading || undefined}
            onChange={(e) => {
              if (uploading) return;
              uploadFiles(Array.from(e.target.files || []));
              e.target.value = '';
            }}
          />
        </div>
      )}

      {(selected.files || []).length === 0 ? (
        <EmptyState>No files attached.</EmptyState>
      ) : (
        <ul className="u-list-style-none u-p-0 u-m-0 u-display-grid u-gap-6px">
          {selected.files.map((f) => (
            <li
              key={f.id}
              className="u-display-flex u-justify-space-between u-items-center u-p-6px-8px u-border-1px-solid-gray-200 u-radius-6px u-gap-8px"
            >
              <div className="u-minw-0">
                <a
                  href={`/api/records/files/${f.id}/download`}
                  target="_blank"
                  rel="noreferrer"
                  className="u-fw-500"
                >
                  {f.filename}
                <span className="sr-only"> (opens in new tab)</span></a>
                <div className="muted u-fs-75">
                  {formatSize(f.size_bytes)} · {formatDate(f.created_at)}
                </div>
              </div>
              <div className="u-display-flex u-items-center u-gap-6px u-shrink-0">
                {(f.content_type === 'application/pdf' || /\.pdf$/i.test(f.filename || '')) && (
                  <PdfComplianceButton me={me} url={`/api/records/files/${f.id}/compliance`} title={f.filename} label="Check PDF" style={undefined} />
                )}
                {canManage && (
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Remove file ${f.filename || f.id}`}
                    onClick={() => handleDeleteFile(f.id)}
                  >
                    Remove
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
