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
import { publicFetch } from '../../core/publicFetch.js';
import BusyButton from '../../core/BusyButton.jsx';

const EVIDENCE_NOTICE = 'City staff review attachments before anyone else can see them. Staff may add them to the public Complaint Log Book after review. The place and camera saved in a photo, and the author saved in a document, are removed. Check that nothing shown or written in the file, or its name, identifies you.';

// Without HEIC in the list, an iPhone sends its photos as JPEG.
export const EVIDENCE_TYPES = 'image/jpeg,image/png,image/webp,image/gif,.pdf,.docx,.xlsx,.txt,.csv';

/** Explains who can see attachments and lets the filer ask for confidential handling. */
export function EvidencePrivacy({ id, confidential, onChange }) {
  return (
    <div style={{ display: 'grid', gap: 4, marginTop: 4 }}>
      <div id={id} className="muted" style={{ fontSize: '.75rem' }}>{EVIDENCE_NOTICE}</div>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: '.8125rem' }}>
        <input
          type="checkbox"
          style={{ width: 'auto', flexShrink: 0 }}
          checked={confidential}
          onChange={(e) => onChange(e.target.checked)}
        />
        <span>Keep my attachments confidential (for example, because they identify me)</span>
      </label>
    </div>
  );
}

/**
 * Attach files to a complaint that is already filed.
 * @returns {Promise<{ file: File, message: string }[]>} the files that were not accepted
 */
export async function uploadEvidence(complaint, files, confidential) {
  const failed = [];
  for (const file of files) {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_category', 'evidence');
    fd.append('title', file.name);
    fd.append('is_confidential', String(confidential));
    if (complaint.upload_token) fd.append('upload_token', complaint.upload_token);
    try {
      await publicFetch(`/api/complaints/${complaint.id}/documents`, { body: fd, fallback: 'The file was not accepted.' });
    } catch (err) {
      failed.push({ file, message: err.message });
    }
  }
  return failed;
}

/** Shown instead of the form once the complaint exists, so retrying cannot file it twice. */
export function AttachmentRetry({ complaint, failed, busy, onRetry, onReplace, onFinish, headingRef }) {
  return (
    <div className="card" style={{ display: 'grid', gap: 12 }}>
      <h2 ref={headingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1.1rem' }}>Complaint {complaint.complaint_number} is filed</h2>
      <div className="error-msg" role="alert">
        City staff have your complaint, but these attachments were not added:
        <ul style={{ margin: '.35rem 0 0', paddingLeft: '1.2rem' }}>
          {failed.map((f, i) => <li key={`${f.file.name}-${i}`}>{f.file.name}: {f.message}</li>)}
        </ul>
      </div>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Choose different files (optional)</div>
        <input type="file" multiple accept={EVIDENCE_TYPES} aria-disabled={busy || undefined} onClick={(e) => { if (busy) e.preventDefault(); }} onChange={(e) => onReplace(Array.from(e.target.files || []))} />
      </label>
      <div className="actions">
        <BusyButton type="button" className="btn primary" busy={busy} onClick={onRetry}>
          {busy ? 'Uploading…' : 'Try the Attachments Again'}
        </BusyButton>
        <BusyButton type="button" className="btn" busy={busy} onClick={onFinish}>Finish Without Them</BusyButton>
      </div>
    </div>
  );
}
