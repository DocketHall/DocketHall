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
import BusyButton from '../../../core/BusyButton.jsx';
import { api, formatDate } from '../../../core/api.js';

function ApplicantUpload({ permit, busy, setBusy, onUpdated, showToast }) {
  return (
    <div>
      <input
        id={`as-built-upload-${permit.id}`}
        type="file"
        hidden
        onChange={async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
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
            showToast(err.message, 'error');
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
  return (
    <div className="row u-gap-0p35rem u-align-items-center">
      <input aria-label="Optional review note"
        placeholder="Optional review note…"
        value={asBuiltNote}
        onChange={(e) => setAsBuiltNote(e.target.value)}
        className="u-min-width-160px"
      />
      <BusyButton
        type="button"
        className="btn sm primary"
        busy={busy}
        onClick={async () => {
          setBusy(true);
          try {
            const updated = await api(`/api/permits/${permit.id}/as-built/review`, {
              method: 'POST',
              body: JSON.stringify({ action: 'approve', notes: asBuiltNote.trim() }),
            });
            setAsBuiltNote('');
            onUpdated(updated);
            showToast('As-Built approved', 'ok');
          } catch (err) {
            showToast(err.message, 'error');
          } finally {
            setBusy(false);
          }
        }}
      >
        Approve As-Built
      </BusyButton>
      <BusyButton
        type="button"
        className="btn sm"
        busy={busy}
        onClick={async () => {
          setBusy(true);
          try {
            const updated = await api(`/api/permits/${permit.id}/as-built/review`, {
              method: 'POST',
              body: JSON.stringify({ action: 'request_revisions', notes: asBuiltNote.trim() }),
            });
            setAsBuiltNote('');
            onUpdated(updated);
            showToast('Revisions requested on As-Built', 'ok');
          } catch (err) {
            showToast(err.message, 'error');
          } finally {
            setBusy(false);
          }
        }}
      >
        Request Revisions
      </BusyButton>
    </div>
  );
}

export default function AsBuiltCard({ permit, isManager, busy, setBusy, onUpdated, showToast, asBuiltNote, setAsBuiltNote }) {
  return (
    <div
      className="card u-margin-bottom-0p75rem"
      style={{ borderColor: permit.as_built_status === 'approved' ? 'var(--c-green-300)' : 'var(--c-slate-300)', background: permit.as_built_status === 'approved' ? 'var(--c-green-50)' : 'var(--c-slate-50)' }}
    >
      <div className="between u-gap-0p5rem u-flex-wrap-wrap">
        <div>
          <strong>As-Built Drawing Verification:</strong>{' '}
          <span className={`badge ${permit.as_built_status === 'approved' ? 'ok' : (permit.as_built_status === 'under_review' ? 'review' : 'warn')}`}>
            {(permit.as_built_status || 'pending_submission').replace('_', ' ')}
          </span>
          {permit.as_built_approved_by && (
            <span className="muted u-margin-left-0p5rem u-font-size-0p82rem">
              Approved by @{permit.as_built_approved_by} on {formatDate(permit.as_built_approved_at)}
            </span>
          )}
          {permit.as_built_requirements_text && (
            <div className="muted u-font-size-0p84rem u-margin-top-0p3rem">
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
