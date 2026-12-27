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

import React, { useState } from 'react';
import { api, formatSize } from '../../../core/api.js';
import EmptyState from '../../../core/EmptyState.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { useToast } from '../../../core/toast.jsx';
import DocumentChecklist from '../DocumentChecklist.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FileCheckNote from '../../../core/FileCheckNote.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import type { ChecklistItem, Me, PermitDetail, PermitDocument } from '../detailTypes.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

/** The round a new file most likely belongs to: the next one after a request for changes, once something was sent. */
function suggestedRound(permit: PermitDetail) {
  const docs = permit.documents || [];
  const latest = docs.reduce((mx, d) => Math.max(mx, Number(d.revision_round || 1)), 1);
  return permit.status === 'needs_info' && docs.length ? Math.min(4, latest + 1) : latest;
}

export default function PermitDocumentsTab({ permit, isManager, me = null, onUpdated }: {
  permit: PermitDetail; isManager?: boolean; me?: Me | null; onUpdated: (permit: PermitDetail) => void;
}) {
  const docs = permit.documents || [];
  const [docCat, setDocCat] = useState('');
  // Worked out when the permit is opened or moves on, not after each upload: files sent in one reply share a round.
  const at = `${permit.id}:${permit.status}`;
  const [round, setRound] = useState(() => ({ at, value: suggestedRound(permit) }));
  if (round.at !== at) setRound({ at, value: suggestedRound(permit) });
  const docRound = round.value;
  const setDocRound = (value: number) => setRound({ at, value });
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const showToast = useToast();
  // Applicants may remove only their own files, and only until the city starts its review.
  const removable = (d: PermitDocument) => isManager
    || (['draft', 'submitted', 'needs_info'].includes(permit.status) && Boolean(me?.username) && d.uploaded_by === me!.username);
  const change = async (path: string | number, method: string) => {
    try {
      onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/documents/${path}`, { method }));
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  };

  const upload = async (files: File[], category: string, item = '') => {
    const failed: string[] = [];
    setUploading(true);
    setUploadError('');
    for (const file of files) {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('doc_category', category);
      fd.append('revision_round', String(docRound));
      if (item) fd.append('checklist_item', item);
      try {
        onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd }));
      } catch (err) {
        failed.push(`${file.name}: ${(err as Error).message}`);
      }
    }
    setUploading(false);
    if (failed.length) setUploadError(`Not uploaded: ${failed.join('; ')}`);
    if (files.length > failed.length) showToast(`${files.length - failed.length} document(s) uploaded`, 'ok');
  };

  return (
    <div className="card">
      <h2>Documents</h2>
      <DocumentChecklist
        items={permit.document_checklist || []}
        disabled={uploading}
        onFiles={(item: ChecklistItem, files: File[]) => upload(files, item.built_in ? item.name : 'Other', item.built_in ? '' : item.name)}
      />
      {docs.length > 0 ? (
        <ul className="doc-list">
          {docs.map((d) => (
            <li key={d.id} className={d.is_superseded ? 'muted' : undefined}>
              <span>
                <span className="badge text">{d.doc_category === 'Other' && d.checklist_item ? d.checklist_item : d.doc_category}</span>{' '}
                <span className="badge neutral">v{d.revision_round || 1}</span>{' '}
                {d.is_superseded && <span className="badge disabled">Superseded</span>}{' '}
                <span>{d.is_superseded ? <s>{d.title}</s> : d.title}</span>{' '}
                <span className="muted">({formatSize(d.size_bytes)}, by {d.uploaded_by})</span>
                {isManager && <FileCheckNote url={`/api/permits/${permit.id}/documents/${d.id}/accessibility`} name={d.filename} />}
              </span>
              <div className="actions">
                <a className="btn sm" aria-label={`View ${d.title} (opens in new tab)`} href={`/api/permits/${permit.id}/documents/${d.id}/download`} target="_blank" rel="noreferrer">View<span className="sr-only"> (opens in new tab)</span></a>
                {!isManager && (
                  <RequestAccessibleVersionButton documentTitle={`${d.title} (permit ${permit.permit_number})`} documentUrl={`/api/permits/${permit.id}/documents/${d.id}/download`} me={me} />
                )}
                {isManager && (
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`${d.is_superseded ? 'Restore' : 'Supersede'} ${d.title}`}
                    onClick={() => change(`${d.id}/supersede`, 'PATCH')}
                  >
                    {d.is_superseded ? 'Restore' : 'Supersede'}
                  </button>
                )}
                {removable(d) && (
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Remove ${d.title}`}
                    onClick={async () => {
                      if (!(await confirmAction({ message: `Remove "${d.title}"? The file is deleted permanently.`, confirmLabel: 'Remove', danger: true }))) return;
                      await change(d.id, 'DELETE');
                    }}
                  >
                    Remove
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState>No documents uploaded yet.</EmptyState>
      )}
      <div className="row inline-row gap-above-sm">
        <label htmlFor={`ws-doc-category-${permit.id}`}>Document category</label>
        <select id={`ws-doc-category-${permit.id}`} value={docCat} onChange={(e) => { setDocCat(e.target.value); setUploadError(''); }} className="inline-select">
          <option value="">Choose a category…</option>
          <option value="Certificate of Insurance">Certificate of Insurance</option>
          <option value="Design Plans">Design Plans</option>
          <option value="Land Survey / Photos">Land Survey / Photos</option>
          <option value="As-Built">As-Built Drawing</option>
          <option value="Inspection Report">Inspection Report</option>
          <option value="Other">Other</option>
        </select>
        <label htmlFor={`ws-doc-round-${permit.id}`}>Revision Round</label>
        <select id={`ws-doc-round-${permit.id}`} value={docRound} onChange={(e) => setDocRound(Number(e.target.value) || 1)} className="inline-select">
          <option value={1}>Round 1 (v1)</option>
          <option value={2}>Round 2 (v2)</option>
          <option value={3}>Round 3 (v3)</option>
          <option value={4}>Round 4 (v4)</option>
        </select>
        <input
          id={`ws-doc-file-${permit.id}`}
          type="file"
          accept={UPLOAD_TYPES.permitDocument}
          multiple
          hidden
          onChange={async (e) => {
            const input = e.target;
            await upload(Array.from(input.files || []), docCat);
            input.value = '';
          }}
        />
        <BusyButton type="button" className="btn sm" busy={uploading} onClick={() => {
          // Never filed under a category nobody chose.
          if (!docCat) { setUploadError('Choose a document category first.'); document.getElementById(`ws-doc-category-${permit.id}`)?.focus(); return; }
          document.getElementById(`ws-doc-file-${permit.id}`)?.click();
        }}>
          {uploading ? 'Uploading…' : '+ Upload Document'}
        </BusyButton>
      </div>
      {uploadError && <div className="error-msg" role="alert">{uploadError}</div>}
      {permit.status === 'needs_info' && (
        <div className="muted gap-above-sm">
          Revisions requested — uploads default to Round {docRound} (v{docRound}).{!isManager && ' When you are done, choose Send Back to City at the top of this page.'}
        </div>
      )}
    </div>
  );
}
