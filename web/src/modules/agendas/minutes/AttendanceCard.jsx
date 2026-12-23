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
import FormError from '../../../core/FormError.jsx';

/** Attendance, general notes and approval status, with the actions on the whole minutes. */
export default function AttendanceCard({
  agenda, values, setValues, msg, savingMeta, generating, handleMetaSave, handleGenerateDraft,
  approval, history, pdf, onNavigate,
}) {
  const { openSendForApprovalModal, sentTargetInfo } = approval;
  const { showOrdinances, toggleOrdinances } = history;
  const { uploadingMinutes, handleUploadMinutesPdf, handleRevertMinutesPdf } = pdf;
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.6rem' }}>
        <h2 style={{ margin: 0 }}>Meeting Attendance &amp; Summary</h2>
        <div style={{ display: 'flex', gap: '.4rem', alignItems: 'center', flexWrap: 'wrap' }}>
          {agenda.has_uploaded_minutes && (
            <span className="badge active" title={`Serving uploaded minutes PDF: ${agenda.uploaded_minutes_name || 'minutes.pdf'}`}>
              Pre-Made Minutes PDF
            </span>
          )}
          <span className={`badge ${agenda.minutes_status === 'approved' ? 'active' : 'draft'}`}>
            {agenda.minutes_status === 'approved' ? 'Approved Minutes' : 'Draft (PDF Watermarked)'}
          </span>
        </div>
      </div>
      <form onSubmit={handleMetaSave}>
        <div className="field" style={{ marginBottom: '.65rem', maxWidth: 360 }}>
          <label htmlFor="minutes-status">Minutes Approval Status</label>
          <select id="minutes-status" value={values.minutes_status} onChange={(e) => setValues({ minutes_status: e.target.value })}>
            <option value="draft">Draft (adds diagonal DRAFT watermark to PDF)</option>
            <option value="approved">Approved (final public minutes, no watermark)</option>
          </select>
        </div>
        <div className="field" style={{ marginBottom: '.65rem' }}>
          <label htmlFor="minutes-attendance">Attendance / Roll Call</label>
          <textarea id="minutes-attendance" rows={2} placeholder="Present: Mayor, Councilmembers... Absent: ..." value={values.minutes_attendance} onChange={(e) => setValues({ minutes_attendance: e.target.value })} />
        </div>
        <div className="field" style={{ marginBottom: '.65rem' }}>
          <label htmlFor="minutes-notes">General Meeting Notes / Call to Order &amp; Adjournment</label>
          <textarea id="minutes-notes" rows={2} placeholder="Called to order at 6:30 PM; adjourned at 8:15 PM." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
        </div>
        <div className="actions" style={{ flexWrap: 'wrap' }}>
          <BusyButton type="submit" className="btn sm primary" busy={savingMeta}>Save Attendance &amp; Notes</BusyButton>
          <BusyButton type="button" className="btn sm" onClick={handleGenerateDraft} busy={generating}>
            {generating ? 'Generating…' : 'Auto-Generate Draft Minutes'}
          </BusyButton>
          <button type="button" className="btn sm" onClick={openSendForApprovalModal}>
            Send to Agenda for Approval
          </button>
          <button type="button" className="btn sm" aria-expanded={showOrdinances} onClick={toggleOrdinances}>
            {showOrdinances ? 'Hide Ordinance History' : 'Ordinance Passage History'}
          </button>
          <label className="btn sm" style={{ cursor: uploadingMinutes ? 'wait' : 'pointer', margin: 0 }}>
            {uploadingMinutes ? 'Uploading…' : (agenda.has_uploaded_minutes ? 'Replace Pre-Made Minutes PDF' : 'Upload Pre-Made Minutes PDF')}
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="sr-only"
              aria-disabled={uploadingMinutes || undefined}
              onClick={(e) => { if (uploadingMinutes) e.preventDefault(); }}
              onChange={async (e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                await handleUploadMinutesPdf(file);
              }}
            />
          </label>
          {agenda.has_uploaded_minutes && (
            <BusyButton
              type="button"
              className="btn sm danger"
              busy={uploadingMinutes}
              onClick={handleRevertMinutesPdf}
            >
              Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
            </BusyButton>
          )}
          {msg.text && !msg.isError && (
            <span role="status" className="ok-msg" style={{ margin: 0 }}>
              {msg.text}
              {sentTargetInfo?.target_agenda_id && (
                <>
                  {' '}
                  <button
                    type="button"
                    className="link-btn"
                    style={{ fontSize: '.84rem', fontWeight: 600 }}
                    onClick={() => {
                      if (onNavigate) onNavigate(`#agendas/${sentTargetInfo.target_agenda_id}`);
                      else window.location.href = `/app#agendas/${sentTargetInfo.target_agenda_id}`;
                    }}
                  >
                    Open Target Agenda &rarr;
                  </button>
                </>
              )}
            </span>
          )}
        </div>
        <FormError
          error={msg.isError ? (msg.error || msg.text) : null}
          fields={{ minutes_status: 'minutes-status', minutes_attendance: 'minutes-attendance', minutes_notes: 'minutes-notes' }}
        />
      </form>
    </div>
  );
}
