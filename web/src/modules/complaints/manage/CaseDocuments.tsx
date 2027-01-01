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

import { useState } from 'react';
import { formatSize } from '../../../core/api.js';
import Tag from '../../../core/Tag.jsx';
import FileCheckNote from '../../../core/FileCheckNote.jsx';
import { useDocumentActions } from './useDocumentActions.js';
import type { ApplyCase } from './useCaseSelection.js';
import type { Complaint, ComplaintDocument } from '../types.js';
import FileInput from '../../../core/FileInput.jsx';
import { inWords, counted } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';

function DocStatusBadges({ doc }: { doc: ComplaintDocument }) {
  return (
    <>
      {doc.pending_review && <Tag tone="warn" className="gap-left">Awaiting review</Tag>}
      {doc.is_confidential && <Tag tone="danger" className="gap-left">Confidential</Tag>}
      {!doc.pending_review && !doc.is_confidential && <Tag tone="ok" className="gap-left">Public</Tag>}
    </>
  );
}

export default function CaseDocuments({ selected, applyCase, canDelete }: { selected: Complaint; applyCase: ApplyCase; canDelete: boolean }) {
  const [category, setCategory] = useState('investigation_report');
  const [confidential, setConfidential] = useState(true);
  const { uploading, handleUploadDoc, handleDocVisibility, handleDeleteDoc } = useDocumentActions(selected, applyCase);
  return (
    <details open={(selected.documents || []).length > 0} className="divided">
      <summary className="disclosure gap-below-sm">
        Attachments ({(selected.documents || []).length})
      </summary>
      <div className="stack-md">
      <div className="cluster-center">
        <select aria-label="Document category"
          className="input fit-width"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        >
          <WordOptions kind="complaint_document" />
        </select>
        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            checked={confidential}
            onChange={(e) => setConfidential(e.target.checked)}
          />
          <span>Confidential (exclude from public log)</span>
        </label>
        <FileInput aria-label="Upload complaint supporting documents"
          kind="complaint_file"
          multiple
          aria-disabled={uploading || undefined}
          onClick={(e) => { if (uploading) e.preventDefault(); }}
          onChange={(e) => {
            void handleUploadDoc(e.target.files, { category, confidential });
            e.target.value = '';
          }}
        />
      </div>
      {(selected.restricted_document_count ?? 0) > 0 && (
        <p className="muted flush small-text">
          {counted(selected.restricted_document_count, 'confidential or unreviewed attachment is', 'confidential or unreviewed attachments are')} hidden. Opening one requires
          permission to view confidential complainant data.
        </p>
      )}
      {(selected.documents || []).map((d) => (
        <div key={d.id} className="small-text">
          <a href={`/api/complaints/documents/${d.id}/download`} target="_blank" rel="noreferrer">
            {d.filename}
          <span className="sr-only"> (opens in new tab)</span></a>{' '}
          <span className="muted">
            ({inWords('complaint_document', d.doc_category)}, {formatSize(d.size_bytes)})
          </span>
          <DocStatusBadges doc={d} />
          <FileCheckNote url={`/api/complaints/documents/${d.id}/accessibility`} name={d.filename} />
          <span className="actions gap-above-sm">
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
            {canDelete && (
              <button type="button" className="btn sm danger" aria-label={`Delete document ${d.filename}`} data-focus-group="complaint-doc" onClick={() => handleDeleteDoc(d)}>
                Delete
              </button>
            )}
          </span>
        </div>
      ))}
      </div>
    </details>
  );
}
