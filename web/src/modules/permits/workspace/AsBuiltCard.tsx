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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api, formatDate } from '../../../core/api.js';
import type { Me, PermitDetail, ShowToast } from '../detailTypes.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

interface Card {
  permit: PermitDetail; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void; showToast: ShowToast;
}
interface Note { asBuiltNote: string; setAsBuiltNote: (note: string) => void }

/** The server's `require_as_built_approver`, in modules/permits/workflow.py. */
function canDecide(me: Me | null | undefined, approverRole: string) {
  if (!me || me.role === 'admin') return true;
  const role = approverRole || 'city_engineer';
  return (me.title || '').toLowerCase().includes(role.replace(/_/g, ' ')) || (role === 'clerk' && me.role === 'admin_staff');
}

const APPROVERS: Record<string, string> = {
  building_inspector: 'Building Inspector', city_engineer: 'City Engineer', zoning_admin: 'Zoning Admin', clerk: 'clerk',
};

const hasDrawing = (permit: PermitDetail) => (permit.documents || []).some((d) => d.doc_category === 'As-Built' && !d.is_superseded);

function ApplicantUpload({ permit, busy, setBusy, onUpdated, showToast }: Card) {
  const [uploadError, setUploadError] = useState<unknown>(null);
  return (
    <div>
      <FormError error={uploadError} />
      <input
        id={`as-built-upload-${permit.id}`}
        type="file"
        accept={UPLOAD_TYPES.permitDocument}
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
            const updated = await api<PermitDetail>(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd });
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

function StaffReview({ permit, busy, setBusy, onUpdated, showToast, asBuiltNote, setAsBuiltNote }: Card & Note) {
  const [reviewError, setReviewError] = useState<unknown>(null);
  const review = async (action: string, done: string) => {
    setReviewError(null);
    setBusy(true);
    try {
      const updated = await api<PermitDetail>(`/api/permits/${permit.id}/as-built/review`, {
        method: 'POST',
        body: JSON.stringify({ action, notes: asBuiltNote.trim() }),
      });
      setAsBuiltNote('');
      onUpdated(updated);
      showToast(done, 'ok');
    } catch (err) {
      setReviewError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="row inline-row">
      <FormError error={reviewError} />
      <label className="labelled-field">
        <span>Optional review note</span>
        <input name="notes" value={asBuiltNote} onChange={(e) => setAsBuiltNote(e.target.value)} />
      </label>
      {hasDrawing(permit) ? (
        <BusyButton type="button" className="btn sm primary" busy={busy} onClick={() => review('approve', 'As-Built approved')}>
          Approve As-Built
        </BusyButton>
      ) : (
        <span className="muted">No drawing has been uploaded, so there is nothing to approve yet.</span>
      )}
      <BusyButton type="button" className="btn sm" busy={busy} onClick={() => review('request_revisions', 'Revisions requested on As-Built')}>
        Request Revisions
      </BusyButton>
    </div>
  );
}

export default function AsBuiltCard({ permit, me = null, isManager, busy, setBusy, onUpdated, showToast, asBuiltNote, setAsBuiltNote }: Card & Note & { isManager?: boolean; me?: Me | null }) {
  return (
    <div className={`${permit.as_built_status === 'approved' ? 'box-success' : 'surface'} box-pad gap-below`}>
      <div className="between">
        <div>
          <strong>As-Built Drawing Verification:</strong>{' '}
          <span className={`badge ${permit.as_built_status === 'approved' ? 'ok' : (permit.as_built_status === 'under_review' ? 'review' : 'warn')}`}>
            {(permit.as_built_status || 'pending_submission').replace('_', ' ')}
          </span>
          {permit.as_built_approved_by && (
            <span className="muted aside-link fine-print">
              Approved by @{permit.as_built_approved_by} on {formatDate(permit.as_built_approved_at)}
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
          <ApplicantUpload permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} />
        )}
        {isManager && permit.as_built_status !== 'approved' && (canDecide(me, permit.as_built_approver_role) ? (
          <StaffReview permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} asBuiltNote={asBuiltNote} setAsBuiltNote={setAsBuiltNote} />
        ) : (
          <span className="muted">The {APPROVERS[permit.as_built_approver_role] || permit.as_built_approver_role} or an administrator reviews this drawing.</span>
        ))}
      </div>
    </div>
  );
}
