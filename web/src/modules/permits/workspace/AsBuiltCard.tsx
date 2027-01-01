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


import { withTold } from '../../../core/mailStatus.js';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { useRef, useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api, formatDate } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { Me, PermitDetail } from '../detailTypes.js';
import FileInput from '../../../core/FileInput.jsx';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

interface Card { permit: PermitDetail; onUpdated: (permit: PermitDetail) => void }

const hasDrawing = (permit: PermitDetail) => (permit.documents || []).some((d) => d.doc_category === 'As-Built' && !d.is_superseded);

function ApplicantUpload({ permit, onUpdated }: Card) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const [uploadError, setUploadError] = useState<unknown>(null);
  return (
    <div>
      <FormError error={uploadError} />
      <FileInput
        id={`as-built-upload-${permit.id}`}
        kind="permit_document"
        hidden
        onChange={async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          setUploadError(null);
          setBusy(true);
          try {
            const fd = new FormData();
            fd.append('file', file);
            fd.append('doc_category', 'As-Built');
            fd.append('title', `As-Built Drawing — ${file.name}`);
            const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd });
            onUpdated(updated);
            showToast('As-Built drawing uploaded for review', 'ok');
          } catch (err) {
            setUploadError(err);
          } finally {
            setBusy(false);
            e.target.value = '';
          }
        }}
      />
      <BusyButton
        type="button"
        className="btn sm primary"
        busy={busy}
        onClick={() => document.getElementById(`as-built-upload-${permit.id}`)?.click()}
      >
        Upload As-Built Drawing
      </BusyButton>
    </div>
  );
}

function StaffReview({ permit, within, onUpdated }: Card & { within: string }) {
  const showToast = useToast();
  const decision = useRef({ action: '', done: '' });
  const form = useAppForm({
    values: { notes: '' },
    record: permit.id,
    blankAfter: true,
    within,
    send: ({ notes }) => api<PermitDetailOut>(`/api/permits/${permit.id}/as-built/review`, {
      method: 'POST',
      body: JSON.stringify({ action: decision.current.action, notes: notes.trim() }),
    }),
    done: (updated) => {
      onUpdated(updated);
      showToast(withTold(decision.current.done, updated), 'ok');
    },
  });
  const review = (action: string, done: string) => {
    decision.current = { action, done };
    void form.submit();
  };
  return (
    // No <form>: Enter in the note must not approve the drawing.
    <div className="row inline-row">
      <FormError error={form.error} />
      <label className="labelled-field">
        <span>Optional review note</span>
        <input {...form.register('notes')} />
      </label>
      {hasDrawing(permit) ? (
        <BusyButton type="button" className="btn sm primary" busy={form.busy} onClick={() => review('approve', 'As-Built approved')}>
          Approve As-Built
        </BusyButton>
      ) : (
        <span className="muted">No drawing has been uploaded, so there is nothing to approve yet.</span>
      )}
      <BusyButton type="button" className="btn sm" busy={form.busy} onClick={() => review('request_revisions', 'Revisions requested on As-Built')}>
        Request Revisions
      </BusyButton>
    </div>
  );
}

export default function AsBuiltCard({ permit, within = '', me = null, isManager, onUpdated }: Card & { within?: string; isManager?: boolean; me?: Me | null }) {
  return (
    <div className={`${permit.as_built_status === 'approved' ? 'box-success' : 'surface'} box-pad gap-below`}>
      <div className="between">
        <div>
          <strong>As-Built Drawing Verification:</strong>{' '}
          <StatusBadge kind="as_built_status" status={permit.as_built_status || 'pending_submission'} />
          {permit.as_built_approved_by && (
            <span className="muted aside-link fine-print">
              Approved by {permit.as_built_approved_by} on {formatDate(permit.as_built_approved_at)}
            </span>
          )}
          {permit.as_built_note && (
            <div className="gap-above-sm keep-lines">
              <strong>Revisions asked for:</strong> {permit.as_built_note}
            </div>
          )}
          {permit.as_built_requirements_text && (
            <div className="muted gap-above-sm">
              <strong>Requirements:</strong> {permit.as_built_requirements_text}
            </div>
          )}
        </div>
        {!isManager && ['pending_submission', 'revision_requested'].includes(permit.as_built_status) && (
          <ApplicantUpload permit={permit} onUpdated={onUpdated} />
        )}
        {isManager && permit.as_built_status !== 'approved' && (permit.as_built_deciders.includes(me?.username || '') ? (
          <StaffReview permit={permit} within={within} onUpdated={onUpdated} />
        ) : (
          <span className="muted">The {permit.as_built_approver_job} or an administrator reviews this drawing.</span>
        ))}
      </div>
    </div>
  );
}
