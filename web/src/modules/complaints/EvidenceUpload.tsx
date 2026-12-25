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
import type { Ref } from 'react';
import type { Complaint, Thrown } from './types.js';

const EVIDENCE_NOTICE = 'City staff review attachments before anyone else can see them. Staff may add them to the public Complaint Log Book after review. The place and camera saved in a photo, and the author saved in a document, are removed. Check that nothing shown or written in the file, or its name, identifies you.';

// Without HEIC in the list, an iPhone sends its photos as JPEG.
export const EVIDENCE_TYPES = 'image/jpeg,image/png,image/webp,image/gif,.pdf,.docx,.xlsx,.txt,.csv';

/** Explains who can see attachments and lets the filer ask for confidential handling. */
export function EvidencePrivacy({ id, confidential, onChange }: { id: string; confidential: boolean; onChange: (confidential: boolean) => void }) {
  return (
    <div className="stack-md">
      <p id={id} className="field-hint">{EVIDENCE_NOTICE}</p>
      <label className="check">
        <input type="checkbox" checked={confidential} onChange={(e) => onChange(e.target.checked)} />
        <span>Keep my attachments confidential (for example, because they identify me)</span>
      </label>
    </div>
  );
}

/** A file that was not accepted. */
export interface FailedUpload {
  file: File;
  message: string;
}

/**
 * Attach files to a complaint that is already filed.
 * @returns the files that were not accepted
 */
export async function uploadEvidence(complaint: Pick<Complaint, 'id' | 'upload_token'>, files: File[], confidential: boolean): Promise<FailedUpload[]> {
  const failed: FailedUpload[] = [];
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
      failed.push({ file, message: (err as Thrown).message });
    }
  }
  return failed;
}

/** Shown instead of the form once the complaint exists, so retrying cannot file it twice. */
export function AttachmentRetry({ complaint, failed, busy, onRetry, onReplace, onFinish, headingRef }: {
  complaint: Pick<Complaint, 'complaint_number'>;
  failed: FailedUpload[];
  busy: boolean;
  onRetry: () => void;
  onReplace: (files: File[]) => void;
  onFinish: () => void;
  headingRef?: Ref<HTMLHeadingElement>;
}) {
  return (
    <div className="card stack">
      <h2 ref={headingRef} tabIndex={-1} className="card-title">Complaint {complaint.complaint_number} is filed</h2>
      <div className="error-msg" role="alert">
        City staff have your complaint, but these attachments were not added:
        <ul className="sublist">
          {failed.map((f, i) => <li key={`${f.file.name}-${i}`}>{f.file.name}: {f.message}</li>)}
        </ul>
      </div>
      <label>
        <div className="muted small-text">Choose different files (optional)</div>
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
