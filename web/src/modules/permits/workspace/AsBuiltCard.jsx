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

function ApplicantUpload({ permit, busy, setBusy, onUpdated, showToast }) {
  const [uploadError, setUploadError] = useState(null);
  return (
    <div>
      <FormError error={uploadError} />
      <input
        id={`as-built-upload-${permit.id}`}
        type="file"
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
            const updated = await api(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd });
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

function StaffReview({ permit, busy, setBusy, onUpdated, showToast, asBuiltNote, setAsBuiltNote }) {
  const [reviewError, setReviewError] = useState(null);
  const review = async (action, done) => {
    setReviewError(null);
    setBusy(true);
    try {
      const updated = await api(`/api/permits/${permit.id}/as-built/review`, {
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
    <div className="row as-built-note">
      <FormError error={reviewError} />
      <label className="labelled-field">
        <span>Optional review note</span>
        <input name="notes" value={asBuiltNote} onChange={(e) => setAsBuiltNote(e.target.value)} />
      </label>
      <BusyButton type="button" className="btn sm primary" busy={busy} onClick={() => review('approve', 'As-Built approved')}>
        Approve As-Built
      </BusyButton>
      <BusyButton type="button" className="btn sm" busy={busy} onClick={() => review('request_revisions', 'Revisions requested on As-Built')}>
        Request Revisions
      </BusyButton>
    </div>
  );
}

export default function AsBuiltCard({ permit, isManager, busy, setBusy, onUpdated, showToast, asBuiltNote, setAsBuiltNote }) {
  return (
    <div className={`card as-built-card${permit.as_built_status === 'approved' ? ' approved' : ''}`}>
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
          {permit.as_built_requirements_text && (
            <div className="muted as-built-requirements">
              <strong>Requirements:</strong> {permit.as_built_requirements_text}
            </div>
          )}
        </div>
        {!isManager && ['pending_submission', 'revision_requested'].includes(permit.as_built_status) && (
          <ApplicantUpload permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} />
        )}
        {isManager && permit.as_built_status !== 'approved' && (
          <StaffReview permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} showToast={showToast} asBuiltNote={asBuiltNote} setAsBuiltNote={setAsBuiltNote} />
        )}
      </div>
    </div>
  );
}
