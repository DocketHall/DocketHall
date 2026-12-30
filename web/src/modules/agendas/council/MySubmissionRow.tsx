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
import StatusBadge from '../../../core/StatusBadge.jsx';
import RowActions from '../../../core/RowActions.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import SubmissionFileLink from '../list/SubmissionFileLink.jsx';
import type { Submission, SubmissionDoc } from '../types.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { formatDateOnly } from '../../../core/format.js';
import FileInput from '../../../core/FileInput.jsx';
import { useFileCheck } from '../../../core/uploadKinds.js';

/** Staff may have declined the proposal, or removed the agenda item made from it. */
const takesFiles = (s: Submission) => s.status !== 'declined' && !s.item_removed;

function decisionText(s: Submission) {
  if (s.item_removed) return 'Staff removed the agenda item made from this proposal. To bring it back, ask the clerk or submit a new proposal.';
  if (s.status === 'declined') return s.review_note || 'Staff gave no reason';
  if (s.status !== 'accepted') return 'Awaiting staff review';
  if (!s.accepted_agenda_title) return 'Accepted. Staff are keeping it for a later meeting.';
  return `Added to ${s.accepted_agenda_title}${s.accepted_agenda_date ? `, ${formatDateOnly(s.accepted_agenda_date)}` : ''}`;
}

interface MySubmissionRowProps {
  submission: Submission;
  dragging: boolean;
  setDragRowId: (id: number | null) => void;
  uploadSubmissionFiles: (subId: number, files: FileList | File[] | null) => Promise<void>;
  showToast: ShowToast;
  removeFile: (submission: Submission, doc: SubmissionDoc, restore: () => void) => void;
  onEdit: (submission: Submission) => void;
  onDelete: (submission: Submission, restore: () => void) => void;
}

export default function MySubmissionRow({
  submission: s, dragging, setDragRowId, uploadSubmissionFiles, showToast, removeFile, onEdit, onDelete,
}: MySubmissionRowProps) {
  const fitFiles = useFileCheck('agenda_file');
  const reqText = s.target_agenda_title || formatDateOnly(s.target_date) || s.target_note || 'Any upcoming agenda';
  const docs = Array.isArray(s.documents) ? s.documents : [];
  return (
    <tr
      style={dragging ? { background: 'var(--cd-blue-50)' } : undefined}
      onDragOver={(e) => {
        if (takesFiles(s) && Array.from(e.dataTransfer?.types || []).includes('Files')) {
          e.preventDefault();
          setDragRowId(s.id);
        }
      }}
      onDragLeave={() => { if (dragging) setDragRowId(null); }}
      onDrop={async (e) => {
        if (takesFiles(s) && e.dataTransfer?.files?.length) {
          e.preventDefault();
          setDragRowId(null);
          try {
            await uploadSubmissionFiles(s.id, fitFiles(e.dataTransfer.files));
          } catch (err) {
            // What a failed request or upload throws is an Error.
            showToast((err as Error).message, 'error');
          }
        }
      }}
    >
      <td>{s.title}</td>
      <td>{reqText}</td>
      <td>{s.item_removed ? <Tag tone="danger">Item removed</Tag> : <StatusBadge kind="council_submission_status" status={s.status} />}</td>
      <td>
        <div className="muted" style={{ fontSize: '.85rem', marginBottom: docs.length ? '.35rem' : 0 }}>
          {decisionText(s)}
        </div>
        {docs.length > 0 && (
          <ul className="indented-list small-text">
            {docs.map(d => (
              <li key={d.id}>
                <SubmissionFileLink submissionId={s.id} file={d} />
                {' '}
                {/* Until the proposal is decided, none of its files has been. */}
                {!(s.status === 'pending' && d.approval_status === 'approved') && (
                  <Tag tone={d.approval_status === 'approved' ? 'ok' : (d.approval_status === 'declined' ? 'danger' : 'warn')}>
                    {d.approval_status === 'pending' ? 'Pending staff approval' : d.approval_status}
                  </Tag>
                )}
                {d.approval_status === 'declined' && d.review_note && ` Reason: ${d.review_note}`}
                {s.status === 'pending' && (
                  <>
                    {' '}
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove ${d.filename} from ${s.title}`}
                      data-focus-group="my-submission-file"
                      onClick={(e) => removeFile(s, d, holdFocus(e.currentTarget))}
                    >
                      Remove
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
        {takesFiles(s) && (
              <FileInput
                id={`sub-file-inp-${s.id}`}
                kind="agenda_file"
                multiple
                hidden
                quiet
                onChange={async (e) => {
                  try {
                    await uploadSubmissionFiles(s.id, e.target.files);
                  } catch (err) {
                    showToast((err as Error).message, 'error');
                  } finally {
                    e.target.value = '';
                  }
                }}
              />
        )}
        <RowActions label={`More actions for submission ${s.title || s.id}`} focusGroup="my-submission">
          {s.status === 'pending' && (
            <>
              <button
                type="button"
                className="btn sm"
                aria-label={`Edit submission ${s.title}`}
                data-focus-key={`submission-edit-${s.id}`}
                onClick={() => onEdit(s)}
              >
                Edit
              </button>
              <button
                type="button"
                className="btn sm danger"
                aria-label={`Delete submission ${s.title}`}
                data-focus-group="my-submission"
                onClick={(e) => onDelete(s, holdFocus(e.currentTarget))}
              >
                Delete
              </button>
            </>
          )}
          {takesFiles(s) && (
              <button
                type="button"
                className="btn sm"
                aria-label={`Add Attachment (or drop on row): ${s.title || `submission ${s.id}`}`}
                onClick={() => document.getElementById(`sub-file-inp-${s.id}`)?.click()}
              >
                + Add Attachment
              </button>
          )}
        </RowActions>
      </td>
    </tr>
  );
}
