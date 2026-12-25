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
import FileCheckNote from '../../core/FileCheckNote.jsx';
import { isOfficeFile } from '../../core/fileProblems.js';
import { formatDate, formatSize } from '../../core/api.js';
import type { ComponentType, CSSProperties } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { RepositoryRecord } from './types.js';

// The button is JavaScript, and strict mode reads its default `me = null` as the only value it takes.
const ComplianceButton = PdfComplianceButton as ComponentType<{ me?: UserPayload | null; url: string; title: string; label: string; style?: CSSProperties }>;

/** Files attached to the open record: drop zone and list. */
export default function RecordFiles({ me, selected, canManage, dragOver, setDragOver, uploading, uploadFiles, handleDeleteFile }: {
  me?: UserPayload | null;
  selected: RepositoryRecord;
  canManage: boolean;
  dragOver: boolean;
  setDragOver: (over: boolean) => void;
  uploading: boolean;
  uploadFiles: (files: FileList | File[]) => void;
  handleDeleteFile: (fileId: number) => void;
}) {
  return (
    <div className="divided">
      <h3 className="panel-title">Attached Files</h3>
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
          <label className="small-text gap-below-sm" htmlFor="record-files">Upload record files</label>
          <div className="small-text gap-below-sm">
            {uploading ? 'Uploading...' : 'Drag & drop files here or choose a file'}
          </div>
          <input
            type="file"
            id="record-files"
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
        <ul className="plain-list">
          {selected.files!.map((f) => (
            <li
              key={f.id}
              className="between panel box-pad-sm"
            >
              <div className="shrinkable wrap-anywhere">
                <a
                  href={`/api/records/files/${f.id}/download`}
                  target="_blank"
                  rel="noreferrer"
                  className="strong"
                >
                  {f.filename}
                <span className="sr-only"> (opens in new tab)</span></a>
                <div className="muted small-text">
                  {formatSize(f.size_bytes)} · {formatDate(f.created_at)}
                </div>
                {/* A PDF has the Check PDF button. */}
                {isOfficeFile(f.filename) && <FileCheckNote url={`/api/records/files/${f.id}/accessibility`} name={f.filename} />}
              </div>
              <div className="row-fixed">
                {(f.content_type === 'application/pdf' || /\.pdf$/i.test(f.filename || '')) && (
                  <ComplianceButton me={me} url={`/api/records/files/${f.id}/compliance`} title={f.filename} label="Check PDF" style={undefined} />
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
